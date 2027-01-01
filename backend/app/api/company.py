import asyncio
import ipaddress
from collections import Counter, deque
from collections.abc import Callable
from time import monotonic

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import ValidationError

from ..models.company_check import CompanyCheckInput, CompanyCheckReport
from ..services.company_checks import InvalidCompanyInput, check_company
from .request_body import bounded_body, media_type, request_error

router = APIRouter(prefix="/api", tags=["Company verification"])
MAX_CHECK_BODY = 4096
CHECK_SECONDS = 7.0


class CompanyBudget:
    """One-process quotas keyed by the ASGI peer and shared by all lookups."""

    def __init__(self, clock: Callable[[], float] = monotonic):
        self.clock = clock
        self.recent: deque[tuple[float, str]] = deque()
        self.clients: Counter[str] = Counter()
        self.in_flight = 0

    def admit(self, peer: str) -> None:
        now = self.clock()
        while self.recent and self.recent[0][0] <= now - 60:
            _, expired = self.recent.popleft()
            self.clients[expired] -= 1
            if not self.clients[expired]:
                del self.clients[expired]
        if len(self.recent) >= 60 or self.clients[peer] >= 8:
            raise HTTPException(
                429, detail={"code": "check_limit", "message": "Too many company checks. Try again in a minute."},
                headers={"Retry-After": "60", "Cache-Control": "no-store"},
            )
        if self.in_flight >= 8:
            raise HTTPException(
                503, detail={"code": "check_busy", "message": "Company checks are busy. Try again shortly."},
                headers={"Retry-After": "5", "Cache-Control": "no-store"},
            )
        self.recent.append((now, peer))
        self.clients[peer] += 1
        self.in_flight += 1

    def release(self) -> None:
        self.in_flight -= 1


def client_key(host: str) -> str:
    # Group IPv6 clients by /64. The ASGI deployment decides which forwarding
    # proxies are trusted. This endpoint does not trust request headers.
    try:
        address = ipaddress.ip_address(host)
        if isinstance(address, ipaddress.IPv6Address):
            return str(address.ipv4_mapped or ipaddress.IPv6Network((address, 64), strict=False))
        return str(address)
    except ValueError:
        return "unknown"


@router.post(
    "/company-check", response_model=CompanyCheckReport,
    openapi_extra={"requestBody": {
        "required": True, "content": {"application/json": {"schema": CompanyCheckInput.model_json_schema()}},
    }},
)
async def verify_company(request: Request, response: Response) -> CompanyCheckReport:
    """Check reviewed metadata only. This route never receives an offer document."""
    if media_type(request) != "application/json":
        raise request_error(415, "invalid_company_check", "Send company details as JSON.")
    budget: CompanyBudget = request.app.state.company_budget
    budget.admit(client_key(request.client.host if request.client else ""))
    try:
        try:
            async with asyncio.timeout(3.0):
                body = await bounded_body(request, MAX_CHECK_BODY, "The company details request is too large.")
        except TimeoutError:
            raise request_error(408, "check_body_timeout", "Company details took too long to arrive.") from None
        try:
            data = CompanyCheckInput.model_validate_json(body)
        except ValidationError:
            raise request_error(422, "invalid_company_check", "Provide only the supported company or recruiter fields.") from None
        try:
            async with asyncio.timeout(CHECK_SECONDS):
                report = await check_company(data, request.app.state.company_metadata)
        except InvalidCompanyInput as error:
            raise HTTPException(422, detail={
                "code": "invalid_company_check", "field": error.field, "message": str(error),
            }) from None
        except TimeoutError:
            raise request_error(504, "check_timeout", "Public records took too long to respond. Try again shortly.") from None
    finally:
        budget.release()
    response.headers["Cache-Control"] = "no-store"
    return report
