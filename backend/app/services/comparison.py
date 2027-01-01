"""Extract comparison evidence locally without assigning an offer a score."""
import re
from decimal import Decimal

from ..models.analysis import ComparisonKey, ComparisonPay, ComparisonTerm, EmploymentDetails, Passage
from .analysis import LABEL_PATTERNS, NARRATIVE_PATTERNS, UNKNOWN

SPLIT = re.compile(
    r";|\||(?:,\s*)?(?:\+|\bplus\b|\band\b)\s+(?=(?:an?\s+)?"
    r"(?:(?:annual|monthly|discretionary|target|performance)\s+)?(?:variable|bonus|commission|incentive)\b)"
    r"|,\s*(?=(?:(?:annual|monthly|discretionary|target|performance)\s+)?"
    r"(?:variable|bonus|commission|incentive|fixed pay)\b)"
    r"|\s+(?:and|but)\s+(?=(?:no\s+)?(?:probation|notice period|employment bond|service bond|benefits)\s*[:–—])",
    re.I,
)
PAY_WORDS = re.compile(
    r"\b(?:ctc|cost to company|take[- ]home|net pay|gross pay|gross salary|salary|stipend|remuneration|"
    r"compensation|(?:base|fixed|guaranteed|variable)(?:\s+(?:cash|component|pay|salary|stipend|amount))?|"
    r"bonus|commission|incentive|wages?|pay)\b", re.I,
)
PAY_CONDITION = re.compile(
    r"\b(?:up to|from|between|subject to|contingent|conditional|depends? on|discretion\w*|"
    r"target|potential|estimated|approx\w*|once|unless|if|after|until|during|first|before|"
    r"performance[- ](?:based|only)|prorat\w*|one[- ]time|signing|completion|"
    r"(?:13|14|thirteenth|fourteenth)(?:th)?\s+(?:months?|monthly|pay(?:ment)?s?|instal[ll]?ments)|"
    r"academic year|part[- ]year)\b", re.I,
)
PAY_UNKNOWN = re.compile(
    r"\b(?:not (?:yet )?(?:specified|stated|disclosed|confirmed)|"
    r"(?:to be|will be) (?:confirmed|discussed|decided|determined)|as per (?:company|industry))\b",
    re.I,
)
PAY_ABSENT = re.compile(
    r"\b(?:unpaid (?:role|internship|position|placement)|(?:role|internship|position|placement) (?:is|will be) unpaid|"
    r"no (?:salary|stipend|compensation|pay) (?:is )?(?:paid|provided|offered))\b", re.I,
)
OBLIGATION_WORDS = re.compile(
    r"\b(?:repay\w*|reimburse\w*|deduct\w*|withh(?:old\w*|eld)|liquidated damages|fees?|"
    r"penalt(?:y|ies)|bond|deposit|notice pay|damages)\b", re.I,
)
MONEY = re.compile(
    r"(?<![\w.,])(?:(?P<prefix>INR\b|USD\b|EUR\b|GBP\b|CAD\b|AUD\b|SGD\b|AED\b|Rs\.?|₹|€|£|\$)\s*)?"
    r"(?P<amount>\d[\d,]{0,15}(?:\.\d{1,4})?)"
    r"(?:\s*(?P<scale>lakhs?|lacs?|lpa|crores?|thousands?|k\b|m\b))?"
    r"(?:\s+(?P<suffix>INR|USD|EUR|GBP|CAD|AUD|SGD|AED)\b)?(?![\w,]|\.\d)",
    re.I,
)
MONEY_RANGE = re.compile(r"^\s*(?:[-–—]|to\b|or\b)\s*(?:(?:INR|USD|GBP|EUR|₹|\$|£|€)\s*)?\d", re.I)
PERIOD = re.compile(
    r"^\s*(?:(?:per|/)\s*(?:calendar\s+)?(?P<named>month|year|annum|week|day|hour)\b"
    r"|(?P<adverb>monthly|annually|yearly|weekly|daily|hourly)\b)", re.I,
)
DECLARED_PERIOD = re.compile(r"\b(monthly|annual|yearly|weekly|daily|hourly)\b", re.I)
PERIODS = {
    "month": "month", "monthly": "month", "year": "year", "annum": "year", "annual": "year",
    "annually": "year", "yearly": "year", "week": "week", "weekly": "week", "day": "day",
    "daily": "day", "hour": "hour", "hourly": "hour",
}
CURRENCY = {"₹": "INR", "RS": "INR", "€": "EUR", "£": "GBP", "$": None}
SCALE = {"lakh": 100000, "lac": 100000, "lpa": 100000, "crore": 10000000, "thousand": 1000, "k": 1000, "m": 1000000}
WORK_MODE = re.compile(r"\b(?:remote(?:ly)?|hybrid|on[- ]?site|in[- ]office|work from home|WFH)\b", re.I)
MODE_CONTEXT = re.compile(r"\b(?:work\w*|role|position|office|location|arrangement|schedule|days?|based)\b", re.I)
MODE_LABEL = re.compile(r"^\s*(?:work mode|work arrangement|workplace model)\s*[:–—]\s*(.+)", re.I)
BENEFITS = re.compile(
    r"\b(?:benefits|paid (?:time off|leave|holidays?)|annual leave|health(?:care)? (?:insurance|coverage|plan)|"
    r"medical (?:insurance|cover|coverage|benefits)|dental (?:insurance|cover|coverage)|"
    r"provident fund|retirement (?:plan|contributions?|benefits)|pension|stock options|equity grant|"
    r"meal (?:vouchers?|allowance)|travel allowance|housing allowance|transport allowance)\b", re.I,
)
BOND = re.compile(r"\b(?:(?:employment|service|training|retention)\s+bond|minimum service (?:period|commitment))\b", re.I)
NO_WORDS = re.compile(
    r"^(?:none|no|nil|(?:zero|0)(?:\s+(?:calendar |working |business )?(?:days?|weeks?|months?|years?))?"
    r"|not applicable|n/?a|waived|not required)\.?$", re.I,
)
EXPLICIT_NO = {
    "probation_period": re.compile(r"\b(?:no probation(?:ary period)?|probation(?:ary period)? (?:is )?(?:waived|does not apply|is not required))\b", re.I),
    "notice_period": re.compile(r"\b(?:no (?:written )?notice (?:period )?(?:is )?(?:required|applies)|notice period (?:is )?(?:waived|not required))\b", re.I),
    "employment_bond": re.compile(r"\b(?:no (?:employment |service |training |retention )?bond|(?:employment |service |training |retention )?bond (?:is )?(?:not required|waived|does not apply))\b", re.I),
    "benefits": re.compile(r"\b(?:no (?:employee |additional )?benefits (?:are )?(?:provided|offered|included)|(?:employee )?benefits (?:are )?not (?:provided|offered|included))\b", re.I),
    "variable_pay": re.compile(r"\b(?:no variable (?:pay|compensation|component)|variable (?:pay|compensation) (?:is )?not (?:offered|included|applicable))\b", re.I),
    "financial_obligations": re.compile(r"\bno financial obligations (?:are )?(?:required|apply|are imposed)\b", re.I),
}
EXTRA_LABELS = {
    "work_mode": MODE_LABEL,
    "employment_bond": re.compile(r"^\s*(?:employment bond|service bond|training bond|bond)\s*[:–—]\s*(.+)", re.I),
    "benefits": re.compile(r"^\s*(?:employee )?benefits\s*[:–—]\s*(.+)", re.I),
    "financial_obligations": re.compile(r"^\s*financial obligations\s*[:–—]\s*(.+)", re.I),
}
PRIMARY = ("company_name", "job_title", "duration", "work_location", "probation_period", "notice_period")


def comparison_passages(sentences: list[Passage]):
    for sentence in sentences:
        start = 0
        for end, offset in [(match.start(), match.end()) for match in SPLIT.finditer(sentence.text)] + [
            (len(sentence.text), len(sentence.text))
        ]:
            raw = sentence.text[start:end]
            value = raw.strip()
            if value:
                position = sentence.start + start + len(raw) - len(raw.lstrip())
                yield Passage(text=value, start=position, end=position + len(value))
            start = offset


def term(value: str, evidence: Passage, absence_allowed: bool = True) -> ComparisonTerm:
    cleaned = value.strip()
    # N/A is an explicit "not applicable" only for presence/absence fields.
    if absence_allowed and NO_WORDS.fullmatch(cleaned):
        return ComparisonTerm(value=cleaned, evidence=evidence, state="absent")
    if UNKNOWN.fullmatch(cleaned):
        return ComparisonTerm(value=cleaned, evidence=evidence, state="unknown")
    return ComparisonTerm(value=cleaned, evidence=evidence)


def pay_basis(text: str) -> tuple[str, ComparisonKey]:
    line = text.lower()
    qualifier = (
        "net" if re.search(r"\b(?:net|take[- ]home)\b", line) else
        "gross" if re.search(r"\bgross\b", line) else None
    )
    if re.search(r"\b(?:ctc|cost to company)\b", line):
        return "CTC", "compensation"
    if re.search(r"\b(?:variable|bonus|commission|incentive)\b", line):
        return "Variable pay", "variable_pay"
    if re.search(r"\b(?:guaranteed|fixed|base)\b", line):
        basis = "Fixed stipend" if "stipend" in line else "Base / fixed pay"
        return f"{basis} ({qualifier})" if qualifier else basis, "guaranteed_pay"
    if "stipend" in line:
        return f"{qualifier.title()} stipend" if qualifier else "Stipend", "compensation"
    if qualifier:
        return f"{qualifier.title()} salary", "compensation"
    return ("Salary" if "salary" in line or "wage" in line else "Stated pay"), "compensation"


def pay_metadata(text: str, basis: str) -> ComparisonPay:
    matches = [match for match in MONEY.finditer(text)
               if any(match[key] for key in ("prefix", "suffix", "scale"))]
    if len(matches) != 1:
        return ComparisonPay(basis=basis)
    match, = matches
    prefix = (match["prefix"] or "").upper().rstrip(".")
    suffix = (match["suffix"] or "").upper()
    currency = (CURRENCY.get(prefix, prefix) or None) if prefix else (suffix or None)
    if prefix and suffix and currency not in (None, suffix):
        currency = None
    elif prefix == "$" and suffix in ("USD", "CAD", "AUD", "SGD"):
        currency = suffix
    trailing = text[match.end():]
    period_match = PERIOD.match(trailing)
    prior = DECLARED_PERIOD.search(text[:match.start()])
    declared = PERIODS[prior[1].lower()] if prior else None
    explicit = PERIODS[(period_match["named"] or period_match["adverb"]).lower()] if period_match else None
    scale = (match["scale"] or "").lower().rstrip("s")
    if scale == "lpa":
        if explicit and explicit != "year":
            return ComparisonPay(basis=basis, currency=currency)
        explicit = "year"
    period = explicit or declared
    if explicit and declared and explicit != declared:
        period = None
    annual = None
    amount = match["amount"]
    valid_grouping = "," not in amount or bool(re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?", amount))
    if (currency and period in ("month", "year") and valid_grouping
            and basis != "Variable pay" and not PAY_CONDITION.search(text) and not MONEY_RANGE.match(trailing)):
        value = Decimal(amount.replace(",", "")) * SCALE.get(scale, 1)
        if value > 0:
            annual = format((value * (12 if period == "month" else 1)).normalize(), "f")
    return ComparisonPay(basis=basis, currency=currency, period=period, annual_equivalent=annual)


def pay_term(evidence: Passage) -> tuple[ComparisonKey, ComparisonTerm] | None:
    text = evidence.text
    heading, separator, value = text.partition(":")
    labelled = bool(separator and PAY_WORDS.search(heading))
    if not PAY_WORDS.search(text) or OBLIGATION_WORDS.search(heading if labelled else text):
        return None
    basis, field = pay_basis(heading if labelled else text)
    if not labelled:
        if EXPLICIT_NO["variable_pay"].search(text):
            return "variable_pay", ComparisonTerm(value=text, evidence=evidence, state="absent")
        if not (MONEY.search(text) or PAY_UNKNOWN.search(text) or PAY_ABSENT.search(text)
                or re.search(r"\bcommission[- ]only\b", text, re.I)):
            return None
        value = text
    result = term(value, evidence)
    if PAY_ABSENT.search(text) or re.fullmatch(r"unpaid\.?", value.strip(), re.I):
        result.state = "absent"
    elif PAY_UNKNOWN.search(text):
        result.state = "unknown"
    if result.state == "stated":
        result.pay = pay_metadata(text, basis)
    return field, result


def extract_comparison_terms(sentences: list[Passage], details: EmploymentDetails) -> dict[ComparisonKey, list[ComparisonTerm]]:
    result: dict[ComparisonKey, list[ComparisonTerm]] = {}

    def add(field: ComparisonKey, item: ComparisonTerm):
        items = result.setdefault(field, [])
        if all(item.evidence.start != existing.evidence.start for existing in items):
            items.append(item)

    for evidence in comparison_passages(sentences):
        text = evidence.text
        for field in PRIMARY:
            if found := LABEL_PATTERNS[field].match(text):
                if field == "work_location" and (MODE_LABEL.search(text) or WORK_MODE.fullmatch(found["value"].rstrip("."))):
                    continue
                add(field, term(found["value"], evidence, absence_allowed=field in {"notice_period", "probation_period"}))
            elif field in {"duration", "notice_period", "probation_period"}:
                for pattern in NARRATIVE_PATTERNS[field]:
                    if found := re.search(pattern, text, re.I):
                        add(field, term(text, evidence, absence_allowed=False))
                        break
        for field, expression in EXTRA_LABELS.items():
            if found := expression.match(text):
                add(field, term(found[1], evidence, absence_allowed=field != "work_mode"))
        for field, expression in EXPLICIT_NO.items():
            if expression.search(text):
                add(field, ComparisonTerm(value=text, evidence=evidence, state="absent"))
        if not MODE_LABEL.search(text) and WORK_MODE.search(text) and MODE_CONTEXT.search(text):
            add("work_mode", term(text, evidence, absence_allowed=False))
        if BENEFITS.search(text) and not OBLIGATION_WORDS.search(text):
            add("benefits", term(text, evidence))
        if BOND.search(text):
            add("employment_bond", term(text, evidence))
        if item := pay_term(evidence):
            add(*item)

    for field in (*PRIMARY, "compensation"):
        existing = getattr(details, field)
        if not existing or result.get(field):
            continue
        if field == "work_location" and (MODE_LABEL.search(existing.evidence.text) or WORK_MODE.fullmatch(existing.value.rstrip("."))):
            continue
        if field == "compensation":
            if result.get("guaranteed_pay") or result.get("variable_pay") or OBLIGATION_WORDS.search(existing.evidence.text):
                continue
            if not MONEY.search(existing.evidence.text) and not re.search(r"\bunpaid\b", existing.evidence.text, re.I):
                continue
        entry = term(existing.value, existing.evidence, absence_allowed=False)
        if field == "compensation" and existing.value.casefold() == "unpaid":
            entry.state = "absent"
        add(field, entry)
    return result
