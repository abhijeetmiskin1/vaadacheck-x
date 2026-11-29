"""Deterministic, evidence-conditioned teach-back evaluation.

This module only evaluates whether an answer reflects a cited document term.
It never changes the associated verification finding or a citizen's decision.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from financial_intelligence import Concept, interpret_financial_text, normalize_number


class UnderstandingStatus(str, Enum):
    NOT_CHECKED = "NOT_CHECKED"
    UNDERSTOOD = "UNDERSTOOD"
    MISUNDERSTOOD = "MISUNDERSTOOD"
    PARTIALLY_UNDERSTOOD = "PARTIALLY_UNDERSTOOD"
    UNCERTAIN = "UNCERTAIN"
    DECLINED_TO_ANSWER = "DECLINED_TO_ANSWER"
    INVALIDATED_BY_REVISION = "INVALIDATED_BY_REVISION"


class FindingContext(BaseModel):
    """Only normalized values supported by the finding's document evidence."""

    finding_id: str | None = None
    category: str = Field(min_length=1)
    verification_status: str | None = None
    promised_value: str | None = None
    document_value: str | None = None
    unit: str | None = None
    evidence_text: str | None = None
    evidence_page: int | None = None
    document_version: int | None = None


class UnderstandingCheck(BaseModel):
    check_id: str
    finding_id: str | None
    question: str
    expected_value: str | None
    document_version: int | None
    invalidated: bool = False


class EvaluationResult(BaseModel):
    check_id: str
    finding_id: str | None
    status: UnderstandingStatus
    actual_value: str | None = None
    expected_value: str | None = None
    explanation: str
    needs_clarification: bool = False
    # Teach-back describes comprehension only; it cannot resolve a finding.
    finding_resolved: Literal[False] = False


def evaluate_deduction_answer(check_id: str, finding_id: str, expected: str, answer: str) -> EvaluationResult:
    normalized = " ".join(answer.casefold().strip(" .!?।").split())
    choices = {
        "yes": {"yes", "हाँ", "हां", "haan"},
        "no": {"no", "नहीं", "नही", "nahi", "nahin"},
        "cannot_tell": {"cannot tell", "can't tell", "not clear", "पता नहीं चलता", "स्पष्ट नहीं है"},
    }
    actual = next((key for key, alternatives in choices.items() if normalized in alternatives), None)
    status = (UnderstandingStatus.UNCERTAIN if actual is None else
              UnderstandingStatus.UNDERSTOOD if actual == expected else UnderstandingStatus.MISUNDERSTOOD)
    reason = {
        "yes": "The written clause specifies a deduction from the amount credited.",
        "no": "The written clause states a different collection method or a zero charge.",
        "cannot_tell": "The available clause leaves the collection mechanism unclear or conditional.",
    }
    return EvaluationResult(check_id=check_id, finding_id=finding_id, status=status, actual_value=actual,
        expected_value=expected, explanation=reason[expected], needs_clarification=status != UnderstandingStatus.UNDERSTOOD)


NUMBER_WORDS: dict[str, Decimal] = {
    "zero": Decimal(0), "shunya": Decimal(0), "शून्य": Decimal(0),
    "ek": Decimal(1), "one": Decimal(1), "एक": Decimal(1),
    "do": Decimal(2), "two": Decimal(2), "दो": Decimal(2),
    "teen": Decimal(3), "three": Decimal(3), "तीन": Decimal(3),
    "char": Decimal(4), "four": Decimal(4), "चार": Decimal(4),
    "paanch": Decimal(5), "five": Decimal(5), "पाँच": Decimal(5), "पांच": Decimal(5),
    "chhe": Decimal(6), "six": Decimal(6), "छह": Decimal(6),
    "saat": Decimal(7), "seven": Decimal(7), "सात": Decimal(7),
    "aath": Decimal(8), "eight": Decimal(8), "आठ": Decimal(8),
    "nau": Decimal(9), "nine": Decimal(9), "नौ": Decimal(9),
    "das": Decimal(10), "ten": Decimal(10), "दस": Decimal(10),
    "barah": Decimal(12), "twelve": Decimal(12), "बारह": Decimal(12),
    "pandra": Decimal(15), "fifteen": Decimal(15), "पंद्रह": Decimal(15),
    "pachis": Decimal(25), "twenty-five": Decimal(25), "पच्चीस": Decimal(25),
    "pachaas": Decimal(50), "fifty": Decimal(50), "पचास": Decimal(50),
    "tees": Decimal(30), "thirty": Decimal(30), "तीस": Decimal(30),
    "hazar": Decimal(1000), "hazaar": Decimal(1000), "thousand": Decimal(1000), "हजार": Decimal(1000), "हज़ार": Decimal(1000),
    "lakh": Decimal(100000), "lac": Decimal(100000), "लाख": Decimal(100000),
    "dedh": Decimal("1.5"), "डेढ़": Decimal("1.5"), "ढाई": Decimal("2.5"),
}


def parse_spoken_amount(text: str, *, written_context: bool = False) -> list[Decimal]:
    """Return amounts explicitly present in common English/Hindi/Hinglish forms.

    The deliberately small grammar abstains on expressions it cannot parse;
    it does not guess based on a nearby number alone.
    """
    normalized = text.lower().replace(",", "")
    values: list[Decimal] = []
    financial_cue = r"₹|rs\.?|rupee|rupay|rupaye|fee|charge|pay|cost|amount|देने|देना|देंगे|लग|फीस|शुल्क|रुप"
    # Numeric amounts and simple decimal amounts, optionally followed by scale.
    for match in re.finditer(r"(?<![\w.])\d+(?:\.\d+)?(?:\s*(?:lakh|lac|crore|thousand|hazaar|hazar))?", normalized):
        token = match.group(0).strip()
        parts = token.split()
        try:
            value = Decimal(parts[0])
        except InvalidOperation:
            continue
        if len(parts) > 1:
            value *= Decimal(100000) if parts[1] in {"lakh", "lac"} else Decimal(10000000) if parts[1] == "crore" else Decimal(1000)
        context = normalized[max(0, match.start() - 28):min(len(normalized), match.end() + 28)]
        is_bare_answer = bool(re.fullmatch(r"\s*(?:₹|rs\.?|inr)?\s*\d+(?:\.\d+)?\s*(?:₹|rs\.?|inr)?\s*", normalized))
        if written_context or re.search(financial_cue, context) or is_bare_answer:
            if not re.search(r"account|phone|mobile|otp|खाता|मोबाइल|अकाउंट", context):
                values.append(value)

    if re.search(r"nothing\s+(?:to\s+)?pay|kuch(?:h)?\s+bhi\s+nahi|kuch\s+nahi|कुछ\s+भी\s+नहीं|कुछ\s+नहीं|nahi\s+dena|nahin\s+dena", normalized):
        values.append(Decimal(0))

    # Word numbers: e.g. "three thousand", "teen hazaar", "एक हजार".
    keys = sorted(NUMBER_WORDS, key=len, reverse=True)
    word_pattern = "|".join(re.escape(k) for k in keys)
    token_re = re.compile(rf"(?<!\w)(?:{word_pattern})(?!\w)", re.IGNORECASE)
    tokens = list(token_re.finditer(normalized))
    i = 0
    while i < len(tokens):
        first = tokens[i]
        start = first.start()
        total = Decimal(0)
        current = Decimal(0)
        end = first.end()
        while i < len(tokens):
            word = tokens[i].group(0).lower()
            value = NUMBER_WORDS[word]
            if word in {"thousand", "hazaar", "hazar", "हजार", "हज़ार", "lakh", "lac", "लाख"}:
                total += max(current, Decimal(1)) * value
                current = Decimal(0)
            elif value < 1000:
                current += value
            end = tokens[i].end()
            i += 1
            if i >= len(tokens) or normalized[end:tokens[i].start()].strip() not in {"", "and", "aur"}:
                break
        amount = total + current
        context = normalized[max(0, start - 28):min(len(normalized), end + 32)]
        if first.group(0) == "do" and re.match(r"\s+(?:not|you|i|we|they|need|have|pay)\b", normalized[end:]):
            continue
        if (amount == 0 or written_context or re.search(financial_cue, context)) and not re.search(
                r"account|phone|mobile|otp|खाता|मोबाइल|अकाउंट", context):
            values.append(amount)

    return values


def _normalized_category(category: str) -> str:
    key = category.lower().strip().replace("-", "_").replace(" ", "_")
    if key in {"insurance", "insurance_requirement", "insurance_status"}:
        return "insurance"
    if key in {"processing_fee", "fee", "processing_charge", "administration_fee"}:
        return "fee"
    return key


def generate_question(finding: FindingContext, language: str = "hi-IN") -> str:
    """Generate a short teach-back question tied to the cited term."""
    category = _normalized_category(finding.category)
    if category == "fee":
        if language.lower().startswith("en"):
            return "According to this document, what fee would you have to pay?"
        return "इस दस्तावेज़ के अनुसार, आपको कितनी फीस देनी होगी?"
    if category == "insurance":
        if language.lower().startswith("en"):
            return "According to this document, is the insurance optional or required?"
        return "इस दस्तावेज़ के अनुसार, बीमा लेना वैकल्पिक है या ज़रूरी?"
    if category == "interest_rate":
        if language.lower().startswith("en"):
            return "What interest rate does the written agreement state?"
        return "लिखित समझौते में ब्याज दर कितनी दी गई है?"
    if category in {"loan_duration", "duration", "tenure"}:
        if language.lower().startswith("en"):
            return "For how long does the document say you will repay this loan?"
        return "दस्तावेज़ के अनुसार, आपको कितने समय तक यह लोन चुकाना होगा?"
    if language.lower().startswith("en"):
        return "Can you explain this written term in your own words?"
    return "क्या आप इस लिखित शर्त को अपने शब्दों में समझा सकते हैं?"


_ANSWER_CLAUSES = re.compile(
    r"\b(?:but|lekin|magar|par|whereas|however|and|aur)\b|"
    r"लेकिन|मगर|पर|और|[;!?।]|[.,](?!\d)", re.I)
_REPORTED_WORDS = re.compile(
    r"\b(?:agent|lender|bank|promis\w*|bola|bataya|kaha|told|said)\b|एजेंट|वादा|बताया|बोला", re.I)
_WRITTEN_WORDS = re.compile(
    r"\b(?:document|agreement|contract|paper|likha|written)\b|दस्तावेज़?|समझौते|कागज़|लिखा", re.I)
_AMOUNT_NEGATION = re.compile(
    r"\b(?:not|nahi|nahin|never)\b|नहीं", re.I)


def _amount_status(answer: str, expected: Decimal, category: str = "processing_fee") -> tuple[UnderstandingStatus, Decimal | None]:
    text = answer.casefold().strip()
    if re.search(r"\b(i don.t know|don.t know|pata nahi|samajh nahi|mujhe nahi pata|mujhe nahi maloom)\b|नहीं पता|पता नहीं|समझ नहीं", text):
        return UnderstandingStatus.DECLINED_TO_ANSWER, None
    if re.search(r"\b(?:not sure|unsure|maybe|probably|lagta hai|sure nahin?|sure nahi)\b|शायद|पक्का नहीं", text):
        return UnderstandingStatus.UNCERTAIN, None

    target = {
        "fee": Concept.PROCESSING_FEE,
        "processing_charge": Concept.PROCESSING_FEE,
        "processing_fee": Concept.PROCESSING_FEE,
        "administration_fee": Concept.ADMINISTRATION_FEE,
    }.get(category)
    affirmative: list[Decimal] = []
    rejected: list[Decimal] = []
    for clause in _ANSWER_CLAUSES.split(text):
        if _REPORTED_WORDS.search(clause) and not _WRITTEN_WORDS.search(clause):
            continue
        mentions = interpret_financial_text(clause)
        if mentions:
            values = [mention.value for mention in mentions if mention.concept == target and mention.value is not None]
            if len({mention.concept for mention in mentions}) > 1 and _AMOUNT_NEGATION.search(clause):
                return UnderstandingStatus.UNCERTAIN, None
            rejected.extend(mention.rejected_value for mention in mentions
                            if mention.concept == target and mention.rejected_value is not None)
        else:
            bare = normalize_number(clause.strip())
            values = [bare] if bare is not None else parse_spoken_amount(
                clause, written_context=bool(_WRITTEN_WORDS.search(clause)))
        for value in values:
            # "Nothing to pay" is a zero assertion. A negated positive
            # amount may explain a disagreement but cannot satisfy the check.
            if value != 0 and _AMOUNT_NEGATION.search(clause):
                rejected.append(value)
            else:
                affirmative.append(value)

    distinct = set(affirmative)
    if len(distinct) > 1:
        return UnderstandingStatus.UNCERTAIN, None
    if distinct:
        actual = affirmative[-1]
        return (UnderstandingStatus.UNDERSTOOD if actual == expected else UnderstandingStatus.MISUNDERSTOOD), actual
    if rejected:
        return UnderstandingStatus.MISUNDERSTOOD, rejected[-1]
    return UnderstandingStatus.UNCERTAIN, None


def _insurance_status(answer: str, expected: str) -> tuple[UnderstandingStatus, str | None]:
    text = answer.lower()
    if re.search(r"i don.t know|not sure|unsure|pata nahi|mujhe nahi pata|mujhe nahi maloom|नहीं पता|पता नहीं|समझ नहीं", text):
        return UnderstandingStatus.DECLINED_TO_ANSWER, None
    negated_optional = bool(re.search(r"not\s+optional|optional\s+(?:nahi|nahin)|वैकल्पिक\s+नहीं", text))
    negated_required = bool(re.search(r"not\s+(?:required|mandatory|compulsory)|(?:ज़रूरी|जरूरी)\s+नहीं", text))
    required = bool(re.search(r"mandatory|required|compulsory|zaroori|ज़रूरी|जरूरी|अनिवार्य|लाज़मी|लाजमी", text)) or negated_optional
    optional = bool(re.search(r"optional|marzi|choice|वैकल्पिक", text)) or negated_required
    if negated_optional:
        optional = False
    if negated_required:
        required = False
    if required and optional:
        # The contrast is valid only if it attributes the two statements to
        # reported speech vs the document. Otherwise the user's belief is unclear.
        has_contrast = bool(re.search(r"agent|bola|boli|told|said|promise|वादा|एजेंट", text)) and bool(re.search(r"document|agreement|paper|लिखा|दस्तावेज़|समझौते|कागज़", text))
        if has_contrast:
            document_side_required = bool(re.search(r"(?:document|agreement|paper|लिखा|दस्तावेज़|समझौते|कागज़).{0,45}(?:mandatory|required|compulsory|ज़रूरी|जरूरी|अनिवार्य|लाज़मी|लाजमी)", text))
            document_side_optional = bool(re.search(r"(?:document|agreement|paper|लिखा|दस्तावेज़|समझौते|कागज़).{0,45}(?:optional|वैकल्पिक)", text))
            actual = "required" if document_side_required else "optional" if document_side_optional else None
            if actual == expected:
                return UnderstandingStatus.UNDERSTOOD, actual
        return UnderstandingStatus.UNCERTAIN, None
    if required:
        actual = "required"
    elif optional:
        actual = "optional"
    else:
        return UnderstandingStatus.UNCERTAIN, None
    return (UnderstandingStatus.UNDERSTOOD if actual == expected else UnderstandingStatus.MISUNDERSTOOD), actual


def evaluate_answer(
    finding: FindingContext,
    answer: str | None,
    *,
    check_id: str,
    invalidated: bool = False,
) -> EvaluationResult:
    """Evaluate a teach-back answer against a normalized written term.

    No answer affects the contradiction itself: ``finding_resolved`` is always
    false, even after an UNDERSTOOD result.
    """
    expected_raw = finding.document_value
    question = generate_question(finding)
    if invalidated:
        return EvaluationResult(check_id=check_id, finding_id=finding.finding_id,
                                status=UnderstandingStatus.INVALIDATED_BY_REVISION,
                                expected_value=expected_raw,
                                explanation="The document changed; check understanding again against the new version.",
                                needs_clarification=True)
    if answer is None or not answer.strip():
        return EvaluationResult(check_id=check_id, finding_id=finding.finding_id,
                                status=UnderstandingStatus.NOT_CHECKED,
                                expected_value=expected_raw,
                                explanation="No answer was provided yet.", needs_clarification=True)
    if not expected_raw:
        return EvaluationResult(check_id=check_id, finding_id=finding.finding_id,
                                status=UnderstandingStatus.UNCERTAIN,
                                explanation="The written value is not clear enough to assess this answer.",
                                needs_clarification=True)

    category = _normalized_category(finding.category)
    if category == "fee" and finding.unit not in {None, "INR"}:
        status, actual_value = UnderstandingStatus.UNCERTAIN, None
    elif category == "fee":
        try:
            expected = Decimal(expected_raw)
        except InvalidOperation:
            status, actual = UnderstandingStatus.UNCERTAIN, None
        else:
            status, actual = _amount_status(answer, expected, finding.category)
        actual_value = str(actual) if actual is not None else None
    elif category == "insurance":
        expected = expected_raw.strip().lower()
        status, actual = _insurance_status(answer, expected)
        actual_value = actual
    else:
        # Avoid false confidence for categories without a reviewed evaluator.
        status, actual_value = UnderstandingStatus.UNCERTAIN, None

    explanations = {
        UnderstandingStatus.UNDERSTOOD: "Your explanation matches the term extracted from the cited document. The reported promise finding remains unchanged.",
        UnderstandingStatus.MISUNDERSTOOD: "Your answer differs from the term extracted from the cited document. Review the evidence and try explaining it again.",
        UnderstandingStatus.PARTIALLY_UNDERSTOOD: "Part of your answer matches the document, but another amount or condition needs clarification.",
        UnderstandingStatus.UNCERTAIN: "The answer was not clear enough to compare confidently. Please explain the term another way.",
        UnderstandingStatus.DECLINED_TO_ANSWER: "You do not need to answer. The written term and its evidence remain available to review.",
    }
    needs_clarification = status in {
        UnderstandingStatus.MISUNDERSTOOD,
        UnderstandingStatus.PARTIALLY_UNDERSTOOD,
        UnderstandingStatus.UNCERTAIN,
    }
    return EvaluationResult(
        check_id=check_id, finding_id=finding.finding_id, status=status,
        actual_value=actual_value, expected_value=expected_raw,
        explanation=explanations[status], needs_clarification=needs_clarification,
    )


def create_check(finding: FindingContext, *, check_id: str, language: str = "hi-IN") -> UnderstandingCheck:
    """Create a persistent-ready check record; no finding mutation occurs."""
    return UnderstandingCheck(
        check_id=check_id,
        finding_id=finding.finding_id,
        question=generate_question(finding, language),
        expected_value=finding.document_value,
        document_version=finding.document_version,
    )
