from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CheckStatus = Literal[
    "record_found", "details_match", "discrepancy_detected", "unable_to_verify", "manual_verification_required",
]


class CompanyCheckInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    company_name: str = Field(default="", max_length=160)
    company_website: str = Field(default="", max_length=500)
    recruiter_email: str = Field(default="", max_length=254)
    company_id: str = Field(default="", max_length=32)
    udyam_number: str = Field(default="", max_length=32)


class CheckEvidence(BaseModel):
    check: str
    status: CheckStatus
    observed: str
    source: str
    source_url: str | None = None
    limitations: str
    next_action: str


class CompanyCheckReport(BaseModel):
    company_name: str
    company_domain: str | None = None
    recruiter_domain: str | None = None
    checks: list[CheckEvidence]
