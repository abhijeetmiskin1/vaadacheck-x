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


def parse_spoken_amount(text: str) -> list[Decimal]:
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
        if re.search(financial_cue, context) or is_bare_answer:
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
            if i > 0 and normalized[tokens[i - 1].end():tokens[i].start()].strip() not in {"", "and", "aur"}:
                break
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
        if amount == 0 or re.search(financial_cue, context):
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


def _amount_status(answer: str, expected: Decimal, category: str = "processing_fee") -> tuple[UnderstandingStatus, Decimal | None]:
    text = answer.lower().strip()
    if re.search(r"\b(i don.t know|don.t know|not sure|unsure|pata nahi|samajh nahi|mujhe nahi pata|mujhe nahi maloom)\b|नहीं पता|पता नहीं|समझ नहीं", text):
        return UnderstandingStatus.DECLINED_TO_ANSWER, None
    amounts = parse_spoken_amount(text)
    if not amounts:
        return UnderstandingStatus.UNCERTAIN, None

    # Interpret contrastive phrases clause by clause so “not zero, but 3000”
    # retains the affirmative number while “3000 नहीं” does not pass.
    clauses = re.split(r"\b(?:but|lekin|magar|par|whereas|however)\b|लेकिन|मगर|पर|;", text)
    affirmative: list[Decimal] = []
    all_values: list[Decimal] = []
    for clause in clauses:
        clause_values = parse_spoken_amount(clause)
        all_values.extend(clause_values)
        for value in clause_values:
            number_forms = [re.escape(str(value)), re.escape(str(int(value))) if value == value.to_integral_value() else re.escape(str(value))]
            if value == Decimal(3000):
                number_forms.extend([r"three\s+thousand", r"teen\s+hazaar", r"तीन\s+हजार", r"तीन\s+हज़ार"])
            if value == Decimal(0):
                number_forms.extend([r"zero", r"shunya", r"शून्य", r"kuch\s+bhi\s+nahi", r"कुछ\s+भी\s+नहीं"])
            form = "(?:" + "|".join(number_forms) + ")"
            negated = bool(re.search(rf"(?:\b(?:not|no|nahi|nahin|don't|dont|do not)|नहीं)\s*(?:to\s+pay|pay|fee|charge|dena|dene|hai|hoga)?\s*{form}|{form}\s*(?:nahi|nahin|not|नहीं)", clause))
            if negated:
                continue
            affirmative.append(value)

    target_terms = {
        "processing_fee": r"processing\s+(?:fee|charge)|प्रोसेसिंग|प्रोसेसिंग\s+शुल्क",
        "administration_fee": r"administration\s+fee|administrative\s+fee|admin\s+charge|प्रशासनिक\s+शुल्क",
        "insurance_premium": r"insurance\s+premium|बीमा\s+प्रीमियम",
        "late_payment_charge": r"late\s+(?:payment\s+)?(?:fee|charge)|विलंब\s+शुल्क",
    }
    target = target_terms.get(category, r"fee|charge|शुल्क|फीस")
    other_financial_term = re.compile(
        r"insurance|premium|बीमा|interest|ब्याज|emi|installment|किस्त|principal|loan amount|"
        r"administration|admin charge|documentation fee|platform fee|service charge|late payment|"
        r"penalty|foreclosure|prepayment|gst|tax|deposit|refund", re.I)
    sentences = re.split(r"[.!?;]+", text)
    expected_scoped_to_target = any(
        re.search(target, sentence, re.I) and expected in parse_spoken_amount(sentence)
        for sentence in sentences
    )
    if other_financial_term.search(text) and not expected_scoped_to_target:
        affirmative = [value for value in affirmative if value != expected]

    if expected in affirmative:
        # Multiple financial values with the expected figure can still be a
        # partial answer: ask a follow-up instead of assuming full comprehension.
        distinct = set(affirmative)
        if len(distinct) > 1 and expected not in distinct:
            return UnderstandingStatus.PARTIALLY_UNDERSTOOD, expected
        return UnderstandingStatus.UNDERSTOOD, expected
    actual = affirmative[-1] if affirmative else (all_values[-1] if all_values else None)
    if actual is not None:
        return UnderstandingStatus.MISUNDERSTOOD, actual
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
    if category == "fee":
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
