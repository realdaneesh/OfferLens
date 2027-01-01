"""Review payment findings with explicit language about an obligation."""
import re

from ..models.analysis import ClassifiedClause, Concern, Passage
from .analysis import AMOUNT_PATTERN, CONTRAST, RULES, is_negated

PAYMENT_RULES = {category: (pattern, explanation, question) for category, pattern, explanation, question in RULES
                 if category in {"Upfront fee", "Security deposit"}}
OBLIGATION = re.compile(
    r"\b(?:pay|payment (?:is|must)|transfer|send|remit|submit|collect(?:ed|s)?|charged|charge(?:d)? to|"
    r"required|requires?|payable|mandatory|necessary|due|owe|needs?|needed|lodge|responsible for|"
    r"must|shall|applies|apply)\b", re.I
)
EXEMPT = re.compile(
    r"\b(?:(?:is|are|remain(?:s)?)\s+(?:entirely\s+)?optional|"
    r"(?:will not|won['’]t|never|do(?:es)? not|don['’]t)\s+(?:ask (?:you )?for|request|collect|charge|require|deduct)\b|"
    r"(?:fee|deposit|payment)\s+(?:is\s+)?(?:for reference only|not a condition))\b",
    re.I,
)
MENTION = re.compile(r"\b(?:mention|refer to|referencing|list|lists|reference)\b", re.I)
# The candidate must be asked to pay for a recruitment step in order to start
# or qualify. An embedding prediction alone can never create a finding.
PAY_TO_JOIN = re.compile(
    r"\b(?:pay|reimburse|send|transfer)\b[^.;]{0,70}\b(?:training|certification|orientation|equipment|enrolment)\b"
    r"[^.;]{0,65}\b(?:before (?:you can |your |the )?(?:join|start|begin|get the (?:job|role))|"
    r"to (?:qualify|secure the (?:job|role)|begin work|take up the (?:role|post)))\b", re.I
)


def has_payment_obligation(text: str, pattern: re.Pattern[str]) -> bool:
    normalised = " ".join(text.split())
    for segment in CONTRAST.split(normalised):
        for match in pattern.finditer(segment):
            if is_negated(segment, match) or EXEMPT.search(segment):
                continue
            # A named fee and explicitly quoted price can state an obligation
            # without a verb, but a price merely referenced is insufficient.
            if OBLIGATION.search(segment) or (
                not MENTION.search(segment) and AMOUNT_PATTERN.search(segment[match.end():])
            ):
                return True
    return False


def review_concerns(concerns: list[Concern], clauses: list[ClassifiedClause]) -> list[Concern]:
    reviewed = [
        concern for concern in concerns
        if concern.category not in PAYMENT_RULES
        or has_payment_obligation(concern.evidence.text, PAYMENT_RULES[concern.category][0])
    ]
    _, explanation, question = PAYMENT_RULES["Upfront fee"]
    for clause in clauses:
        if "upfront_payment" not in clause.labels:
            continue
        source = clause.evidence
        segment = " ".join(source.text.split())
        match = PAY_TO_JOIN.search(segment)
        if not match or EXEMPT.search(segment) or is_negated(segment, match):
            continue
        if any(
            item.category == "Upfront fee"
            and item.evidence.start <= source.start and item.evidence.end >= source.end
            for item in reviewed
        ):
            continue
        reviewed.append(Concern(
            category="Upfront fee",
            evidence=Passage(text=source.text, start=source.start, end=source.end),
            explanation=explanation,
            question=question,
        ))
    return sorted(reviewed, key=lambda item: item.evidence.start)
