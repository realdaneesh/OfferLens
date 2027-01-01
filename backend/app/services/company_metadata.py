"""Bounded DNS and registry RDAP queries. User hosts are DNS data only."""
import asyncio
import ipaddress
import json
import re
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from time import monotonic
from typing import Generic, Literal, TypeVar

import dns.asyncresolver
import dns.exception
import dns.resolver
import httpx

from .company_domains import PublicDomain, public_domain

# Fixed HTTPS registry endpoints selected from the IANA RDAP bootstrap.
# The requested name appears only in the validated /domain/<name> path.
RDAP_SERVICES = {
    "com": "https://rdap.verisign.com/com/v1/",
    "net": "https://rdap.verisign.com/net/v1/",
    "org": "https://rdap.publicinterestregistry.org/rdap/",
    "in": "https://rdap.nixiregistry.in/rdap/",
    "uk": "https://rdap.nominet.uk/uk/",
}
DNS_SECONDS = 1.8
RDAP_SECONDS = 4.0
MAX_RDAP_BYTES = 128 * 1024
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
RecordType = Literal["A", "AAAA", "MX"]
ResultType = Literal["found", "absent", "error", "unsupported"]
T = TypeVar("T")


class MetadataCache(Generic[T]):
    """Keep at most capacity public results and coalesce concurrent lookups."""

    def __init__(self, capacity: int = 512, clock: Callable[[], float] = monotonic):
        self.capacity = capacity
        self.clock = clock
        self.entries: OrderedDict[str, tuple[float, T]] = OrderedDict()
        self.pending: dict[str, asyncio.Task[T]] = {}

    async def get(self, key: str, load: Callable[[], Awaitable[tuple[T, int]]]) -> T:
        cached = self.entries.get(key)
        if cached and cached[0] > self.clock():
            self.entries.move_to_end(key)
            return cached[1]
        self.entries.pop(key, None)
        task = self.pending.get(key)
        if task is None:
            task = asyncio.create_task(self._fill(key, load))
            self.pending[key] = task
        return await asyncio.shield(task)

    async def _fill(self, key: str, load: Callable[[], Awaitable[tuple[T, int]]]) -> T:
        try:
            result, ttl = await load()
            if ttl:
                self.entries[key] = (self.clock() + ttl, result)
                if len(self.entries) > self.capacity:
                    self.entries.popitem(last=False)
            return result
        finally:
            self.pending.pop(key, None)


@dataclass(frozen=True)
class DNSResult:
    state: ResultType
    values: tuple[str, ...] = ()
    non_public: bool = False
    null_mx: bool = False


@dataclass(frozen=True)
class RDAPResult:
    state: ResultType
    source: str | None = None
    registered: str | None = None
    expires: str | None = None


def public_address(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast and not ip.is_reserved and not ip.is_loopback


def dns_answer(answer, record_type: RecordType) -> DNSResult:
    if record_type == "MX":
        entries = [(record.preference, record.exchange.to_text().rstrip(".").lower()) for record in answer]
        if entries == [(0, "")]:
            return DNSResult("found", null_mx=True)
        valid = [
            f"{preference} {host}" for preference, host in sorted(entries)
            if host and len(host) <= 253 and all(DNS_LABEL.fullmatch(label) for label in host.split("."))
        ]
        return DNSResult("found", tuple(valid[:6])) if valid and all(host for _, host in entries) else DNSResult("error")
    addresses = sorted({record.address for record in answer})
    public = tuple(address for address in addresses if public_address(address))
    return DNSResult("found", public[:6], len(public) != len(addresses))


def event_dates(data: dict) -> dict[str, str]:
    result = {}
    events = data.get("events")
    if not isinstance(events, list):
        return result
    for event in events[:64]:
        if not isinstance(event, dict):
            continue
        action = event.get("eventAction")
        value = event.get("eventDate")
        if action not in ("registration", "expiration") or not isinstance(value, str) or len(value) > 45:
            continue
        try:
            result[action] = datetime.fromisoformat(value).date().isoformat()
        except ValueError:
            continue
    return result


class CompanyMetadata:
    def __init__(self, http: httpx.AsyncClient, resolver=None):
        self.http = http
        self.resolver = resolver
        self.dns_cache = MetadataCache[DNSResult]()
        self.rdap_cache = MetadataCache[RDAPResult]()

    async def dns(self, host: str, record_type: RecordType) -> DNSResult:
        # The only socket peer for DNS is the configured resolver.
        validated = public_domain(host).host
        return await self.dns_cache.get(f"{record_type}:{validated}", lambda: self._resolve(validated, record_type))

    async def _resolve(self, host: str, record_type: RecordType) -> tuple[DNSResult, int]:
        try:
            if self.resolver is None:
                self.resolver = dns.asyncresolver.Resolver()
            async with asyncio.timeout(DNS_SECONDS + 0.2):
                answer = await self.resolver.resolve(
                    f"{host}.", record_type, search=False, lifetime=DNS_SECONDS,
                )
                result = dns_answer(answer, record_type)
                return result, min(20 if result.state == "error" else 300, answer.rrset.ttl)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return DNSResult("absent"), 45
        except (dns.exception.DNSException, TimeoutError, OSError, ValueError):
            return DNSResult("error"), 20

    async def rdap(self, domain: PublicDomain) -> RDAPResult:
        parsed = public_domain(domain.organization)
        endpoint = RDAP_SERVICES.get(parsed.suffix.rsplit(".", 1)[-1])
        if domain.shared_host or parsed.shared_host or not endpoint:
            return RDAPResult("unsupported")
        name = parsed.organization
        return await self.rdap_cache.get(name, lambda: self._registration(name, endpoint))

    async def _registration(self, name: str, endpoint: str) -> tuple[RDAPResult, int]:
        failure = RDAPResult("error", endpoint)
        try:
            async with asyncio.timeout(RDAP_SECONDS):
                async with self.http.stream(
                    "GET", endpoint + "domain/" + name, follow_redirects=False,
                    headers={"Accept": "application/rdap+json, application/json", "Accept-Encoding": "identity"},
                ) as response:
                    if response.status_code == 404:
                        return RDAPResult("absent", endpoint), 300
                    if (
                        response.status_code != 200
                        or response.headers.get("content-encoding", "identity").lower() != "identity"
                    ):
                        return failure, 30
                    size = response.headers.get("content-length", "")
                    if size.isdecimal() and (len(size) > 8 or int(size) > MAX_RDAP_BYTES):
                        return failure, 30
                    payload = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        payload.extend(chunk)
                        if len(payload) > MAX_RDAP_BYTES:
                            return failure, 30
                    data = json.loads(payload)
        except (httpx.HTTPError, TimeoutError, OSError, ValueError, RecursionError):
            return failure, 30

        if not isinstance(data, dict) or data.get("objectClassName") != "domain":
            return failure, 30
        label = data.get("ldhName")
        if not isinstance(label, str) or label.rstrip(".").lower() != name:
            return failure, 30
        dates = event_dates(data)
        return RDAPResult("found", endpoint, dates.get("registration"), dates.get("expiration")), 3600
