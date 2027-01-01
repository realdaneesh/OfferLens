import re
from collections.abc import Iterator

from ..models.analysis import ClauseEvidence, PageSpan
from .analysis import passages

LABELS = (
    "compensation", "upfront_payment", "fee_exemption", "probation", "notice_period",
    "employment_bond", "financial_penalty", "termination", "working_conditions",
    "personal_information", "acceptance_deadline", "benefits", "confidentiality", "general",
)
MAX_CLASSIFIED_CLAUSES = 300
CLAUSE_BREAK = re.compile(r";|\s+(?=[•▪‣])")


def segment_clauses(text: str, pages: list[PageSpan]) -> Iterator[ClauseEvidence]:
    ranges = ((page.start, page.end, page.page_number) for page in pages) if pages else ((0, len(text), None),)
    for start, end, page_number in ranges:
        for sentence in passages(text[start:end]):
            cursor = start + sentence.start
            length = start + sentence.end
            for boundary in CLAUSE_BREAK.finditer(sentence.text):
                stop = start + sentence.start + boundary.start()
                if clause := evidence(text, cursor, stop, page_number):
                    yield clause
                cursor = start + sentence.start + boundary.end()
            if clause := evidence(text, cursor, length, page_number):
                yield clause


def evidence(text: str, start: int, end: int, page_number: int | None) -> ClauseEvidence | None:
    fragment = text[start:end]
    value = fragment.strip()
    if not any(character.isalnum() for character in value):
        return None
    start += len(fragment) - len(fragment.lstrip())
    return ClauseEvidence(text=value, start=start, end=start + len(value), page_number=page_number)
