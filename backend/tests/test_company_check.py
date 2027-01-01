import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import dns.exception
import dns.resolver
import httpx
from fastapi import HTTPException

from app.api.company import CompanyBudget, client_key
from app.main import app
from app.services.company_domains import lookalike_reason, public_domain, recruiter_domain, website_domain
from app.services.company_metadata import CompanyMetadata, DNSResult, MetadataCache, RDAPResult


class DomainTests(unittest.TestCase):
    def test_canonical_domain_and_public_suffix(self):
        domain = website_domain("https://CAREERS.Example.co.in/jobs?opening=57")
        self.assertEqual(domain.host, "careers.example.co.in")
        self.assertEqual(domain.organization, "example.co.in")
        self.assertEqual(public_domain("EXAMPLE.COM.").host, "example.com")
        self.assertEqual(public_domain("café.fr").host, "xn--caf-dma.fr")
        self.assertEqual(recruiter_domain("first.last+jobs@sub.example.com").organization, "example.com")
        self.assertNotEqual(public_domain("first.github.io").organization, public_domain("second.github.io").organization)

    def test_blocks_private_literal_and_malformed_input(self):
        for value in (
            "localhost", "worker.local", "intranet.internal", "localhost.example", "127.0.0.1",
            "[::1]", "https://[::ffff:127.0.0.1]", "example.com:443", "https://user@example.com",
            "https://example.com\\@127.0.0.1", "https://%65xample.com", "http://169.254.169.254",
            "http://2130706433", "https://example.com\r\n", "file:///etc/passwd", "//example.com",
            "-odd.example.com", "example..com", "co.in", "example.invalid",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                website_domain(value)
        for value in ("Recruiter <a@example.com>", "a..b@example.com", "a@[127.0.0.1]", "a@localhost"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                recruiter_domain(value)

    def test_detects_lookalikes_and_embedded_domains(self):
        company = public_domain("example.com")
        for domain in ("examp1e.com", "exmaple.net", "еxample.com", "example-careers.com", "example.com.other.net"):
            with self.subTest(domain=domain):
                self.assertIsNotNone(lookalike_reason(company, public_domain(domain)))
        for domain in ("jobs.example.com", "gmail.com"):
            self.assertIsNone(lookalike_reason(company, public_domain(domain)))


class Answer(list):
    rrset = SimpleNamespace(ttl=120)


class MetadataTests(unittest.IsolatedAsyncioTestCase):
    async def test_dns_absolute_public_queries_cache_and_null_mx(self):
        resolver = AsyncMock()
        exchange = SimpleNamespace(to_text=lambda: ".")
        resolver.resolve.side_effect = [
            Answer([SimpleNamespace(address="192.0.2.1"), SimpleNamespace(address="8.8.4.4"),
                    SimpleNamespace(address="::ffff:127.0.0.1"), SimpleNamespace(address="10.2.1.3")]),
            Answer([SimpleNamespace(preference=0, exchange=exchange)]),
        ]
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: self.fail("Unexpected HTTP"))) as http:
            metadata = CompanyMetadata(http, resolver)
            value = await metadata.dns("example.com", "A")
            self.assertTrue(value.non_public)
            self.assertEqual(value.values, ("8.8.4.4",))
            self.assertEqual(await metadata.dns("EXAMPLE.COM", "A"), value)
            self.assertTrue((await metadata.dns("example.com", "MX")).null_mx)
        self.assertEqual(resolver.resolve.await_count, 2)
        resolver.resolve.assert_any_await("example.com.", "A", search=False, lifetime=1.8)

    async def test_dns_missing_and_timeout(self):
        resolver = AsyncMock()
        resolver.resolve.side_effect = [dns.resolver.NoAnswer(), dns.exception.Timeout()]
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: self.fail("Unexpected HTTP"))) as http:
            metadata = CompanyMetadata(http, resolver)
            self.assertEqual((await metadata.dns("example.com", "MX")).state, "absent")
            self.assertEqual((await metadata.dns("example.com", "AAAA")).state, "error")

    async def test_rdap_fixed_peer_and_public_fields_only(self):
        requests = []

        def handle(request):
            requests.append(request)
            return httpx.Response(200, json={
                "objectClassName": "domain", "ldhName": "EXAMPLE.COM",
                "events": [{"eventAction": "registration", "eventDate": "1995-08-14T04:00:00Z"}],
                "entities": [{"irrelevant": "private display fields ignored"}],
                "links": [{"href": "https://127.0.0.1/"}],
            })

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False) as http:
            metadata = CompanyMetadata(http)
            domain = website_domain("https://careers.example.com/path?ignore=email")
            found, cached = await asyncio.gather(metadata.rdap(domain), metadata.rdap(domain))
            self.assertEqual(found, RDAPResult("found", "https://rdap.verisign.com/com/v1/", "1995-08-14"))
            self.assertEqual(cached, found)
            self.assertEqual((await metadata.rdap(public_domain("tenant.github.io"))).state, "unsupported")
        self.assertEqual([str(request.url) for request in requests], ["https://rdap.verisign.com/com/v1/domain/example.com"])

    async def test_rdap_does_not_follow_redirects_or_accept_wrong_large_or_encoded_records(self):
        for status, options, state in (
            (302, {"headers": {"Location": "http://127.0.0.1/"}}, "error"),
            (404, {}, "absent"),
            (429, {}, "error"),
            (200, {"json": {"objectClassName": "domain", "ldhName": "other.com"}}, "error"),
            (200, {"headers": {"Content-Length": str(129 * 1024)}}, "error"),
            (200, {"headers": {"Content-Encoding": "gzip"}}, "error"),
        ):
            with self.subTest(status=status, options=options):
                send = AsyncMock(side_effect=lambda _: httpx.Response(status, **options))
                async with httpx.AsyncClient(transport=httpx.MockTransport(send), follow_redirects=True) as http:
                    result = await CompanyMetadata(http).rdap(public_domain("example.com"))
                self.assertEqual(result.state, state)
                send.assert_awaited_once()

    async def test_rdap_absolute_timeout_and_bounded_cache(self):
        async def slow(_):
            await asyncio.sleep(1)
            return httpx.Response(500)

        async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as http:
            with patch("app.services.company_metadata.RDAP_SECONDS", 0.02):
                result = await CompanyMetadata(http).rdap(public_domain("example.com"))
        self.assertEqual(result.state, "error")

        seconds = [0]
        cache = MetadataCache[str](capacity=1, clock=lambda: seconds[0])
        fetch = AsyncMock(return_value=("record", 2))
        self.assertEqual(await cache.get("one", fetch), "record")
        await cache.get("one", fetch)
        fetch.assert_awaited_once()
        seconds[0] = 3
        await cache.get("one", fetch)
        await cache.get("two", fetch)
        self.assertEqual(list(cache.entries), ["two"])
        self.assertEqual(fetch.await_count, 3)


class BudgetTests(unittest.TestCase):
    def test_per_peer_global_and_concurrency_limits(self):
        seconds = [0]
        budget = CompanyBudget(clock=lambda: seconds[0])
        for _ in range(8):
            budget.admit("same")
        with self.assertRaises(HTTPException) as busy:
            budget.admit("other")
        self.assertEqual(busy.exception.status_code, 503)
        for _ in range(8):
            budget.release()
        with self.assertRaises(HTTPException) as limited:
            budget.admit("same")
        self.assertEqual(limited.exception.status_code, 429)
        self.assertEqual(limited.exception.headers["Retry-After"], "60")
        for index in range(52):
            budget.admit(str(index))
            budget.release()
        with self.assertRaises(HTTPException) as global_limit:
            budget.admit("another")
        self.assertEqual(global_limit.exception.status_code, 429)
        seconds[0] = 60
        budget.admit("same")
        budget.release()
        self.assertEqual(len(budget.recent), 1)
        self.assertEqual(client_key("2001:db8::1"), client_key("2001:db8::2"))
        self.assertEqual(client_key("::ffff:127.0.0.1"), client_key("127.0.0.1"))


class CompanyCheckAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.metadata = SimpleNamespace(
            dns=AsyncMock(side_effect=lambda host, kind: DNSResult("found", ("8.8.8.8",)) if kind == "A"
                          else DNSResult("found", ("10 mx.example.com",)) if kind == "MX"
                          else DNSResult("absent")),
            rdap=AsyncMock(return_value=RDAPResult("absent", "https://rdap.verisign.com/com/v1/")),
        )
        self.enterContext(patch.object(app.state, "company_budget", CompanyBudget(), create=True))
        self.enterContext(patch.object(app.state, "company_metadata", self.metadata, create=True))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ))

    async def test_match_mismatch_and_registry_evidence(self):
        response = await self.client.post("/api/company-check", json={
            "company_name": "Example organisation", "company_website": "https://www.example.com/a",
            "recruiter_email": "hiring+private@jobs.example.com", "company_id": "AAA-1234",
            "udyam_number": "UDYAM-MH-01-1234567",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        report = response.json()
        self.assertEqual(report["company_domain"], "www.example.com")
        self.assertEqual(report["recruiter_domain"], "jobs.example.com")
        self.assertNotIn("hiring+private", response.text)
        checks = {item["check"]: item for item in report["checks"]}
        self.assertEqual(checks["Recruiter and company domains"]["status"], "details_match")
        self.assertEqual(checks["Public domain registration for example.com"]["status"], "unable_to_verify")
        self.assertEqual(checks["Udyam registration"]["status"], "manual_verification_required")
        self.metadata.dns.assert_any_await("www.example.com", "A")
        self.metadata.dns.assert_any_await("jobs.example.com", "AAAA")
        self.metadata.dns.assert_any_await("jobs.example.com", "MX")
        second = await self.client.post("/api/company-check", json={
            "company_website": "example.com", "recruiter_email": "hiring@examp1e.com",
        })
        self.assertEqual(second.status_code, 200)
        checks = {item["check"]: item for item in second.json()["checks"]}
        self.assertEqual(checks["Recruiter and company domains"]["status"], "discrepancy_detected")
        self.assertEqual(checks["Lookalike spelling"]["status"], "discrepancy_detected")

    async def test_invalid_and_manual_inputs_do_not_query(self):
        for payload, field in (
            ({"company_website": "http://127.0.0.1/admin"}, "company_website"),
            ({"recruiter_email": "a@localhost"}, "recruiter_email"),
            ({}, ""),
        ):
            response = await self.client.post("/api/company-check", json=payload)
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["detail"]["field"], field)
            self.assertNotIn("127.0.0.1", response.text)
        result = await self.client.post("/api/company-check", json={"company_name": "Example firm"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(sum(item["status"] == "manual_verification_required" for item in result.json()["checks"]), 2)
        self.metadata.dns.assert_not_awaited()
        self.metadata.rdap.assert_not_awaited()

    async def test_request_limits_and_no_offer_text(self):
        response = await self.client.post("/api/company-check", json={"text": "private offer details"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("private offer details", response.text)
        large = await self.client.post("/api/company-check", json={"company_name": "x" * 4096})
        self.assertEqual(large.status_code, 413)
        for _ in range(6):
            response = await self.client.post("/api/company-check", json={"company_name": "Manual lookup"})
            self.assertEqual(response.status_code, 200)
        blocked = await self.client.post("/api/company-check", json={"company_name": "Manual lookup"})
        self.assertEqual(blocked.status_code, 429)
        self.metadata.dns.assert_not_awaited()
        self.metadata.rdap.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
