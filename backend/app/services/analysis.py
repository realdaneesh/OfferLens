import re

from ..models.analysis import AnalysisReport, Concern, Detail, EmploymentDetails, Passage

UNKNOWN = re.compile(r"^(?:n/?a|none|unknown|tbd|to be (?:confirmed|decided|determined)|not (?:specified|provided|applicable))\.?$", re.I)
NUMBER = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirty|sixty|ninety)"
PERIOD = rf"{NUMBER}(?:\s+|-)(?:(?:calendar|working|business)\s+)?(?:days?|weeks?|months?|years?)\b"
EMPLOYMENT_TYPE = r"\b(?:internship|full[- ]time|part[- ]time|fixed[- ]term|permanent|temporary|contract(?:ual)?|apprenticeship)\b"
DATE = r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Z][a-z]{2,8}\.?\s+\d{4}|[A-Z][a-z]{2,8}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})\b"
AMOUNT = r"(?:[₹$£€]|\b(?:INR|USD|GBP|EUR|Rs\.?))\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:lakhs?|lacs?|LPA|crores?|k|m)\b)?|\b\d[\d,]*(?:\.\d+)?\s*(?:LPA|lakhs?|lacs?|crores?|INR|USD|GBP|EUR)\b"
PAY_PERIOD = r"(?:\s*(?:per|/)\s*(?:calendar\s+)?(?:month|year|annum|hour|week|day)\b|\s+(?:monthly|annually|yearly)\b)?"
PAY_CONTEXT = re.compile(r"\b(?:compensation|salary|stipend|remuneration|wages?|base pay|CTC|earn|paid)\b", re.I)
AMOUNT_PATTERN = re.compile(rf"(?:{AMOUNT})(?:\s*(?:to|–|-)\s*(?:{AMOUNT}|\d[\d,]*(?:\.\d+)?))?{PAY_PERIOD}", re.I)
LABELS = {
    "company_name": r"company(?: name)?|employer(?: name)?|organisation(?: name)?|organization(?: name)?",
    "job_title": r"job title|position(?: title)?|job role|role|designation",
    "employment_type": r"(?:employment|engagement|job|offer|position) type|type of employment",
    "compensation": r"compensation|(?:monthly |annual |base |gross )?(?:salary|stipend|remuneration|pay)|CTC",
    "duration": r"(?:internship |contract |employment )?duration|term length",
    "joining_date": r"joining date|start date|date of joining|commencement date",
    "work_location": r"(?:work |office |job )?location|place of work|work mode|work arrangement",
    "notice_period": r"notice(?: period)?",
    "probation_period": r"probation(?: period)?",
}
LABEL_PATTERNS = {
    key: re.compile(rf"^\s*(?:[-•]\s*)?(?:{names})\s*[:–—]\s*(?P<value>.+)", re.I)
    for key, names in LABELS.items()
}
NARRATIVE_PATTERNS = {
    "company_name": (
        rf"\b(?:position|role|internship)(?:\s+of|\s+as|\s+for)?\s+[^,\n.!?:]{{2,85}}?\s+(?:at|with)\s+(?P<value>[A-Z][\w&’' .-]{{1,80}}?)(?=(?:\s+(?:starting|beginning|as|from|in|on)\b)|[,\n.!?]|$)",
        r"\b(?:on behalf of|welcome to)\s+(?P<value>[A-Z][\w&’' .-]{1,80}?)(?=[,\n.!?]|$)",
    ),
    "job_title": (
        r"\b(?:position|role)\s+(?:of|as)\s+(?P<value>[^,\n.!?]{2,90}?)(?=\s+(?:at|with|starting|beginning|from|on)\b|[,\n.!?]|$)",
        r"\boffer you\s+(?:a |an |the )?(?:full[- ]time |part[- ]time )?(?P<value>[^,\n.!?]{2,80}?)\s+(?:full[- ]time\s+|part[- ]time\s+)?(?:position|role)\b",
        r"\byou will (?:join|work|serve)\s+as\s+(?:a |an |the )?(?P<value>[^,\n.!?]{2,85}?)(?=\s+(?:at|with|starting|beginning|from|on)\b|[,\n.!?]|$)",
    ),
    "employment_type": (
        rf"(?P<value>{EMPLOYMENT_TYPE})(?=\s+(?:offer|role|position|employment|contract)\b|[.!?]|$)",
        rf"\b(?:this|the role|the position)\s+is\s+(?:an?\s+)?(?P<value>{EMPLOYMENT_TYPE})",
    ),
    "duration": (rf"\b(?:internship|contract|placement|appointment)\b[^.!?\n]{{0,65}}?\b(?:lasts?|runs? for|will last|period of|duration of|for)\s+(?P<value>{PERIOD})", rf"\b(?P<value>{PERIOD})\s+(?:internship|contract|placement)\b"),
    "joining_date": (rf"\b(?:start(?:ing)?|join(?:ing)?|commenc(?:e|es|ing)|begin(?:s|ning)?)\s+(?:date\s+is\s+|on\s+)?(?P<value>{DATE})",),
    "work_location": (r"\b(?:based|located|work)\s+(?:at|in|from)\s+(?:our\s+)?(?P<value>[^,;\n.!?]{2,72}?)(?=\s+(?:starting|on|from|as|for)\b|[,;\n.!?]|$)",
                      r"\b(?:work|position|role)\s+(?:is\s+|will be\s+)?(?P<value>remotely|remote|hybrid|on[- ]site)\b"),
    "notice_period": (rf"\b(?P<value>{PERIOD})(?:[’']\s*|\s+)(?:written\s+)?notice\b",
                      rf"\bnotice(?: period)?\s+(?:of|is|will be)\s+(?P<value>{PERIOD})"),
    "probation_period": (rf"\bprobation(?:ary)?(?: period)?[^.!?\n]{{0,32}}?\b(?:of|for|is|lasts|will be)\s+(?P<value>{PERIOD})",
                         rf"\b(?P<value>{PERIOD})\s+probation(?:ary period)?\b"),
}
CONDITION = re.compile(
    r"\b(?:subject to|contingent (?:on|upon)|conditional (?:on|upon)|background check|"
    r"non[- ]compete|confidentiality|employment bond|service bond|work authori[sz]ation|"
    r"exclusivity|overtime|relocation|termination|notice period|written notice|probation(?:ary period)?|"
    r"working hours|onboarding fee|registration fee|security deposit|must (?:provide|sign|complete|pay)|"
    r"required to (?:provide|sign|complete|pay))\b", re.I
)
CONDITIONS_HEADER = re.compile(r"^(?:employment conditions|conditions(?: of employment)?|terms and conditions)\s*:\s*(.*)$", re.I)
ABBREVIATION = re.compile(r"\b(?:rs|mr|mrs|ms|dr|pvt|ltd|inc|co|e\.g|i\.e|a\.m|p\.m|no)\.$", re.I)


def passages(text: str) -> list[Passage]:
    """Keep all evidence as exact, half-open Unicode character spans."""
    parts: list[tuple[int, int]] = []
    for line in re.finditer(r"[^\r\n]+", text):
        value = line.group().strip()
        if not value:
            continue
        start = line.start() + len(line.group()) - len(line.group().lstrip())
        end = start + len(value)
        if parts:
            previous_start, previous_end = parts[-1]
            previous = text[previous_start:previous_end]
            gap = text[previous_end:start].replace("\r\n", "\n")
            if (
                gap.count("\n") == 1
                and not previous.endswith((".", "!", "?", ":"))
                and not CONDITIONS_HEADER.match(value)
                and not any(pattern.match(value) for pattern in LABEL_PATTERNS.values())
                and (value[0].islower() or value[0] in "₹$£€")
            ):
                parts[-1] = (previous_start, end)
                continue
        parts.append((start, end))

    result = []
    for start, end in parts:
        cursor = start
        for boundary in re.finditer(r"[.!?](?=\s|$)", text[start:end]):
            stop = start + boundary.end()
            if ABBREVIATION.search(text[max(cursor, stop - 8):stop]):
                continue
            add_passage(result, text, cursor, stop)
            cursor = stop
        add_passage(result, text, cursor, end)
    return result


def add_passage(result: list[Passage], text: str, start: int, end: int) -> None:
    if value := text[start:end].strip():
        start += len(text[start:end]) - len(text[start:end].lstrip())
        result.append(Passage(text=value, start=start, end=start + len(value)))


def is_known(value: str) -> bool:
    return bool(value and not UNKNOWN.fullmatch(value))


def extract_details(text: str, sentences: list[Passage]) -> EmploymentDetails:
    values: dict[str, Detail] = {}
    conditions: list[Passage] = []
    in_conditions = False
    previous_end = 0
    for sentence in sentences:
        if re.search(r"\r?\n[ \t]*\r?\n", text[previous_end:sentence.start]):
            in_conditions = False
        previous_end = sentence.end
        line = " ".join(sentence.text.split())
        header = CONDITIONS_HEADER.match(line)
        if header:
            in_conditions = True
            if header.group(1).strip():
                conditions.append(sentence)
            continue
        labelled = False
        for key, pattern in LABEL_PATTERNS.items():
            found = pattern.match(line)
            if not found:
                continue
            labelled = True
            if key in values:
                continue
            value = found["value"].strip()
            if key == "compensation" and not (
                AMOUNT_PATTERN.search(value) or re.search(r"^\d[\d,]*(?:\.\d+)?\b|\bunpaid\b", value, re.I)
            ):
                continue
            if is_known(value):
                values[key] = Detail(value=value, evidence=sentence)
        if labelled or re.match(r"^(?:regards|sincerely|thank you|best(?: regards)?)\b|^\w.{0,35}:$", line, re.I):
            in_conditions = False
        elif in_conditions or CONDITION.search(line):
            conditions.append(sentence)

    for sentence in sentences:
        line = " ".join(sentence.text.split())
        for key, patterns in NARRATIVE_PATTERNS.items():
            if key in values:
                continue
            for pattern in patterns:
                found = re.search(pattern, line, re.I)
                if found and is_known(found["value"].strip()):
                    values[key] = Detail(value=found["value"].strip(), evidence=sentence)
                    break
        if "compensation" not in values and re.search(r"\b(?:unpaid\s+(?:internship|role|placement)|(?:internship|role|placement)\s+is\s+unpaid)\b", line, re.I):
            unpaid = re.search(r"\bunpaid\b", line, re.I)
            if unpaid:
                values["compensation"] = Detail(value=unpaid.group(), evidence=sentence)
        if "compensation" not in values and PAY_CONTEXT.search(line):
            for clause in re.split(r";|\b(?:but|however|whereas)\b", line, flags=re.I):
                if not PAY_CONTEXT.search(clause) or re.search(r"\b(?:fee|deposit|penalty|fine)\b", clause, re.I):
                    continue
                found = AMOUNT_PATTERN.search(clause)
                if found:
                    values["compensation"] = Detail(value=found.group(), evidence=sentence)
                    break
    return EmploymentDetails(**values, employment_conditions=conditions or None)


CONCERN_RULES = (
    ("Upfront fee", r"\b(?:(?:registration|on[- ]?boarding|application|processing|training|placement|joining|administrative|recruitment)\s+fees?|(?:upfront|advance)\s+(?:fees?|payments?))\b",
     "The offer mentions a fee or payment connected to getting started. Confirm what it covers and whether payment is expected.",
     "Is any payment required to take this role, and where can I verify that policy?"),
    ("Security deposit", r"\b(?:security|refundable|caution|equipment)\s+deposit(?:s)?\b",
     "The offer mentions a deposit. Check when it is due, how it is handled, and the refund terms.",
     "Is a deposit required, and can you share the written refund terms?"),
    ("Password or OTP request", r"\b(?:passwords?|OTPs?|one[- ]time (?:passcodes?|passwords?|codes?)|verification codes?)\b",
     "The message appears to request a password or verification code. Those credentials may grant access to your account.",
     "Can I complete this step through an official portal without sharing a password or one-time code?"),
    ("Guaranteed placement", r"\b(?:guarantee(?:d|s)?\s+(?:(?:a|your|job)\s+){0,2}(?:placement|job|employment)|(?:placement|job|employment)\s+(?:is\s+)?guaranteed|100\s*%\s+(?:job\s+)?placement)\b",
     "The offer claims placement or employment is guaranteed. Ask what that means and what the promise depends on.",
     "What does the placement guarantee cover, and what are the written eligibility terms?"),
    ("Urgent acceptance deadline", r"\b(?:accept(?:ance)?|respond|reply|confirm(?:ation)?|sign|offer\s+expires?)\b.{0,85}\b(?:immediately|urgently|today|tonight|within\s+(?:\d{1,2}\s*(?:hours?|hrs?)|(?:one|two|1|2)\s+days?)|by\s+(?:end of (?:the )?day|midnight|(?:close|end) of business today))\b",
     "The offer appears to leave a short time to respond. That can make it harder to check the details first.",
     "What is the exact deadline and time zone, and can I have time to review the offer?"),
    ("Employment bond", r"\b(?:(?:employment|service|training|retention)\s+bonds?|bond\s+(?:period|agreement)|(?:sign|execute)\s+(?:an?\s+)?bond)\b",
     "The offer mentions a bond that may limit when or how you can leave.",
     "What are the bond duration, exit terms and any repayment obligations?"),
    ("Financial penalty", r"\b(?:financial penalt(?:y|ies)|(?:penalt(?:y|ies)|fine)\s+(?:of|for|will|applies)|liquidated damages|(?:pay|repay|reimburse)\b.{0,60}\b(?:if|upon)\s+(?:you\s+)?(?:resign|leav|quit|terminat))",
     "The offer mentions a possible financial consequence. Check what triggers it and the amount.",
     "Under what conditions would I owe money, and how is the amount calculated?"),
    ("Unclear compensation", r"\b(?:(?:salary|stipend|compensation|remuneration|pay|CTC)\s*(?:(?:is|will be)\s+|:\s*)?(?:to be (?:discussed|determined|confirmed|decided)|TBD|undisclosed|not (?:specified|disclosed|stated)|(?:discussed|determined|confirmed|decided)\s+(?:later|after joining)|as per (?:company|industry)|depends? on performance|(?:commission|performance)[- ]only)|(?:commission|performance)[- ]only\s+(?:pay|compensation))\b",
     "The offer describes pay without a clear guaranteed amount or basis.",
     "What is the guaranteed pay, in which currency, and what portion is variable?"),
)
RULES = tuple((category, re.compile(pattern, re.I), explanation, question)
              for category, pattern, explanation, question in CONCERN_RULES)
CONTRAST = re.compile(r"\s*(?:;|\b(?:but|however|although|except|whereas)\b)\s*", re.I)
NEGATIVE_PREFIX = re.compile(r"\b(?:no(?!\s+later\b)|never|without|do(?:es)?\s+not|don't|doesn't|will\s+not|won't|not)\b(?:[\s:-]+\w+){0,4}[\s:-]*$", re.I)
NEGATIVE_SUFFIX = re.compile(
    r"^\s*(?::\s*)?(?:none\b|n/?a\b|(?:is|are|was|were|will be|shall be)?\s*"
    r"(?:not\s+(?:required|charged|payable|applicable|deducted|owed|requested|collected|mandatory)|"
    r"waived\b|free\b)|(?:will|shall|would)\s+not\s+be\s+(?:charged|required|collected|requested)|"
    r"(?:does|do)\s+not\s+apply|(?:isn't|aren't)\s+(?:required|charged|payable))", re.I
)
CREDENTIAL_REQUEST = re.compile(r"\b(?:send|share|provide|submit|enter|give|hand over|ask for|require(?:d|s)?|reply with|tell us)\b", re.I)


def is_negated(clause: str, match: re.Match[str]) -> bool:
    return bool(NEGATIVE_PREFIX.search(clause[:match.start()]) or NEGATIVE_SUFFIX.search(clause[match.end():]))


def detect_concerns(sentences: list[Passage]) -> list[Concern]:
    concerns = []
    for sentence in sentences:
        segments = CONTRAST.split(" ".join(sentence.text.split()))
        for category, pattern, explanation, question in RULES:
            for segment in segments:
                if category == "Password or OTP request" and not CREDENTIAL_REQUEST.search(segment):
                    continue
                if not any(not is_negated(segment, match) for match in pattern.finditer(segment)):
                    continue
                concerns.append(Concern(category=category, evidence=sentence, explanation=explanation, question=question))
                break
    return concerns


def analyse_text(text: str) -> AnalysisReport:
    """Reproduce the Phase 5B rules baseline for evaluation."""
    sentences = passages(text)
    return AnalysisReport(details=extract_details(text, sentences), concerns=detect_concerns(sentences))
