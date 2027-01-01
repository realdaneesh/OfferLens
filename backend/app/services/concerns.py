"""Contextual concern detection over the original document text."""
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ..models.analysis import Concern, Passage
from .analysis import AMOUNT_PATTERN, CONTRAST, RULES, passages

TEMPLATES = {category: (explanation, question) for category, _, explanation, question in RULES}
TEMPLATES["Financial penalty"] = (
    "This wording may make you repay costs, accept a deduction or owe money in certain circumstances.",
    "Which events trigger repayment or deductions, how much could I owe, and are there exceptions?",
)
TEMPLATES["Conflicting employment terms"] = (
    "Two statements appear to give different values for the same employment term.",
    "Which value applies to my offer, and can you provide a corrected written version?",
)
TEMPLATES["Unclear compensation"] = (
    "The wording leaves part or all of your pay uncertain or dependent on a condition.",
    "What pay is guaranteed, which conditions affect payment, and when is it due?",
)


def pattern(expression: str) -> re.Pattern[str]:
    return re.compile(expression, re.I)


PAYMENT = pattern(
    r"\b(?:(?:registration|on[- ]?boarding|application|processing|training|placement|joining|administrative|"
    r"recruitment|interview|screening|verification|background[- ]check|visa|enrol(?:l)?ment|booking|starter kit)"
    r"(?:\s+\w+){0,2}\s+(?:fees?|charges?|levy|payments?)|(?:upfront|advance)\s+(?:fees?|payments?)|"
    r"(?:right|privilege) to (?:apply|interview|join))\b"
)
DEPOSIT = pattern(r"\b(?:(?:security|refundable|caution(?: money)?|equipment|cash)\s+deposits?|caution money)\b")
REQUEST = pattern(
    r"\b(?:pay|payment (?:is|must)|transfer|send|wire|deposit|remit|submit|collect(?:ed|s)?|"
    r"charg(?:e|ed|es)|requires?|required|payable|mandatory|necessary|due|owe|needs?|needed|lodge|"
    r"responsible for|must|shall|deduct(?:ed|ion)?|applies|incur(?:s|red)?|non[- ]refundable|"
    r"asks?|request(?:s|ed)?|purchase|buy|order|cover|contribute|bear)\b"
)
CANDIDATE_PAYS = pattern(
    r"\b(?:pay(?:ing)? for|purchase|buy|order|send money|transfer (?:the )?(?:funds|money)|"
    r"cover (?:the )?(?:costs?|charges?)|out of (?:your|their) (?:own )?pocket|at (?:your|their) (?:own )?expense|"
    r"(?:send|transfer|deposit) (?:the |any )?(?:funds|money|crypto\w*)|required payment|payment in (?:crypto\w*|gift cards?))\b"
)
GEAR_TRAINING = pattern(r"\b(?:equipment|computer|laptop|supplies|uniform|kit|training|certification|orientation|enrol(?:l)?ment)\b")
PREHIRE = pattern(
    r"\b(?:before\b.{0,65}\b(?:join(?:ing)?|start(?:ing)?|begin(?:ning)?|interview|job|offer|day one|first day)|"
    r"to (?:qualify|secure|reserve|activate|unlock|confirm|obtain|land)\b.{0,60}\b(?:role|position|job|offer|interview|place|spot)|"
    r"(?:condition|prerequisite) (?:of|for) (?:hiring|employment|joining)|before\b.{0,68}\b(?:take up|take on)\b.{0,32}\b(?:vacancy|role|job|position)|"
    r"to (?:advance|progress|proceed)\b.{0,55}\b(?:recruitment|application|selection|hiring))\b"
)
RECRUITMENT = pattern(r"\b(?:application|apprenticeship form|recruit\w*|pre[- ]employment|interview|onboard\w*|vacancy|advertised job)\b")
REIMBURSE_LATER = pattern(
    r"\b(?:reimburs(?:e|ed|ement)|recover the (?:cost|expense))\b.{0,55}\b(?:later|pay(?:check|roll)|salary|after|once)\b"
    r"|\b(?:expect|says|promises?)\b.{0,35}\b(?:reimburs\w*|recover the expense)\b"
)
PAYER_EMPLOYER = pattern(
    r"\b(?:employer|company|organisation|organization|firm|agency|we)\s+(?:(?:will|must|shall|may)\s+)?"
    r"(?:pay(?:s)? for|cover(?:s)?|bear(?:s)?|refund(?:s)?|provide(?:s)?|reimburse(?:s)?)\b"
)
NO_CANDIDATE_COST = pattern(r"\b(?:at no cost to (?:you|employees?|candidates?|applicants?)|free of charge|without charge|no (?:out[- ]of[- ]pocket )?cost to (?:you|employees?|candidates?|applicants?))\b")
FINANCIAL = pattern(
    r"\b(?:repay(?:s|ing|ment)?|reimburse(?:s|ment)?|refund(?:ed|ing)?|recovery|recover(?:ed|able)?|"
    r"deduct(?:s|ed|ion|ions)?|withheld|withhold(?:ing)?|liable|liability|indemnif(?:y|ies|ication)|"
    r"forfeit(?:ure)?|liquidated damages|penalt(?:y|ies)|fine|debt|clawback|"
    r"(?:taken|removed) (?:out of|from)|return (?:the |all )?(?:amounts?|sums?|costs?)|"
    r"(?:retain|retain the)\b.{0,36}\b(?:training|repayment|wages)|charge(?:d)?|pay back)\b"
)
EXIT = pattern(
    r"\b(?:leav(?:e|es|ing)|quit(?:s|ting)?|resign\w*|terminat\w*|separat\w*|dismiss\w*|default|"
    r"withdraw\w*|early exit|end(?:s|ing)? (?:of )?(?:your |the )?(?:employment|training|contract)|"
    r"last (?:working )?day|(?:last|final) (?:pay\s*(?:check|cheque)?|wages|salary)|"
    r"resignation notice|(?:your|the) (?:full )?notice(?: period)?|employment ends?|"
    r"depart(?:s|ed|ing|ure)?|never take up the appointment|fail(?:s|ed)? to (?:start|join|take up))\b"
)
TRAINING_COST = pattern(r"\b(?:training|tuition|course|certification|instruction|education)\b.{0,28}\b(?:charges?|costs?|expenses?|funding|fees?)\b|\b(?:costs?|charges?|expenses?) of (?:the )?(?:course|training)\b")
BOND = pattern(r"\b(?:(?:employment|service|training|retention)\s+bonds?|bond\s+(?:period|agreement)|(?:sign|execute)\s+(?:an?\s+)?bond)\b")
SERVICE = pattern(
    r"\b(?:minimum (?:service|period)|(?:service|retention) (?:agreement|commitment|obligation)|"
    r"required service|(?:remain|stay|continue|serve)\s+(?:actively\s+)?(?:employed|in (?:service|the role)|with us|on\b.{0,40}\bstaff))\b"
)
SERVICE_TERM = pattern(r"\b(?:minimum|at least|obligat\w*|must|shall|required|binding|agrees? to|commits?|commitment|undertakes?|condition|repay\w*|return|in return|in exchange|consequence)\b")
CREDENTIAL = pattern(r"\b(?:passwords?|OTPs?|UPI PINs?|bank(?:ing)? PINs?|card PINs?|one[- ]time (?:passcodes?|passwords?|codes?)|(?:verification|authentication|recovery|login|security) codes?)\b")
GIVE = pattern(r"\b(?:send|share|provide|submit|give|hand over|ask(?:s)? for|reply with|tell us|read (?:it|the code) (?:back|aloud)|disclose|forward|requires?)\b")
ENTER_CREDENTIAL = pattern(r"\b(?:enter|type|paste)\b")
PORTAL = pattern(r"\b(?:official|verified|secure|company|employee|self[- ]service)\s+(?:\w+\s+){0,2}(?:portal|website|site|app|login page)\b")
CHANNEL = pattern(r"\b(?:recruiter|hiring agent|to us|to me|to (?:our|the) (?:team|agent)|chat|WhatsApp|text (?:us|me)|email (?:us|me)|via SMS)\b")
COMPENSATION = pattern(r"\b(?:base (?:salary|pay)|basic (?:pay|salary)|guaranteed pay|salary|stipend|honorarium|compensation|remuneration|wages?|CTC|fixed pay|payroll|pay)\b")
VARIABLE = pattern(r"\b(?:bonus|incentive|commission|variable (?:pay|component)|equity|overtime pay)\b")
FIXED = pattern(r"\b(?:fixed|guaranteed|base|basic)\s+(?:salary|pay|stipend|compensation|amount)\b")
CONDITIONAL_PAY = pattern(
    r"\b(?:payable only|only (?:paid|payable|if|once|upon|after)|(?:paid|released)\s+only|contingent (?:on|upon)|"
    r"subject to|conditional (?:on|upon)|depends? (?:on|upon)|at (?:our|the company['’]s|management['’]s|the employer['’]s) "
    r"(?:sole )?discretion|only when|at (?:the )?discretion|can be withheld|may be withheld|"
    r"without guaranteed (?:pay|salary)|no (?:guaranteed|base|fixed) (?:pay|salary|stipend)|zero base|"
    r"(?:after|upon) (?:successful completion|satisfactory completion|approval by|meeting (?:the )?targets?)|"
    r"linked to (?:a )?(?:satisfactory|successful)|only\b.{0,48}\b(?:qualify|eligible)\s+for)\b"
)
ORDINARY_PAY = pattern(r"\b(?:hours (?:worked|recorded)|approved timesheets?|hours? (?:submitted|logged)|statutory|standard (?:tax|deductions)|paid in arrears|completed pay period|actual days worked)\b")
VAGUE_PAY = pattern(
    r"\b(?:rate|amount|figure|pay|stipend|salary|compensation|remuneration)\b.{0,72}\b(?:not (?:yet )?(?:settled|specified|disclosed|stated|guaranteed|fixed)|"
    r"undisclosed|left open|subject to agreement|worked out later|agreed (?:later|after|once)|decided (?:later|after|once)|"
    r"disclosed (?:only )?after|will follow after|no minimum|varies at our discretion|as per norms)\b"
)
ACCEPT = pattern(r"\b(?:accept(?:ance)?|respond|reply|confirm(?:ation)?|sign|decide|(?:make|need)\b.{0,24}\bdecision|agree to (?:it|the offer)|offer (?:expires?|lapses?|will (?:expire|lapse)))\b")
IMMEDIATE = pattern(r"\b(?:immediately|urgently|right now|on the spot|today|tonight|within (?:\d{1,3}|one|two|three|four|five|ten|fifteen|thirty|sixty)\s*(?:minutes?|mins?)|within (?:one|1) (?:day|business day)|by (?:end of (?:the )?day|midnight|(?:close|end) of business today))\b")
HOURS = pattern(r"\bwithin\s+(\d{1,2})\s*(?:hours?|hrs?)\b")
PRESSURE = pattern(r"\b(?:no extensions?|cannot extend|no time to review|without (?:review|reading)|withdraw\w*|rescind\w*|lose (?:the |your )?(?:role|offer|place)|decision (?:now|immediately)|first come)\b")
DENIAL = pattern(
    r"\b(?:waiv(?:e|ed)|optional|voluntary|for reference only|does not apply|do not apply|not a condition|"
    r"(?:is|are|was|be|remain)\s+not\s+(?:needed|required|mandatory|due|collected|payable|charged|owed|deducted|permitted|requested)|"
    r"(?:never|do not|does not|will not|shall not|won['’]t|don['’]t)\s+(?:\w+\s+){0,2}"
    r"(?:pay|owe|repay|request|require|share|send|ask|collect(?:ed)?|charg(?:e|ed)|deduct(?:ed)?|withhold|disclose|apply)\b|"
    r"(?:fee|deposit|charges?|penalt(?:y|ies)|repayment)\s*:\s*(?:none|n/?a|nil|zero|0)\b)"
)
LOCAL_DENIAL = pattern(r"\b(?:no(?!\s+later)|never|without|not)\s+(?:[\w-]+\s+){0,3}$")
ORDINARY_DEDUCTION = pattern(r"\b(?:tax(?:es)?|social security|pension|retirement contribution|insurance premiums?|statutory deductions?|court order|lawful deductions?)\b")
FINANCIAL_ANCHOR = pattern(r"\b(?:your|employee|intern|apprentice|worker|candidate|wages|salary|pay\s*(?:check|cheque)|training|incentive|I agree|owed to me)\b")
FINANCIAL_COST = pattern(r"\b(?:costs?|charges?|fees?|money|amounts?|expenses?|losses|damages?|bonuses?|incentives?|wages|salary|pay\s*(?:check|cheque)|payments?|allowances?|balances?|debts?|bills?|sums?)\b")
FINANCIAL_ACTION = pattern(r"\b(?:repay\w*|deduct\w*|withh(?:eld|old\w*)|indemnif\w*|forfeit\w*|penalt(?:y|ies)|liquidated damages|debt collection|clawback|recover\w*)\b")
ORDINARY_RECOVERY = pattern(r"\b(?:overpaid|overpayment|duplicate payment|payroll (?:error|correction))\b")
EXPENSE_CLAIM = pattern(r"\b(?:recover|claim|reclaim)\b.{0,50}\b(?:from (?:the )?(?:employer|company|finance)|through (?:the )?(?:finance|expenses?|reimbursement)|on submission of receipts)\b")
ZERO_BALANCE = pattern(r"\b(?:falls? to zero|no balance (?:is )?(?:due|outstanding)|nothing (?:is )?(?:owed|due|to repay))\b")
POSITIVE_PLACEMENT = pattern(r"\b(?:promise|assure|guarantee)\w*\b.{0,35}\b(?:you (?:will|'ll) (?:get|receive|land) (?:a|the) job)\b")
TERM_LENGTH = pattern(r"\b(?:months?|years?)\b")
EXPLICIT_PENALTY = pattern(r"\b(?:financial penalty|liquidated damages|indemnif\w*|fine\s+(?:of|for)|legal collection costs)\b")
SCHEDULED_REVIEW = pattern(r"\b(?:existing|current|unchanged|same)\b.{0,24}\b(?:rate|level)\b.{0,36}\b(?:review|reassess\w*)\b")
INDEPENDENT_COORDINATION = pattern(r"\s*,?\s+and\s+(?=(?:you must|(?:we|you) (?:will|shall)|(?:an?|the) (?:separate|different|additional))\b)")


@dataclass(frozen=True)
class Candidate:
    category: str
    ambiguous: bool = False


def affirmative(expression: re.Pattern[str], text: str) -> bool:
    return any(not LOCAL_DENIAL.search(text[max(0, match.start() - 100):match.start()]) for match in expression.finditer(text))


def assess(text: str) -> set[Candidate]:
    """Identify explicit concerns and bounded candidates for semantic review."""
    found: set[Candidate] = set()
    segments = (part for clause in CONTRAST.split(" ".join(text.split())) for part in INDEPENDENT_COORDINATION.split(clause))
    for segment in segments:
        if DENIAL.search(segment):
            continue
        request = REQUEST.search(segment)
        payment_action = CANDIDATE_PAYS.search(segment)
        candidate_cost = payment_action and not LOCAL_DENIAL.search(segment[:payment_action.start()])
        employer_pays = PAYER_EMPLOYER.search(segment)
        no_cost = NO_CANDIDATE_COST.search(segment)
        if affirmative(PAYMENT, segment) and not employer_pays and not no_cost and (request or AMOUNT_PATTERN.search(segment)):
            found.add(Candidate("Upfront fee"))
        elif candidate_cost and not no_cost and (GEAR_TRAINING.search(segment) or RECRUITMENT.search(segment)) and (
            not employer_pays or (payment_action.start() < employer_pays.start() and REIMBURSE_LATER.search(segment))
        ):
            if PREHIRE.search(segment) or REIMBURSE_LATER.search(segment) or (
                RECRUITMENT.search(segment) and request and not GEAR_TRAINING.search(segment)
            ):
                found.add(Candidate("Upfront fee"))
            elif CHANNEL.search(segment) or re.search(r"\b(?:candidate|applicant|new starter|onboard\w*|recruit\w*)\b", segment, re.I):
                found.add(Candidate("Upfront fee", ambiguous=True))
        if affirmative(DEPOSIT, segment) and request and not employer_pays and not no_cost:
            found.add(Candidate("Security deposit"))
        external_channel = CHANNEL.search(segment)
        if affirmative(CREDENTIAL, segment) and (
            affirmative(GIVE, segment) or (external_channel and affirmative(ENTER_CREDENTIAL, segment))
            or re.search(r"\bread\b.{0,55}\baloud\b", segment, re.I)
        ) and (not PORTAL.search(segment) or external_channel):
            found.add(Candidate("Password or OTP request"))
        if affirmative(ACCEPT, segment):
            hours = HOURS.search(segment)
            if IMMEDIATE.search(segment) or (hours and int(hours[1]) <= (48 if PRESSURE.search(segment) else 24)):
                found.add(Candidate("Urgent acceptance deadline"))
        if affirmative(BOND, segment) and (
            SERVICE_TERM.search(segment) or request or AMOUNT_PATTERN.search(segment) or TERM_LENGTH.search(segment)
            or EXIT.search(segment)
        ):
            found.add(Candidate("Employment bond"))
        elif affirmative(SERVICE, segment) and SERVICE_TERM.search(segment):
            if EXIT.search(segment) and FINANCIAL.search(segment) or re.search(
                r"\b(?:minimum|must|shall|required|agrees? to|commits? to|undertakes? to)\b.{0,72}\b(?:remain|stay|serve|service|employed)\b",
                segment, re.I,
            ):
                found.add(Candidate("Employment bond"))
            elif FINANCIAL.search(segment) or EXIT.search(segment):
                found.add(Candidate("Employment bond", ambiguous=True))
        financial = (
            affirmative(FINANCIAL, segment) and not ORDINARY_DEDUCTION.search(segment)
            and not ORDINARY_RECOVERY.search(segment) and not EXPENSE_CLAIM.search(segment) and not ZERO_BALANCE.search(segment)
        )
        reimbursement_to_worker = bool(employer_pays and not FINANCIAL_ACTION.search(segment))
        if financial and not reimbursement_to_worker:
            if affirmative(EXPLICIT_PENALTY, segment) or (
                FINANCIAL_ANCHOR.search(segment) and FINANCIAL_COST.search(segment)
                and (EXIT.search(segment) or (TRAINING_COST.search(segment) and FINANCIAL_ACTION.search(segment))
                     or re.search(r"\b(?:damage|losses)\b", segment, re.I))
            ):
                found.add(Candidate("Financial penalty"))
            elif FINANCIAL_COST.search(segment) and FINANCIAL_ACTION.search(segment) and FINANCIAL_ANCHOR.search(segment):
                found.add(Candidate("Financial penalty", ambiguous=True))
        for category, expression, _, _ in RULES:
            if category in {"Guaranteed placement", "Unclear compensation"} and affirmative(expression, segment):
                if category != "Unclear compensation" or not (VARIABLE.search(segment) and FIXED.search(segment)):
                    found.add(Candidate(category))
        if affirmative(POSITIVE_PLACEMENT, segment):
            found.add(Candidate("Guaranteed placement"))
        if (COMPENSATION.search(segment) and not ORDINARY_PAY.search(segment)
                and not financial and not SCHEDULED_REVIEW.search(segment)):
            if VAGUE_PAY.search(segment) or (
                CONDITIONAL_PAY.search(segment)
                and not re.search(r"\b(?:offer|employment|appointment) (?:is )?(?:conditional|subject|contingent)\b", segment, re.I)
                and not (VARIABLE.search(segment) and not FIXED.search(segment) and AMOUNT_PATTERN.search(segment))
                and not (VARIABLE.search(segment) and FIXED.search(segment))
                and not (VARIABLE.search(segment) and not re.search(r"\b(?:salary|stipend|base|guarantee|compensation|wages)\b", segment, re.I))
            ):
                found.add(Candidate("Unclear compensation"))
    strong = {item.category for item in found if not item.ambiguous}
    return {item for item in found if not item.ambiguous or item.category not in strong}


PAY_DECLARATION = pattern(
    r"^(?:[-•]\s*)?(?:(?:fixed|base|monthly|annual|gross)\s+)?"
    r"(?P<kind>salary|stipend|base pay|fixed pay|compensation|ctc)\s*(?:[:–—]|is\b)\s*"
)
CURRENCY = {"₹": "INR", "RS": "INR", "$": "$", "£": "GBP", "€": "EUR"}
MONEY = pattern(
    r"(?:(?P<currency>₹|\$|£|€|INR\b|USD\b|GBP\b|EUR\b|Rs\.?)\s*)?"
    r"(?P<amount>\d[\d,]{0,19}(?:\.\d{1,4})?)\s*(?P<unit>LPA|lakh(?:s)?|lac(?:s)?|crore(?:s)?|k\b|m\b)?"
    r"(?:\s*(?:per\s+|/\s*)?(?P<period>annum|year(?:ly)?|annual(?:ly)?|month(?:ly)?|week(?:ly)?|hour(?:ly)?|day|daily))?"
)
NOTICE_DECLARATION = pattern(r"^(?:[-•]\s*)?notice period\s*[:–—]\s*(\d{1,4})\s*(calendar |working |business )?(days?|weeks?|months?)\.?$")
START_DECLARATION = pattern(r"^(?:[-•]\s*)?(?:start date|joining date|commencement date)\s*[:–—]\s*(\d{4}-\d{2}-\d{2})\.?$")
TYPE_DECLARATION = pattern(r"^(?:[-•]\s*)?(?:employment type|work schedule)\s*[:–—]\s*(full[- ]time|part[- ]time)\.?$")
SCOPE = pattern(
    r"\b(?:probation|during|after|before|until|effective|from|except|contractor|employee['’]s|"
    r"employer['’]s|[Bb]onus|variable|net|take[- ]home|subject to|up to|revis(?:ion|ed)|"
    r"supersed\w*|replaces?|previous|(?:to|or)\s+(?:[₹$£€]|INR|USD|\d))\b"
)


def declaration(text: str):
    line = " ".join(text.split())
    if SCOPE.search(line):
        return None
    joining = START_DECLARATION.fullmatch(line)
    if joining:
        try:
            return ("start date",), date.fromisoformat(joining[1])
        except ValueError:
            return None
    employment_type = TYPE_DECLARATION.fullmatch(line)
    if employment_type:
        return ("work schedule",), employment_type[1].lower().replace("-", " ")
    notice = NOTICE_DECLARATION.fullmatch(line)
    if notice:
        return ("notice", (notice[2] or "").strip().lower(), notice[3].lower().rstrip("s")), int(notice[1])
    heading = PAY_DECLARATION.match(line)
    if not heading or not (money := MONEY.match(line[heading.end():])):
        return None
    if line[heading.end() + money.end():].strip(" ."):
        return None
    currency = (money["currency"] or "").upper().rstrip(".")
    unit = (money["unit"] or "").lower()
    period = (money["period"] or "").lower()
    if unit == "lpa":
        currency, period = currency or "INR", period or "year"
    if not period:
        period = "month" if "monthly" in line[:heading.end()].lower() else (
            "year" if "annual" in line[:heading.end()].lower() else ""
        )
    period = {"annum": "year", "annual": "year", "annually": "year", "yearly": "year",
              "monthly": "month", "weekly": "week", "daily": "day", "hourly": "hour"}.get(period, period)
    kind = {"fixed pay": "base pay"}.get(heading["kind"].lower(), heading["kind"].lower())
    multiplier = {"k": 1000, "m": 1000000, "lpa": 100000, "lakh": 100000, "lakhs": 100000,
                  "lac": 100000, "lacs": 100000, "crore": 10000000, "crores": 10000000}
    value = Decimal(money["amount"].replace(",", "")) * multiplier.get(unit, 1)
    modifier = pattern(r"\b(?:base|fixed|gross)\b").search(line[:heading.end()])
    basis = modifier[0].lower() if modifier else ""
    basis = "base" if basis == "fixed" else basis
    return (kind, basis, CURRENCY.get(currency, currency), period), value


def make_concern(category: str, passage: Passage, related: Passage | None = None, *, review: bool = False) -> Concern:
    explanation, question = TEMPLATES[category]
    return Concern(
        category=category, evidence=passage, explanation=explanation, question=question,
        requires_review=review or related is not None, related_evidence=related,
    )


WRAPPED_START = pattern(r"\b(?:pay|remit|send|transfer|reimburse|repay|deduct|provide|share|accept)\s*$")
WRAPPED_VALUE = pattern(r"^(?:[₹$£€\d]|INR\b|USD\b|GBP\b|OTP\b|UPI\b|PIN\b)")


def concern_passages(text: str) -> Iterable[Passage]:
    pending = None
    for current in passages(text):
        if pending is not None:
            gap = text[pending.end:current.start].replace("\r\n", "\n")
            if gap.count("\n") == 1 and WRAPPED_START.search(pending.text) and WRAPPED_VALUE.match(current.text):
                yield Passage(text=text[pending.start:current.end], start=pending.start, end=current.end)
                pending = None
                continue
            yield pending
        pending = current
    if pending is not None:
        yield pending


def scan_concerns(
    text: str, *, source: Iterable[Passage] | None = None,
) -> tuple[list[Concern], list[tuple[Passage, str]]]:
    findings = []
    ambiguous = []
    seen_terms = {}
    paired = set()
    for passage in source if source is not None else concern_passages(text):
        for candidate in sorted(assess(passage.text), key=lambda item: item.category):
            if candidate.ambiguous:
                ambiguous.append((passage, candidate.category))
            else:
                findings.append(make_concern(candidate.category, passage))
        if term := declaration(passage.text):
            key, value = term
            if key in seen_terms and key not in paired:
                previous_value, previous = seen_terms[key]
                if previous_value != value:
                    findings.append(make_concern("Conflicting employment terms", previous, passage))
                    paired.add(key)
            else:
                seen_terms.setdefault(key, (value, passage))
    return findings, ambiguous
