"""Turn public technical observations and manual registry steps into evidence."""
import asyncio
import re

from ..models.company_check import CheckEvidence, CompanyCheckInput, CompanyCheckReport
from .company_domains import SHARED_MAIL, PublicDomain, lookalike_reason, recruiter_domain, website_domain
from .company_metadata import CompanyMetadata, DNSResult, RDAPResult

MCA_URL = "https://www.mca.gov.in/content/mca/global/en/mca/master-data/MDS.html"
UDYAM_URL = "https://udyamregistration.gov.in/Udyam_Verify.aspx"
IANA_URL = "https://www.iana.org/assignments/rdap-dns"
COMPANY_ID = re.compile(r"(?:[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}|[A-Z]{3}-[0-9]{4})")
UDYAM_ID = re.compile(r"UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}")


class InvalidCompanyInput(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


def input_domain(value: str, field: str) -> PublicDomain | None:
    if not value:
        return None
    try:
        return website_domain(value) if field == "company_website" else recruiter_domain(value)
    except ValueError as error:
        raise InvalidCompanyInput(field, str(error)) from error


def registration_checks(data: CompanyCheckInput) -> list[CheckEvidence]:
    company_id, udyam = data.company_id.upper(), data.udyam_number.upper()
    if company_id:
        mca_observed = (
            "The identifier matches a CIN or LLPIN format." if COMPANY_ID.fullmatch(company_id)
            else "The identifier does not match the usual CIN or LLPIN format."
        )
    else:
        mca_observed = "No CIN or LLPIN was provided. The portal supports company or LLP name searches."
    if udyam:
        udyam_observed = (
            "The identifier matches the Udyam number format." if UDYAM_ID.fullmatch(udyam)
            else "Use the format UDYAM-XX-00-0000000."
        )
    else:
        udyam_observed = "No Udyam registration number was provided."
    return [
        CheckEvidence(
            check="MCA company or LLP master data", status="manual_verification_required",
            observed=mca_observed, source="Ministry of Corporate Affairs", source_url=MCA_URL,
            limitations="OfferLens checks the format locally. Registration details and any portal challenges are checked by you.",
            next_action="Open Master Data Services and search by legal name, CIN or LLPIN. Compare the registered name, status and address with the offer.",
        ),
        CheckEvidence(
            check="Udyam registration", status="manual_verification_required",
            observed=udyam_observed, source="Ministry of Micro, Small & Medium Enterprises", source_url=UDYAM_URL,
            limitations="Udyam covers participating Indian MSMEs. An enterprise may have no applicable registration.",
            next_action="If the company claims Udyam registration, enter its number and complete the portal's challenge. Compare the enterprise details with your offer.",
        ),
    ]


def comparison(company: PublicDomain | None, recruiter: PublicDomain | None) -> list[CheckEvidence]:
    if not (company and recruiter):
        return [CheckEvidence(
            check="Recruiter and company domains", status="unable_to_verify",
            observed="Both a company domain and a recruiter email address are required for comparison.",
            source="Provided details", limitations="A domain comparison cannot identify an individual or confirm authorization.",
            next_action="Confirm the company's official domain independently, then enter the recruiter address.",
        )]
    matches = company.organization == recruiter.organization
    same_host = company.host == recruiter.host
    if matches:
        observed = (
            f"Both inputs use {company.host}." if same_host else
            f"{company.host} and {recruiter.host} share the organizational domain {company.organization}."
        )
    else:
        observed = f"The claimed company uses {company.organization}. The recruiter uses {recruiter.organization}."
        if recruiter.organization in SHARED_MAIL:
            observed += " The recruiter domain is a shared email provider."
    results = [CheckEvidence(
        check="Recruiter and company domains", status="details_match" if matches else "discrepancy_detected",
        observed=observed, source="Provided details and Public Suffix List",
        limitations="An agency or a shared mail provider may be legitimate. Matching domains cannot confirm a mailbox, sender or hiring authority.",
        next_action="Use an independently obtained company contact to confirm the recruiter, agency and role.",
    )]
    similar = lookalike_reason(company, recruiter)
    if not matches:
        results.append(CheckEvidence(
            check="Lookalike spelling", status="discrepancy_detected" if similar else "unable_to_verify",
            observed=similar or "No similarity pattern matched the two provided domains.",
            source="Local spelling, character and subdomain comparison",
            limitations="These checks compare the two supplied names only. Unrelated organizations can have similar names.",
            next_action="Compare the exact domain with one published by the organization before relying on the message.",
        ))
    return results


def address_evidence(host: str, ipv4: DNSResult, ipv6: DNSResult) -> CheckEvidence:
    addresses = (*ipv4.values, *ipv6.values)
    errors = ipv4.state == "error" or ipv6.state == "error"
    restricted = ipv4.non_public or ipv6.non_public
    if addresses:
        observed = f"{host} has public address records: {', '.join(addresses[:6])}."
        if restricted:
            observed += " Non-public addresses were omitted."
        if errors:
            observed += " One record type was unavailable."
    elif restricted:
        observed = f"{host} returned non-public addresses only."
    elif errors:
        observed = f"The resolver could not complete the address lookup for {host}."
    else:
        observed = f"No public A or AAAA records were returned for {host}."
    return CheckEvidence(
        check=f"DNS address records for {host}", status="record_found" if addresses else "unable_to_verify",
        observed=observed, source="DNS resolver · A/AAAA",
        limitations="DNS records can change or vary by resolver. A DNS record does not establish who controls a website.",
        next_action="Confirm you have the correct official hostname before relying on its DNS records.",
    )


def mx_evidence(host: str, result: DNSResult) -> CheckEvidence:
    if result.null_mx:
        observed = f"{host} publishes a null MX record, indicating it does not accept incoming email."
    elif result.values:
        observed = f"{host} lists these mail exchangers: {', '.join(result.values)}."
    elif result.state == "absent":
        observed = f"No explicit MX records were returned for {host}."
    else:
        observed = f"The mail exchanger lookup for {host} could not be completed."
    return CheckEvidence(
        check=f"Mail exchanger records for {host}", status="record_found" if result.state == "found" else "unable_to_verify",
        observed=observed, source="DNS resolver · MX",
        limitations="MX records describe incoming mail routing. Some domains without explicit MX use an address fallback. This check cannot authenticate an email or verify a mailbox.",
        next_action="Confirm the recruiter address with a company contact you found independently.",
    )


def rdap_evidence(domain: PublicDomain, result: RDAPResult) -> CheckEvidence:
    name = domain.organization
    if result.state == "found":
        observed = f"The registry returned a registration record for {name}."
        observed += f" Registration date: {result.registered}." if result.registered else " Registration date was not provided."
        if result.expires:
            observed += f" Published expiration date: {result.expires}."
    elif result.state == "absent":
        observed = f"The registry returned no matching registration record for {name}."
    elif result.state == "unsupported":
        observed = (
            f"{name} is on a shared hosting suffix. Registry records describe the provider rather than the specific account."
            if domain.shared_host else f"No supported registry RDAP endpoint is configured for {name}."
        )
    else:
        observed = f"The registry lookup for {name} could not be completed."
    return CheckEvidence(
        check=f"Public domain registration for {name}", status="record_found" if result.state == "found" else "unable_to_verify",
        observed=observed, source="Registry RDAP" if result.source else "IANA RDAP bootstrap coverage",
        source_url=result.source or IANA_URL,
        limitations="Registries may omit or redact data. Registration dates can change after re-registration. A date or missing record cannot establish employer legitimacy.",
        next_action="Cross-check the domain through independently published company contact information.",
    )


async def check_company(data: CompanyCheckInput, metadata: CompanyMetadata) -> CompanyCheckReport:
    if not any((data.company_name, data.company_website, data.recruiter_email, data.company_id, data.udyam_number)):
        raise InvalidCompanyInput("", "Enter at least one company or recruiter detail.")
    company = input_domain(data.company_website, "company_website")
    recruiter = input_domain(data.recruiter_email, "recruiter_email")
    domains = list({item.organization: item for item in (company, recruiter) if item}.values())
    hosts = list(dict.fromkeys(item.host for item in (company, recruiter) if item))
    checks = [
        CheckEvidence(
            check="Domain syntax", status="details_match", observed=f"{host} is a syntactically valid public domain name.",
            source="Local IDNA and Public Suffix List validation",
            limitations="Syntax validation checks the name's form only. It cannot establish control or affiliation.",
            next_action="Compare the spelling with a domain published through an independent company source.",
        ) for host in hosts
    ]
    checks.extend(comparison(company, recruiter))
    # Address rows refer to the exact submitted hostnames. Company mail uses the
    # organizational domain, while recruiter mail uses the actual email host.
    mx_hosts = list(dict.fromkeys(host for host in (
        company.organization if company else None, recruiter.host if recruiter else None,
    ) if host))

    async def addresses(host: str) -> CheckEvidence:
        ipv4, ipv6 = await asyncio.gather(metadata.dns(host, "A"), metadata.dns(host, "AAAA"))
        return address_evidence(host, ipv4, ipv6)

    async def mail(host: str) -> CheckEvidence:
        return mx_evidence(host, await metadata.dns(host, "MX"))

    async def registration(domain: PublicDomain) -> CheckEvidence:
        return rdap_evidence(domain, await metadata.rdap(domain))

    checks.extend(await asyncio.gather(
        *(addresses(host) for host in hosts),
        *(mail(host) for host in mx_hosts),
        *(registration(domain) for domain in domains),
    ))
    checks.extend(registration_checks(data))
    return CompanyCheckReport(
        company_name=data.company_name, company_domain=company.host if company else None,
        recruiter_domain=recruiter.host if recruiter else None, checks=checks,
    )
