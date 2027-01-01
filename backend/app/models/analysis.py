from typing import Literal

from pydantic import BaseModel, Field, model_validator

MAX_TEXT_CHARACTERS = 100_000


class PageSpan(BaseModel):
    page_number: int = Field(ge=1, le=25)
    start: int = Field(ge=0)
    end: int = Field(ge=1)


class AnalysisInput(BaseModel):
    text: str = Field(max_length=MAX_TEXT_CHARACTERS)
    page_spans: list[PageSpan] = Field(default_factory=list, max_length=25)

    @model_validator(mode="after")
    def validate_page_spans(self):
        previous_end = 0
        previous_number = 0
        for page in self.page_spans:
            if (
                not previous_end <= page.start < page.end <= len(self.text)
                or page.page_number <= previous_number
                or self.text[previous_end:page.start].strip()
            ):
                raise ValueError("Invalid page spans")
            previous_end, previous_number = page.end, page.page_number
        if self.page_spans and self.text[previous_end:].strip():
            raise ValueError("Page spans do not cover the text")
        return self


class Passage(BaseModel):
    text: str
    start: int
    end: int


class Detail(BaseModel):
    value: str
    evidence: Passage


class EmploymentDetails(BaseModel):
    company_name: Detail | None = None
    job_title: Detail | None = None
    employment_type: Detail | None = None
    compensation: Detail | None = None
    duration: Detail | None = None
    joining_date: Detail | None = None
    work_location: Detail | None = None
    notice_period: Detail | None = None
    probation_period: Detail | None = None
    employment_conditions: list[Passage] | None = None


class Concern(BaseModel):
    category: str
    evidence: Passage
    explanation: str
    question: str
    requires_review: bool = False
    related_evidence: Passage | None = None


class ClauseEvidence(Passage):
    page_number: int | None = None


class ClassifiedClause(BaseModel):
    evidence: ClauseEvidence
    labels: list[str]


class ClauseClassification(BaseModel):
    model: Literal["tfidf", "minilm", "hybrid"]
    total_clauses: int
    clauses: list[ClassifiedClause]


class FinancialObligation(BaseModel):
    kind: Literal[
        "payroll_deduction", "final_settlement_deduction", "training_repayment",
        "minimum_service", "liquidated_damages", "early_exit_charge", "repayment",
    ]
    evidence: Passage
    amount: Passage | None = None
    condition: Passage | None = None
    responsible_party: Passage | None = None
    duration: Passage | None = None


ComparisonKey = Literal[
    "company_name", "job_title", "compensation", "guaranteed_pay", "variable_pay",
    "duration", "work_location", "work_mode", "probation_period", "notice_period",
    "employment_bond", "benefits", "financial_obligations",
]


class ComparisonPay(BaseModel):
    basis: str
    currency: str | None = None
    period: str | None = None
    annual_equivalent: str | None = None


class ComparisonTerm(BaseModel):
    value: str
    evidence: Passage
    state: Literal["stated", "absent", "unknown"] = "stated"
    pay: ComparisonPay | None = None


class AnalysisReport(BaseModel):
    details: EmploymentDetails
    concerns: list[Concern]
    clause_classification: ClauseClassification | None = None
    financial_obligations: list[FinancialObligation] = Field(default_factory=list)
    comparison_terms: dict[ComparisonKey, list[ComparisonTerm]] = Field(default_factory=dict)
    classification_status: Literal["model", "rules_only"] = "rules_only"
    fallback_reason: Literal["model_unavailable", "model_busy", "model_error"] | None = None
    model_inference_ms: float | None = None


class ExtractedPage(BaseModel):
    page_number: int
    method: Literal["text", "ocr", "unreadable"]
    text: str
    issue: str | None = None


class ExtractedDocument(BaseModel):
    text: str
    page_count: int
    image_only_pages: list[int]
    pages: list[ExtractedPage]
    ocr_duration_ms: float = 0.0
