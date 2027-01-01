"""Detect employee liabilities and quote explicitly stated financial terms."""
import re
from collections.abc import Iterable

from ..models.analysis import FinancialObligation, Passage
from .analysis import AMOUNT_PATTERN
from .concerns import concern_passages, make_concern, pattern, scan_concerns

FINANCIAL_CATEGORIES = {"Financial penalty", "Employment bond"}
SEPARATORS = pattern(
    r";|\b(?:but|however|whereas)\b|,?\s+and\s+(?=(?:(?:we|you|the worker|the employee|the company)\s+"
    r"(?:must|will|shall|need|may|agree|do not)|(?:the|a|an)\s+(?:separate|additional|different))\b)"
)
SUBJECT = r"(?:employees?|interns?|apprentices?|workers?|trainees?|participants?|recruits?|recipients?|officers?|appointees?|staff members?|candidate|you|I|me)"
PARTY = pattern(rf"\b(?:(?:the|each|any|an?)\s+)?{SUBJECT}\b")
JOINT_PARTY = pattern(rf"\b(?:(?:the|each|any|an?)\s+)?{SUBJECT}\s+(?:and|or)\s+(?:the\s+)?(?:surety|guarantor)\b")
POSSESSOR = pattern(rf"\b(?:(?:the\s+)?{SUBJECT}['’]s|your|my)\b")
EMPLOYER = r"(?:company|employer|organisation|organization|business|firm|city|municipality|agency|we)"
PAYER = pattern(
    rf"\b(?P<party>(?:(?:the|each|any|an?)\s+)?{SUBJECT}"
    r"(?:\s+of\s+(?:the\s+)?(?:tuition|training|reimbursement|funding|education(?:al)? assistance)(?:\s+reimbursement)?)?)\s+"
    r"(?:(?:must|shall|will|would|may|agrees? to|undertakes? to|is required to|are required to|"
    r"am required to|am obliged to|is obliged to|agreed to|is liable to|is liable for|"
    r"is responsible for|am responsible for|are responsible for|can be required to)\s+)?"
    r"(?:repay\w*|reimburs\w*|refund\w*|return\b|pay\b|owe\b|remain\b|serve\b|stay\b|"
    r"continue\b|complete\b|authori[sz]e\b|consent\b)"
)
LIABLE_PARTY = pattern(
    rf"\b(?P<party>(?:(?:the|each|any|an?)\s+)?{SUBJECT})\s+(?:(?:is|are|am|remain\w*|will be|may be)\s+)"
    r"(?:liable|responsible)\s+for\b"
)
DEBTOR = pattern(
    rf"\b(?:recoverable|recovered|collectable|collected|due)\s+from\s+"
    rf"(?P<party>(?:(?:the|each|any|an?)\s+)?{SUBJECT})\b"
)
OBLIGATION = pattern(
    r"\b(?:must|shall|will|may|can|cannot|required|require\w*|oblig\w*|mandatory|undertak\w*|"
    r"agree\w*|commit\w*|bind\w*|authori[sz]\w*|consent\w*|liable|liability|responsib\w*|"
    r"owed|owes?|due|payable|applie[sd]|incur\w*|result\w*|reserves? the right)\b"
)
EMPLOYER_PAYS = pattern(
    rf"\b{EMPLOYER}\s+(?:(?:will|shall|may|must|agrees? to|is required to|is obliged to)\s+)?"
    r"(?:pay(?:s)?|reimburse(?:s)?|cover(?:s)?|compensate(?:s)?|refund(?:s)?|repay(?:s)?|"
    r"is responsible for (?:repayment|reimbursement|payment))\b"
    rf"|\b(?:is|are|will be)\s+(?:paid|reimbursed|covered|refunded)\s+(?:in full\s+)?by\s+(?:the\s+)?{EMPLOYER}\b"
)
WORKER_REPAYS_EMPLOYER = pattern(
    rf"\b(?:repay\w*|reimburs\w*|refund\w*|pay(?:s)? back)\s+(?:the\s+)?{EMPLOYER}\b"
    rf"|\b(?:repaid|refunded|returned|reimbursed)\s+to\s+(?:the\s+)?{EMPLOYER}\b"
)
COMPANY_RECEIVES = pattern(
    rf"\b(?:pay(?:s)?|paid|return\w*|transferred)\b[^,.;\n]{{0,64}}\bto (?:the\s+)?{EMPLOYER}\b"
)
EXPENSE_CLAIM = pattern(
    r"\b(?:claim\w*|recover\w*|reimburs\w*)\b[^,.;\n]{0,65}\b(?:through (?:the )?(?:"
    r"expenses?|finance|payroll|staff travel)|on (?:submission|production) of receipts|"
    r"from (?:the )?(?:employer|company|finance)|to (?:the )?(?:employee|intern|worker|trainee)|eligible expenses)\b"
    r"|\b(?:refunds?|reimbursements?)\b[^,.;\n]{0,48}\b(?:included|credited|added|paid)\b"
)
EXEMPT = pattern(
    r"\b(?:waiv(?:ed|er)\b|falls? to zero|repayment (?:is )?excused|no balance (?:is )?(?:due|owed)|"
    r"nothing (?:is )?(?:owed|due|to repay)|no (?:sum|amount) is (?:due|payable)|"
    r"(?:(?:do(?:es)?|will|shall|must|may|can|would|need)\s+not|cannot|can['’]t)\s+(?:(?:be|required to|have to)\s+){0,2}"
    r"(?:repay\w*|reimburse\w*|refund\w*|deduct\w*|withhold\w*|retain\w*|offset\w*|owe\w*|collect\w*|charge\w*|pay\b|"
    r"appl(?:y|ies)|require\w*|recov\w*|stay\b|remain\b|complete\b|serve\b)|"
    r"(?:is|are)\s+not\s+(?:required|liable|due|owed|payable|recoverable|deductible|applicable|mandatory)\b|"
    r"(?:is|are|be)\s+(?:expressly\s+)?excluded from\s+(?:any\s+|the\s+|permitted\s+){0,2}(?:permitted\s+)?(?:payroll\s+)?deductions?\b|"
    r"for reference only|no further (?:service|repayment) is required)\b"
)
LOCAL_NO = pattern(r"\b(?:no|no further|no additional|never|no longer|without)\s+(?:[\w-]+\s+){0,3}$")
STANDARD_DEDUCTION = pattern(
    r"\b(?:statutory (?:withholding|deductions?|contributions?)|income tax|tax(?:es)?|"
    r"social (?:security|insurance)|pension|retirement contributions?|insurance premiums?|"
    r"court order|duplicate pay(?:ment)?|overpayments?|overpaid|payroll (?:error|correction)|TDS|"
    r"provident fund|national insurance|union dues)\b"
)
DEDUCTION_LIMIT = pattern(
    r"\b(?:authori[sz]ed|permitted|allowable|total)\s+(?:payroll\s+)?deductions?\b[^,.;\n]{0,80}"
    r"\b(?:capped|limited|shall not exceed|may not exceed|cannot exceed)\b"
)
REIMBURSEMENT_APPROVAL = pattern(
    r"\b(?:approval|preapproval|prior approval)\s+(?:for|of)\s+(?:education(?:al)?|tuition|training|course)\s+reimburs\w*\b"
)
COST = pattern(
    r"\b(?:costs?|charges?|fees?|amounts?|sums?|balances?|bills?|expense(?:s)?|debts?|tuition|"
    r"reimbursement|assistance|grants?|incentives?|bonuses?|funds|allowances?|"
    r"loss(?:es)?|damages?|payments?|compensation|pay|salary|wages|pay\s*(?:check|cheque))\b"
)
TRAINING = pattern(
    r"\b(?:tuition|training|apprenticeship|apprentice(?:s)?|course(?:work)?|education(?:al)?|"
    r"instruction|certification|books and tuition|cost of qualification)\b"
)
RECOVERY = pattern(
    r"\b(?:repay\w*|reimburs\w*|refund\w*|pay\s+back|claw(?:ed)?\s*back|recover\w*|"
    r"return\s+(?:(?:the|all|any|those)\s+)*(?:amounts?|sums?|funds|payments?|costs?)|"
    r"(?:responsible|liable) for\s+(?:(?:the|all|any|outstanding|unrecovered|remaining)\s+)*(?:"
    r"tuition|training|costs?|legal collection costs?|reimburse\w*|repay\w*|(?:remaining\s+)?balance)|"
    r"(?:settle|spread|discharge)\b[^,.;\n]{0,44}\b(?:the\s+)?(?:debt|remaining balance)|"
    r"recovery of\s+(?:course|tuition|training)|(?:repayment|payback) agreement)\b"
)
DEBIT = pattern(
    r"\b(?:deduct\w*|withh(?:old\w*|eld)|offset\w*|set[- ]off|retain\w*|"
    r"(?:tak(?:e|en)|tak(?:e|en) out|recover\w*|collect\w*|subtract\w*|netted)\s+"
    r"(?:out\s+)?(?:of|from)|take\b[^,.;\n]{0,60}\b(?:out of|from)|"
    r"reduc\w*|forfeit\w*|charge\w*\s+against|taken\s+out\s+of|hold(?:s|ing)?\s+back|subtract\w*)\b"
)
WAGES = pattern(
    r"\b(?:salary|wages?|payroll|pay\s*(?:check|cheque)|"
    rf"(?:net|gross|monthly|regular|earned|your|their|his|her|my|{SUBJECT}['’]s)\s+pay)\b"
)
SETTLEMENT = pattern(
    r"\b(?:final\s+(?:pay(?:\s*(?:check|cheque|ment))?|cheque|check|salary|wages?|settlement|dues|"
    r"compensation|emoluments)|(?:full\s+and\s+final|F\s*(?:&|and)\s*F)\s*(?:settlement)?|"
    r"leave\s+(?:encashment|cash[- ]out)|payment for unused leave|"
    r"any\s+sums\s+still\s+owed|(?:money|sums|compensation)\s+(?:due|payable)\b[^;,\n]{0,36}"
    r"\b(?:after|on|at)\s+(?:termination|departure|separation|(?:I|you|they)\s+give(?:s)?\s+notice))\b"
)
EXIT = pattern(
    r"\b(?:resign\w*|quit(?:s|ting)?|leav(?:e|es|ing)|depart(?:s|ed|ing|ures?)?|terminat\w*|"
    r"separat(?:ion|ing|ed|es)|separate from (?:employment|service)|dismiss\w*|"
    r"employment (?:ends?|ceases?)|end(?:s|ing)? of (?:the |your )?(?:employment|contract|engagement)|"
    r"early exit|notice (?:period|requirements?)|(?:full|your|the) notice|"
    r"last (?:working )?day|(?:fail\w*|failure) to (?:start|join|complete)|"
    r"break\w* (?:the |your )?(?:bond|commitment)|breach\w*)\b"
)
DAMAGES = pattern(r"\bliquidated damages\b")
PENALTY = pattern(
    r"\b(?:financial penalt(?:y|ies)|early[- ](?:exit|resignation|termination|departure)\s+(?:fees?|charges?|penalt\w*)|"
    r"(?:fines?|penalt(?:y|ies))\s+(?:of|for|appl\w*|will)|"
    r"indemnif\w*|(?:legal\s+)?collection\s+(?:costs?|expenses?|fees?)|exit\s+(?:levy|fees?|charges?)|"
    r"(?:attracts?|incurs?|results? in)\s+(?:a\s+)?(?:charge|levy|fine|penalty))\b"
)
BOND = pattern(
    r"\b(?:(?:employment|service|training|retention|surety)\s+bond(?:s)?|bond\s+(?:agreement|period)|"
    r"bond\s+of\s+service|(?:execute|sign|give|furnish|provide)\s+(?:a|the)\s+(?:repayment\s+)?bond|service bond)\b"
)
PAY_IN_LIEU = pattern(
    r"\b(?:is to pay|has to pay|must pay|shall pay|agrees? to pay|pays?)\b[^.;\n]{0,85}"
    r"\b(?:salary in lieu|unserved notice|remaining notice|"
    r"(?:would have|would otherwise have) (?:earned|been (?:earned|payable)))\b"
)
SERVICE = pattern(
    r"\b(?:minimum\s+(?:period\s+of\s+)?(?:(?:continuous|qualifying)\s+)?(?:service|employment|tenure)|"
    r"service\s+(?:commitment|obligation|period|agreement)|retention\s+(?:period|agreement|commitment)|"
    r"(?:remain|stay|continue|retain)\s+(?:(?:actively|continuously)\s+)?"
    r"(?:employed|in\s+(?:employment|service|full[- ]time\s+(?:employment|service)|the role)|"
    r"(?:on\s+(?:the|our)\s+(?:staff|payroll))|(?:working|with)\b)|"
    r"(?:serve|continue working)\b.{0,48}\b(?:for|at least)\b|"
    r"(?:complete|fulfil|fulfill|give)\b.{0,64}\b(?:years?|months?|period|term)\s+of\s+(?:continuous\s+)?"
    r"(?:service|employment)|(?:continued|continuous)\s+(?:employment|service))\b"
)
SERVICE_VOLUNTARY = pattern(
    r"\b(?:no obligation to stay|may leave|free to leave|may (?:resign|terminate) (?:at any time|on notice)|"
    r"optional|for reference|service agreement (?:records|describes)|eligible (?:after|once)|"
    r"before (?:becoming|being) eligible|for eligibility|qualify for (?:the |a )?benefit|"
    r"(?:may|can) elect to remain)\b"
)
SERVICE_REQUIRES = pattern(
    r"\b(?:must|shall|required|requires?|oblig\w*|agrees? to|agree to|undertak\w*|commit\w*|"
    r"bind\w*|minimum|condition(?:al)?|in return|execu\w*|sign\w*)\b"
)
NUMBER = r"(?:\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|eighteen|twenty(?:[- ]four)?|thirty(?:[- ]six)?|sixty|ninety)"
PERIOD = rf"{NUMBER}(?:\s*\(\d{{1,4}}\))?[\s-]+(?:(?:more|calendar|working|business|continuous|consecutive|full)\s+)?(?:days?|weeks?|months?|years?)\b"
DURATION = pattern(rf"\b(?:{PERIOD}|(?:(?:the\s+)?first|a|an)\s+(?:month|year)|(?:\d{{1,4}})\s+(?:monthly |weekly )?instal[ll]?ments)\b")
EXPLICIT_AMOUNT = pattern(
    rf"\b(?:Rupees|AUD|CAD|SGD)\s+(?:\d[\d,]*(?:\.\d+)?|{NUMBER})\s*(?:lakhs?|lacs?|crores?|thousand)?\b"
    rf"|{AMOUNT_PATTERN.pattern}"
)
TRIGGER = pattern(
    r"\b(?:if|when(?:ever)?|upon|on(?:ly if)?|in (?:the )?event (?:that|of)|where|after|before|"
    r"unless|following|in case of|(?:as a|as the) condition of)\s+[^;.!?\n]{2,185}"
)
DIRECT_TRIGGER = pattern(
    r"^(?:an?\s+|the\s+|your\s+)?(?:early\s+)?"
    r"(?:resign(?:ing|ation)|leaving|terminat(?:ing|ion)|depart(?:ing|ure)|failure|separat(?:ing|ion))"
    r"\b[^.!?;\n]{0,160}"
)
TRIGGER_ACTION = pattern(
    r"\b(?:must|shall|will|would|may|is required|agrees?|undertak\w*|is liable|"
    r"is responsible|obliges?|can be|becomes?|we\s+(?:can|may))\b"
)
TRIGGER_CONSEQUENCE = pattern(
    r"\b(?:obliges?|triggers?|attracts?|results? in|means|makes?|requires?|may result|will result|incurs?|is subject to)\b"
)
AMOUNT_BASIS = pattern(
    rf"\b(?:(?:up to\s+)?\d{{1,3}}(?:\.\d+)?\s*%\s*(?:of\s+(?:the\s+)?(?:[\w'-]+\s+){{0,4}}"
    r"(?:costs?|amount|expenses?|salary|pay|tuition|reimbursement|fees?))?"
    rf"|(?:{NUMBER}|a)(?:\s*\(\d{{1,4}}\))?\s+(?:days?|weeks?|months?|years?)[’']?\s+(?:of\s+)?"
    r"(?:base\s+|basic\s+|gross\s+)?(?:salary|pay|wages)|"
    r"(?:the\s+)?(?:full|total|entire|outstanding|remaining|unrecovered|"
    r"pro[- ]?rated|proportionate)\s+(?:(?:[\w-]+\s+){0,2})"
    r"(?:costs?|expenses?|balance|amount(?:s)?|sum|sums|tuition|reimbursement|fees?)"
    r"|all\s+(?:(?:[\w-]+\s+){0,3})(?:costs?|expenses?|amounts?|fees?|tuition))\b"
)
PAY_LABEL = pattern(r"\b(?:base salary|fixed pay|gross salary|CTC|monthly salary|annual salary|monthly stipend)\b\s*(?::|is|of|will be)?\s*$")
AMOUNT_QUALIFIER = pattern(r"\b(?:up to|not exceeding|at least|a maximum of|a minimum of|capped at)\s*$")
BOND_AMOUNT = pattern(r"\b(?:bond|bond amount|bond value)\s*(?:of|for|:|amounting to)?\s*$")
ORDINARY_PAYMENT = pattern(r"\b(?:paid (?:out )?in full|will be paid|legally entitled|compensat\w* for|credited for)\b")
EMPLOYEE_COST = pattern(r"\b(?:at (?:your|their|my) (?:own )?expense|at (?:your|their|my) (?:own )?cost)\b")


def exact(parent: Passage, start: int, end: int) -> Passage | None:
    value = parent.text[start:end]
    trimmed = value.strip()
    if not trimmed:
        return None
    start += len(value) - len(value.lstrip())
    return Passage(text=trimmed, start=parent.start + start, end=parent.start + start + len(trimmed))


def segments(passage: Passage) -> Iterable[Passage]:
    start = 0
    for boundary in SEPARATORS.finditer(passage.text):
        if part := exact(passage, start, boundary.start()):
            yield part
        start = boundary.end()
    if part := exact(passage, start, len(passage.text)):
        yield part


def asserted(expression: re.Pattern[str], text: str) -> bool:
    return any(not LOCAL_NO.search(text[max(0, match.start() - 85):match.start()]) for match in expression.finditer(text))


def triggering_condition(evidence: Passage) -> Passage | None:
    text = evidence.text
    if lead := DIRECT_TRIGGER.match(text):
        if action := TRIGGER_CONSEQUENCE.search(lead[0]):
            return exact(evidence, lead.start(), lead.start() + action.start())
    for match in TRIGGER.finditer(text):
        value = match[0]
        if not EXIT.search(value) and not re.match(r"(?:if|when|unless|in the event|in case)\b", value, re.I):
            continue
        end = match.end()
        comma = value.find(",")
        if comma >= 0:
            end = match.start() + comma
        elif consequence := TRIGGER_ACTION.search(value):
            if match.start() < 5:
                end = match.start() + consequence.start()
        if result := exact(evidence, match.start(), end):
            return result
    return None


def amount_for(evidence: Passage, condition: Passage | None) -> Passage | None:
    text = evidence.text
    amounts = []
    for match in EXPLICIT_AMOUNT.finditer(text):
        lead = text[max(0, match.start() - 35):match.start()]
        if PAY_LABEL.search(lead) or (condition and condition.start <= evidence.start + match.start() < condition.end):
            continue
        qualifier = AMOUNT_QUALIFIER.search(lead)
        start = match.start() - len(qualifier[0]) if qualifier else match.start()
        amounts.append(exact(evidence, start, match.end()))
    if amounts:
        return amounts[0] if len(amounts) == 1 else None
    bases = [match for match in AMOUNT_BASIS.finditer(text)
             if not condition or not condition.start <= evidence.start + match.start() < condition.end]
    return exact(evidence, *bases[0].span()) if len(bases) == 1 else None


def responsible_party(evidence: Passage) -> Passage | None:
    text = evidence.text
    if match := JOINT_PARTY.search(text):
        return exact(evidence, *match.span())
    for expression in (PAYER, LIABLE_PARTY, DEBTOR):
        if match := expression.search(text):
            return exact(evidence, *match.span("party"))
    for match in POSSESSOR.finditer(text):
        tail = text[match.end():match.end() + 42]
        if WAGES.search(text[match.start():match.end() + 42]) or SETTLEMENT.search(tail):
            return exact(evidence, *match.span())
    return None


def obligation_kinds(text: str) -> list[str]:
    if EXEMPT.search(text) and not re.search(r"\b(?:unless|except)\b", text, re.I):
        return []
    kinds = []
    bound = asserted(BOND, text)
    service = asserted(SERVICE, text)
    if not SERVICE_VOLUNTARY.search(text) and (
        (bound and (SERVICE_REQUIRES.search(text) or DURATION.search(text) or EXIT.search(text)))
        or (service and SERVICE_REQUIRES.search(text) and DURATION.search(text))
    ):
        kinds.append("minimum_service")

    repay_to_employer = WORKER_REPAYS_EMPLOYER.search(text)
    employer_payment = EMPLOYER_PAYS.search(text) or EXPENSE_CLAIM.search(text)
    standard_deduction = STANDARD_DEDUCTION.search(text)
    payroll = WAGES.search(text)
    settlement = SETTLEMENT.search(text)
    debit = asserted(DEBIT, text)
    exit_trigger = EXIT.search(text)
    training = TRAINING.search(text)
    explicit_amount = EXPLICIT_AMOUNT.search(text)
    cost = COST.search(text) or explicit_amount or training
    employee = PARTY.search(text) or POSSESSOR.search(text)
    payer = PAYER.search(text)
    obligation = OBLIGATION.search(text) or payer
    early_payment = payer or COMPANY_RECEIVES.search(text) or EMPLOYEE_COST.search(text)
    recovery = asserted(RECOVERY, text)
    direct_repayment = payer and recovery and employer_payment and payer.start() < employer_payment.start()
    if standard_deduction or (
        employer_payment and not repay_to_employer and not direct_repayment and not (debit and settlement)
    ):
        return kinds
    if DEDUCTION_LIMIT.search(text) or (REIMBURSEMENT_APPROVAL.search(text) and not exit_trigger):
        return kinds
    if asserted(DAMAGES, text) and (obligation or cost):
        kinds.append("liquidated_damages")
    elif debit and (settlement or payroll) and cost and not (ORDINARY_PAYMENT.search(text) and not recovery):
        if employee or settlement or exit_trigger:
            kinds.append("final_settlement_deduction" if settlement else "payroll_deduction")
    elif asserted(PENALTY, text) and (obligation or cost or exit_trigger):
        kinds.append("early_exit_charge" if exit_trigger else "repayment")
    elif exit_trigger and ((bound and obligation and explicit_amount) or (employee and PAY_IN_LIEU.search(text))):
        kinds.append("early_exit_charge")
    elif (recovery or (exit_trigger and early_payment)) and cost and obligation and (
        employee or repay_to_employer or (exit_trigger and training)
    ):
        if training:
            kinds.append("training_repayment")
        elif exit_trigger and early_payment and not recovery:
            kinds.append("early_exit_charge")
        else:
            kinds.append("repayment")
    return kinds


def extract_financial_obligations(source: Iterable[Passage]) -> list[FinancialObligation]:
    results = []
    for passage in source:
        for segment in segments(passage):
            text = segment.text
            kinds = obligation_kinds(text)
            if not kinds:
                continue
            condition = triggering_condition(segment)
            party = responsible_party(segment)
            monetary_amount = amount_for(segment, condition)
            duration = DURATION.search(condition.text) if condition else None
            duration_span = exact(condition, *duration.span()) if duration else None
            if duration_span is None:
                duration_span = next((
                    exact(segment, *match.span()) for match in DURATION.finditer(text)
                    if not monetary_amount or not monetary_amount.start <= segment.start + match.start() < monetary_amount.end
                ), None)
            for kind in kinds:
                amount = monetary_amount
                if kind == "minimum_service" and (
                    amount is None or len(kinds) != 1 or not BOND_AMOUNT.search(text[:amount.start - segment.start])
                ):
                    amount = None
                results.append(FinancialObligation(
                    kind=kind, evidence=segment, condition=condition, responsible_party=party,
                    duration=duration_span, amount=amount,
                ))
    return results


def concern_category(obligation: FinancialObligation) -> str:
    return "Employment bond" if obligation.kind == "minimum_service" else "Financial penalty"


def scan_offer_concerns(text: str):
    source = list(concern_passages(text))
    previous, candidates = scan_concerns(text, source=source)
    findings = [item for item in previous if item.category not in FINANCIAL_CATEGORIES]
    obligations = extract_financial_obligations(source)
    reported = set()
    for obligation in obligations:
        category = concern_category(obligation)
        evidence = obligation.evidence
        key = (evidence.start, evidence.end, category)
        if key not in reported:
            findings.append(make_concern(category, evidence))
            reported.add(key)
    findings.sort(key=lambda item: (item.evidence.start, item.category))
    candidates = [(passage, label) for passage, label in candidates if label not in FINANCIAL_CATEGORIES]
    return findings, candidates, obligations
