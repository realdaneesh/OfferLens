"""Normalize public DNS names without resolving or visiting submitted URLs."""
import ipaddress
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

import idna
import tldextract

# The package's bundled Public Suffix List includes shared hosting boundaries.
# Empty URLs and a disabled disk cache keep normalization entirely local.
SUFFIXES = tldextract.TLDExtract(
    suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True,
)
ATOMS = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
RESERVED = {"localhost", "local", "localdomain", "internal", "invalid", "test", "example", "onion", "home.arpa"}
SHARED_MAIL = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
    "icloud.com", "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "zoho.com",
}
SKELETON = str.maketrans({
    "0": "o", "1": "l", "3": "e", "5": "s", "7": "t", "-": "",
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y",
    "і": "i", "ј": "j", "ѕ": "s", "ӏ": "l", "α": "a", "ο": "o", "ρ": "p",
    "ε": "e", "κ": "k", "τ": "t", "ι": "i", "χ": "x",
})


@dataclass(frozen=True)
class PublicDomain:
    host: str
    organization: str
    label: str
    suffix: str
    shared_host: bool


def public_domain(value: str) -> PublicDomain:
    if not value or len(value) > 254 or value.endswith(".."):
        raise ValueError("Enter a public domain such as example.com.")
    try:
        host = idna.encode(value.removesuffix("."), uts46=True, std3_rules=True).decode("ascii").lower().removesuffix(".")
    except idna.IDNAError as error:
        raise ValueError("Enter a valid public domain, without spaces or an IP address.") from error
    if any(host == suffix or host.endswith("." + suffix) for suffix in RESERVED):
        raise ValueError("Local, reserved and internal names cannot be checked.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("Enter a public domain name instead of an IP address.")
    parsed = SUFFIXES(host)
    if not parsed.domain or not parsed.suffix:
        raise ValueError("Use a domain with a recognized public suffix such as .com or .in.")
    return PublicDomain(host, parsed.top_domain_under_public_suffix, parsed.domain, parsed.suffix, parsed.is_private)


def website_domain(value: str) -> PublicDomain:
    if any(character.isspace() or ord(character) < 32 or character == "\\" for character in value):
        raise ValueError("Enter a public domain or a valid HTTP(S) website address.")
    if value.startswith("//"):
        raise ValueError("Use a bare domain or a website starting with https://.")
    try:
        url = urlsplit(value if "://" in value else "https://" + value)
        if (
            url.scheme not in {"http", "https"} or not url.hostname or "@" in url.netloc
            or ":" in url.netloc or "%" in url.netloc
        ):
            raise ValueError
    except ValueError as error:
        raise ValueError("Use a public domain or HTTP(S) URL without credentials or a custom port.") from error
    return public_domain(url.hostname)


def recruiter_domain(value: str) -> PublicDomain:
    local, separator, host = value.rpartition("@")
    if not separator or not ATOMS.fullmatch(local) or len(local) > 64 or len(value) > 254 or host.endswith("."):
        raise ValueError("Enter a single email address such as recruiter@example.com.")
    return public_domain(host)


def skeleton(label: str) -> str:
    decoded = idna.decode(label)
    return "".join(character for character in unicodedata.normalize("NFKD", decoded.casefold())
                   if not unicodedata.combining(character)).translate(SKELETON)


def one_edit(first: str, second: str) -> bool:
    if abs(len(first) - len(second)) > 1:
        return False
    if len(first) != len(second):
        shorter, longer = sorted((first, second), key=len)
        return any(longer[:index] + longer[index + 1:] == shorter for index in range(len(longer)))
    differences = [index for index, pair in enumerate(zip(first, second, strict=True)) if pair[0] != pair[1]]
    if len(differences) <= 1:
        return True
    if len(differences) != 2:
        return False
    left, right = differences
    return right - left == 1 and first[left] == second[right] and first[right] == second[left]


def lookalike_reason(company: PublicDomain, recruiter: PublicDomain) -> str | None:
    if company.organization == recruiter.organization:
        return None
    labels = recruiter.host.split(".")
    trusted = company.organization.split(".")
    # Detect an authentic-looking domain embedded in another site's subdomain.
    if any(labels[index:index + len(trusted)] == trusted
           for index in range(len(labels) - len(trusted))):
        return "The recruiter hostname embeds the claimed company domain before a different domain ending."
    first, second = skeleton(company.label), skeleton(recruiter.label)
    if first == second:
        return "The domains have the same-looking name or differ mainly by their domain ending."
    if min(len(first), len(second)) >= 4 and one_edit(first, second):
        return "The domain names differ by a small spelling change."
    if any(second == first + suffix or second == suffix + first
           for suffix in ("jobs", "careers", "recruitment", "hiring", "hr")):
        return "The recruiter domain appends or prepends hiring-related wording to the company name."
    return None
