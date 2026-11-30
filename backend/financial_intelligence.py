"""Conservative local financial-language normalization primitives.

This module parses candidate mentions; it does not establish contractual truth.
Every result retains its source span and speaker, and unsupported quantities
remain ``None`` instead of being guessed.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum


class Concept(str, Enum):
    SANCTIONED_AMOUNT = "sanctioned_amount"
    PRINCIPAL = "principal"
    DISBURSED_AMOUNT = "disbursed_amount"
    NET_DISBURSEMENT = "net_disbursement"
    PROCESSING_FEE = "processing_fee"
    DOCUMENTATION_FEE = "documentation_fee"
    ADMINISTRATION_FEE = "administration_fee"
    PLATFORM_FEE = "platform_fee"
    SERVICE_CHARGE = "service_charge"
    TRANSACTION_FEE = "transaction_fee"
    INSURANCE_PREMIUM = "insurance_premium"
    INSURANCE_OBLIGATION = "insurance_obligation"
    INTEREST_RATE = "interest_rate"
    APR = "apr"
    EMI = "emi"
    REPAYMENT_DURATION = "repayment_duration"
    LATE_PAYMENT_CHARGE = "late_payment_charge"
    FORECLOSURE_CHARGE = "foreclosure_charge"
    PREPAYMENT_CHARGE = "prepayment_charge"
    PENALTY = "penalty"
    TAX = "tax"
    REFUND = "refund"
    SECURITY_DEPOSIT = "security_deposit"
    COLLATERAL = "collateral"
    GUARANTOR = "guarantor"


CHARGE_CONCEPTS = frozenset({
    Concept.PROCESSING_FEE, Concept.DOCUMENTATION_FEE, Concept.ADMINISTRATION_FEE,
    Concept.PLATFORM_FEE, Concept.SERVICE_CHARGE, Concept.TRANSACTION_FEE, Concept.INSURANCE_PREMIUM,
    Concept.LATE_PAYMENT_CHARGE, Concept.FORECLOSURE_CHARGE, Concept.PREPAYMENT_CHARGE,
    Concept.PENALTY, Concept.TAX, Concept.SECURITY_DEPOSIT,
})


@dataclass(frozen=True)
class ParsedQuantity:
    value: Decimal
    unit: str
    raw: str


@dataclass(frozen=True)
class FinancialMention:
    concept: Concept
    raw_text: str
    start: int
    end: int
    source: str
    speaker: str
    value: Decimal | None = None
    unit: str | None = None
    obligation: str = "unknown"  # mandatory, optional, absent, unknown
    base_obligation: str = "unknown"
    negated: bool = False
    condition: str | None = None
    timing: str | None = None
    collection_method: str | None = None
    certainty: str = "candidate"  # explicit, contextual, insufficient
    rejected_value: Decimal | None = None


@dataclass(frozen=True)
class SpeechAmbiguity:
    """A consequential ASR-like ambiguity that must remain a suggestion."""

    kind: str
    raw_text: str
    start: int
    end: int
    candidate_text: str | None = None
    candidate_value: Decimal | None = None
    unit: str = "INR"
    concept: Concept | None = None
    reason: str = ""


# Common cardinal words in English, Romanized Hindi, and Devanagari Hindi.
_SMALL = {
    "zero": 0, "shunya": 0, "शून्य": 0,
    "one": 1, "ek": 1, "एक": 1, "aik": 1,
    "two": 2, "do": 2, "दो": 2,
    "three": 3, "teen": 3, "तीन": 3,
    "four": 4, "char": 4, "चार": 4,
    "five": 5, "paanch": 5, "panch": 5, "पांच": 5, "पाँच": 5,
    "six": 6, "chhe": 6, "छह": 6,
    "seven": 7, "saat": 7, "सात": 7,
    "eight": 8, "aath": 8, "आठ": 8,
    "nine": 9, "nau": 9, "नौ": 9,
    "ten": 10, "das": 10, "दस": 10,
    "eleven": 11, "gyarah": 11, "ग्यारह": 11,
    "twelve": 12, "barah": 12, "baarah": 12, "बारह": 12,
    "thirteen": 13, "terah": 13, "तेरह": 13,
    "fourteen": 14, "chaudah": 14, "चौदह": 14,
    "fifteen": 15, "pandra": 15, "pandrah": 15, "पंद्रह": 15,
    "sixteen": 16, "solah": 16, "सोलह": 16,
    "seventeen": 17, "satrah": 17, "सत्रह": 17,
    "eighteen": 18, "atharah": 18, "अठारह": 18,
    "nineteen": 19, "unnees": 19, "उन्नीस": 19,
    "twenty": 20, "bees": 20, "बीस": 20,
    "thirty": 30, "tees": 30, "तीस": 30,
    "forty": 40, "chalees": 40, "चालीस": 40,
    "fifty": 50, "pachaas": 50, "पचास": 50,
    "sixty": 60, "saath": 60, "साठ": 60,
    "seventy": 70, "sattar": 70, "सत्तर": 70,
    "eighty": 80, "assi": 80, "अस्सी": 80,
    "ninety": 90, "nabbe": 90, "नब्बे": 90,
    "hundred": 100, "sau": 100, "सौ": 100,
}
# Frequently used Hindi numbers 21–99 which are not regular compounds.
_SMALL.update({
    "ikkees": 21, "इक्कीस": 21, "bais": 22, "बाईस": 22,
    "teis": 23, "तेईस": 23, "chaubees": 24, "चौबीस": 24,
    "pachis": 25, "पच्चीस": 25, "chhabbees": 26, "छब्बीस": 26,
    "sattais": 27, "सत्ताईस": 27, "athais": 28, "अट्ठाईस": 28,
    "untees": 29, "उनतीस": 29, "iktees": 31, "इकतीस": 31,
    "battees": 32, "बत्तीस": 32, "taintees": 33, "तैंतीस": 33,
    "chautees": 34, "चौंतीस": 34, "paintees": 35, "पैंतीस": 35,
    "chhattis": 36, "छत्तीस": 36, "saintis": 37, "सैंतीस": 37,
    "adtees": 38, "अड़तीस": 38, "untalees": 39, "उनतालीस": 39,
    "iktaalees": 41, "इकतालीस": 41, "bayalees": 42, "बयालीस": 42,
    "tiralees": 43, "तैंतालीस": 43, "chauvalis": 44, "चौवालीस": 44,
    "paitalees": 45, "पैंतालीस": 45, "chiyalees": 46, "छियालीस": 46,
    "saintalees": 47, "सैंतालीस": 47, "artalees": 48, "अड़तालीस": 48,
    "unchaas": 49, "उनचास": 49, "ikyavan": 51, "इक्यावन": 51,
    "bavan": 52, "बावन": 52, "tirpan": 53, "तिरपन": 53,
    "chauvan": 54, "चौवन": 54, "pachpan": 55, "पचपन": 55,
    "chhappan": 56, "छप्पन": 56, "sattavan": 57, "सत्तावन": 57,
    "athavan": 58, "अट्ठावन": 58, "unsath": 59, "उनसठ": 59,
    "iksath": 61, "इकसठ": 61, "basath": 62, "बासठ": 62,
    "tresath": 63, "तिरसठ": 63, "chaunsath": 64, "चौंसठ": 64,
    "painsath": 65, "पैंसठ": 65, "chhiyasath": 66, "छियासठ": 66,
    "sadsath": 67, "सड़सठ": 67, "adsath": 68, "अड़सठ": 68,
    "unhattar": 69, "उनहत्तर": 69, "ikahattar": 71, "इकहत्तर": 71,
    "bahattar": 72, "बहत्तर": 72, "tihattar": 73, "तिहत्तर": 73,
    "chauhattar": 74, "चौहत्तर": 74, "pachattar": 75, "पचहत्तर": 75,
    "chhihattar": 76, "छिहत्तर": 76, "satahattar": 77, "सतहत्तर": 77,
    "athahattar": 78, "अठहत्तर": 78, "unasi": 79, "उन्नासी": 79,
    "ikasi": 81, "इक्यासी": 81, "biyasi": 82, "बयासी": 82,
    "tirasi": 83, "तिरासी": 83, "chaurasi": 84, "चौरासी": 84,
    "pachasi": 85, "पचासी": 85, "chhiyasi": 86, "छियासी": 86,
    "sattasi": 87, "सत्तासी": 87, "athasi": 88, "अट्ठासी": 88,
    "navasi": 89, "नवासी": 89, "ikyanave": 91, "इक्यानवे": 91,
    "baanave": 92, "बानवे": 92, "tiranave": 93, "तिरानवे": 93,
    "chauranave": 94, "चौरानवे": 94, "pachanave": 95, "पचानवे": 95,
    "chhiyanave": 96, "छियानवे": 96, "sattanave": 97, "सत्तानवे": 97,
    "atthanave": 98, "अट्ठानवे": 98, "ninyanave": 99, "निन्यानवे": 99,
})
_SCALES = {
    "hundred": 100, "sau": 100, "सौ": 100,
    "thousand": 1000, "thousands": 1000, "hazar": 1000, "hazaar": 1000,
    "हजार": 1000, "हज़ार": 1000,
    "lakh": 100_000, "lac": 100_000, "लाख": 100_000,
    "crore": 10_000_000, "करोड़": 10_000_000, "करोड": 10_000_000,
}
_FRACTIONS = {
    "dedh": Decimal("1.5"), "derh": Decimal("1.5"), "डेढ़": Decimal("1.5"),
    "dhai": Decimal("2.5"), "ढाई": Decimal("2.5"),
    "sava": Decimal("0.25"), "savaa": Decimal("0.25"), "sawa": Decimal("0.25"), "सवा": Decimal("0.25"),
    "saade": Decimal("0.5"), "sade": Decimal("0.5"), "साढ़े": Decimal("0.5"), "साढे": Decimal("0.5"),
    "paune": Decimal("-0.25"), "pauna": Decimal("-0.25"), "पौने": Decimal("-0.25"),
}
_WORD_CHARS = r"\w\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962-\u0963"
_TOKEN_RE = re.compile(rf"[{_WORD_CHARS}]+(?:[.,][{_WORD_CHARS}]+)*", re.UNICODE)


def _ascii_digits(text: str) -> str:
    chars = []
    for char in text:
        try:
            chars.append(str(unicodedata.digit(char)))
        except (TypeError, ValueError):
            chars.append(char)
    return "".join(chars)


def _parse_words(tokens: list[str], start: int = 0) -> tuple[Decimal, int] | None:
    if start >= len(tokens):
        return None
    first = tokens[start].casefold()
    if first in _FRACTIONS:
        offset = start + 1
        if first in {"dedh", "derh", "डेढ़", "dhai", "ढाई"}:
            value = _FRACTIONS[first]
            if offset < len(tokens) and tokens[offset] in _SCALES:
                return value * _SCALES[tokens[offset]], 2
            return value, 1
        if offset >= len(tokens):
            return None
        target = tokens[offset].casefold()
        if target in _SMALL:
            value = Decimal(_SMALL[target]) + _FRACTIONS[first]
            consumed = 2
            if start + 2 < len(tokens) and tokens[start + 2].casefold() in _SCALES:
                value *= _SCALES[tokens[start + 2].casefold()]
                consumed = 3
            return value, consumed
        if target in _SCALES:
            return (Decimal(1) + _FRACTIONS[first]) * _SCALES[target], 2
        return None

    total = Decimal(0)
    current = Decimal(0)
    consumed = 0
    saw_number = False
    idx = start
    limit = min(len(tokens), start + 10)
    while idx < limit:
        word = tokens[idx].casefold()
        if word in {"and", "aur"}:
            if not saw_number:
                break
            if (idx + 2 < limit and tokens[idx + 1].casefold() == "a"
                    and tokens[idx + 2].casefold() == "half"):
                current += Decimal("0.5")
                consumed += 3
                idx += 3
                continue
            if idx + 1 < limit and tokens[idx + 1].casefold() == "half":
                current += Decimal("0.5")
                consumed += 2
                idx += 2
                continue
            consumed += 1
            idx += 1
            continue
        if word in _SMALL:
            number = Decimal(_SMALL[word])
            # Adjacent tens + unit: "twenty five" -> 25.
            if current >= 20 and current % 10 == 0 and 0 < number < 10:
                current += number
            elif number == 100:
                current = max(current, Decimal(1)) * number
            elif number < 1000:
                current += number
            saw_number = True
            consumed += 1
            idx += 1
            continue
        if word in _SCALES:
            scale = Decimal(_SCALES[word])
            if scale == 100:
                current = max(current, Decimal(1)) * scale
            else:
                total += max(current, Decimal(1)) * scale
                current = Decimal(0)
            saw_number = True
            consumed += 1
            idx += 1
            continue
        break
    if saw_number:
        return total + current, consumed
    return None


def normalize_number(text: str) -> Decimal | None:
    """Parse a supported standalone number phrase exactly, else abstain."""
    raw = unicodedata.normalize("NFC", _ascii_digits(text)).strip().casefold().rstrip(".!?।॥").rstrip()
    raw = re.sub(r"/-$", "", raw).strip()
    raw = re.sub(r"\s*(?:\bonly\b|मात्र|केवल)\s*$", "", raw)
    raw = re.sub(r"^(?:inr|rs\.?|rupees?|rupe\b|rupaye?|₹|रुपये?|रु\.?|रूपये?)\s*", "", raw)
    raw = re.sub(r"\s*(?:inr|rs\.?|rupees?|\brupe|rupaye?|₹|रुपये?|रु\.?|रूपये?)$", "", raw)
    raw = re.sub(r"\s*(?:\bonly\b|मात्र|केवल)\s*$", "", raw)
    raw = re.sub(r"/-$", "", raw).strip()
    raw = raw.replace("₹", "").strip()
    raw = re.sub(r"\s+", " ", raw)
    if not raw:
        return None
    digits = re.fullmatch(r"([+-]?(?:\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*([\w\u0900-\u097f]*)", raw)
    if digits:
        try:
            number = Decimal(digits.group(1).replace(",", ""))
        except InvalidOperation:
            return None
        scale = digits.group(2).casefold()
        if scale in {"lakh", "lac", "लाख"}:
            number *= 100_000
        elif scale in {"crore", "करोड़", "करोड"}:
            number *= 10_000_000
        elif scale in {"thousand", "hazaar", "hazar", "हजार", "हज़ार"}:
            number *= 1000
        elif scale:
            return None
        return number
    tokens = [m.group(0).casefold() for m in _TOKEN_RE.finditer(raw)]
    parsed = _parse_words(tokens)
    if parsed is None or parsed[1] != len(tokens):
        return None
    return parsed[0]


def normalize_money(text: str) -> ParsedQuantity | None:
    """Normalize a complete money phrase, retaining INR and using exact Decimal."""
    value = normalize_number(text)
    if value is None:
        return None
    if not re.search(r"₹|\binr\b|\brs\.?\b|\brupees?\b|रुपय|\b रुपये?\b", text.casefold()):
        # Number phrases such as “teen hazaar” are useful as a candidate amount
        # only when the caller supplies a financial concept/context.
        pass
    return ParsedQuantity(value=value, unit="INR", raw=text)


_PERCENT_MARKER = re.compile(r"%|\bpercent(?:age)?\b|\bper\s+cent\b|प्रतिशत|फीसदी", re.I)
_SPOKEN_DECIMAL = re.compile(r"\b(?:point|decimal|dashamlav)\b|दशमलव", re.I)


def _parse_percentage_value(phrase: str) -> Decimal | None:
    decimal = re.fullmatch(r"(.+?)\s+(?:point|decimal|dashamlav|दशमलव)\s+(.+)", phrase, re.I)
    if decimal:
        whole = normalize_number(decimal[1])
        fraction = [normalize_number(token) for token in decimal[2].split()]
        if whole is None or whole != whole.to_integral_value() or not all(
            digit is not None and digit == digit.to_integral_value() and 0 <= digit <= 9 for digit in fraction
        ):
            return None
        sign = "-" if whole.is_signed() else ""
        return Decimal(f"{sign}{abs(int(whole))}.{''.join(str(int(digit)) for digit in fraction)}")
    return normalize_number(phrase)


def normalize_percentage(text: str) -> ParsedQuantity | None:
    for marker in _PERCENT_MARKER.finditer(text):
        prefix = text[max(0, marker.start() - 56):marker.start()]
        tokens = list(_TOKEN_RE.finditer(prefix))
        if not tokens or prefix[tokens[-1].end():].strip():
            continue
        decimal = _SPOKEN_DECIMAL.search(prefix)
        for first in tokens[-8:]:
            start = first.start()
            if decimal and start >= decimal.start():
                break
            if start and prefix[start - 1] in "+-":
                start -= 1
            phrase = prefix[start:].strip()
            value = _parse_percentage_value(phrase)
            if value is not None:
                return ParsedQuantity(value, "percent", f"{phrase} {marker[0]}")
    return None


_DURATION_UNITS = {
    "year": ("month", Decimal(12)), "years": ("month", Decimal(12)), "yr": ("month", Decimal(12)), "yrs": ("month", Decimal(12)),
    "saal": ("month", Decimal(12)), "साल": ("month", Decimal(12)), "वर्ष": ("month", Decimal(12)),
    "month": ("month", Decimal(1)), "months": ("month", Decimal(1)), "mahina": ("month", Decimal(1)), "mahine": ("month", Decimal(1)), "महीना": ("month", Decimal(1)), "महीने": ("month", Decimal(1)), "माह": ("month", Decimal(1)),
    "week": ("day", Decimal(7)), "weeks": ("day", Decimal(7)), "hafta": ("day", Decimal(7)), "hafte": ("day", Decimal(7)), "हफ्ता": ("day", Decimal(7)), "हफ्ते": ("day", Decimal(7)),
    "day": ("day", Decimal(1)), "days": ("day", Decimal(1)), "din": ("day", Decimal(1)), "दिन": ("day", Decimal(1)),
}


def normalize_duration(text: str) -> ParsedQuantity | None:
    tokens = [m.group(0).casefold() for m in _TOKEN_RE.finditer(_ascii_digits(text))]
    for i, token in enumerate(tokens):
        parsed = _parse_words(tokens, i)
        if parsed:
            value, used = parsed
            unit_index = i + used
            if unit_index < len(tokens) and tokens[unit_index] in _DURATION_UNITS:
                unit, multiplier = _DURATION_UNITS[tokens[unit_index]]
                raw = " ".join(tokens[i:unit_index + 1])
                return ParsedQuantity(value * multiplier, unit, raw)
        try:
            number = Decimal(token.replace(",", ""))
        except InvalidOperation:
            continue
        if i + 1 < len(tokens) and tokens[i + 1] in _DURATION_UNITS:
            unit, multiplier = _DURATION_UNITS[tokens[i + 1]]
            return ParsedQuantity(number * multiplier, unit, " ".join(tokens[i:i + 2]))
    return None


_GENERIC_LOANS = ("loan", "लोन", "ऋण", "कर्ज", "कर्ज़", "क़र्ज़")
_GENERIC_INTEREST = ("interest", "ब्याज", "byaj")
_ONTOLOGY: dict[Concept, tuple[str, ...]] = {
    Concept.SANCTIONED_AMOUNT: ("sanctioned amount", "approved loan amount", "स्वीकृत राशि", "मंजूर राशि"),
    Concept.PRINCIPAL: ("loan principal", "principal amount", "loan amount", "principal", "मूलधन", "लोन की मूल राशि", "लोन की राशि", "लोन राशि", "ऋण राशि", *_GENERIC_LOANS),
    Concept.DISBURSED_AMOUNT: ("disbursed amount", "amount disbursed", "वितरित राशि", "जारी राशि"),
    Concept.NET_DISBURSEMENT: ("net disbursement", "net amount received", "amount credited", "खाते में मिलने वाली राशि", "हाथ में मिलने वाली राशि"),
    Concept.PROCESSING_FEE: ("processing fee", "processing fees", "processing charge", "processing charges", "processing cost", "processing costs", "प्रोसेसिंग फीस", "प्रोसेसिंग फ़ीस", "प्रोसेसिंग फी", "processing shulk", "प्रोसेसिंग शुल्क", "processing"),
    Concept.DOCUMENTATION_FEE: ("documentation fee", "documentation charge", "दस्तावेज़ शुल्क", "दस्तावेज शुल्क"),
    Concept.ADMINISTRATION_FEE: ("administration fee", "administration charge", "administrative fee", "administrative charge", "admin fee", "admin charge", "प्रशासनिक शुल्क"),
    Concept.PLATFORM_FEE: ("platform fee", "platform charge", "प्लेटफॉर्म फीस"),
    Concept.SERVICE_CHARGE: ("service charge", "service fee", "सेवा शुल्क"),
    Concept.TRANSACTION_FEE: ("transaction fee", "transaction fees", "transaction charge", "transaction charges", "लेनदेन शुल्क", "ट्रांजैक्शन फीस", "ट्रांजैक्शन शुल्क"),
    Concept.INSURANCE_PREMIUM: ("insurance premium", "premium amount", "बीमा प्रीमियम", "bima premium"),
    Concept.INSURANCE_OBLIGATION: ("credit life insurance", "loan insurance", "insurance", "बीमा", "bima"),
    Concept.APR: ("annual percentage rate", "apr", "एपीआर"),
    Concept.INTEREST_RATE: ("interest rate", "annual rate", "nominal rate", "ब्याज दर", "byaj dar", *_GENERIC_INTEREST),
    Concept.EMI: ("equated monthly installment", "monthly installment", "emi", "मासिक किस्त", "किस्त", "kist"),
    Concept.REPAYMENT_DURATION: ("repayment duration", "loan tenure", "repayment period", "tenure", "अवधि", "अवधि", "loan term"),
    Concept.LATE_PAYMENT_CHARGE: ("late payment charge", "late fee", "overdue charge", "विलंब शुल्क", "देरी का शुल्क"),
    Concept.FORECLOSURE_CHARGE: ("foreclosure charge", "foreclosure fee", "फोरक्लोज़र शुल्क"),
    Concept.PREPAYMENT_CHARGE: ("prepayment charge", "prepayment fee", "पूर्व भुगतान शुल्क"),
    Concept.PENALTY: ("penalty", "penal charge", "जुर्माना", "दंड"),
    Concept.TAX: ("gst", "tax", "जीएसटी", "टैक्स", "कर की राशि", "कर राशि", "कुल कर", "देय कर"),
    Concept.REFUND: ("refund", "refundable", "वापसी", "रिफंड"),
    Concept.SECURITY_DEPOSIT: ("security deposit", "deposit", "सिक्योरिटी डिपॉजिट", "जमा राशि"),
    Concept.COLLATERAL: ("collateral", "security for the loan", "गिरवी", "संपार्श्विक"),
    Concept.GUARANTOR: ("guarantor", "co-signer", "जमानतदार", "गारंटर"),
}


def _term_pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![{_WORD_CHARS}]){escaped}(?![{_WORD_CHARS}])", re.I | re.UNICODE)


def detect_concepts(text: str) -> list[tuple[Concept, int, int, str]]:
    """Return longest-first concept spans; overlapping generic aliases are suppressed."""
    found: list[tuple[Concept, int, int, str]] = []
    spans: list[tuple[int, int]] = []
    aliases = sorted(((alias, concept) for concept, terms in _ONTOLOGY.items() for alias in terms), key=lambda row: len(row[0]), reverse=True)
    for alias, concept in aliases:
        for match in _term_pattern(alias).finditer(text):
            if any(match.start() < end and start < match.end() for start, end in spans):
                continue
            found.append((concept, match.start(), match.end(), match.group(0)))
            spans.append((match.start(), match.end()))
    return sorted(found, key=lambda row: row[1])


# Hindi/Hinglish “par” can introduce contrast or follow a noun as a postposition.
_POSTPOSITION_HEADS = (*_GENERIC_LOANS, "समय", "samay", "time", "वक़्त", "वक्त", "waqt")
_AFTER_POSTPOSITION_HEAD = "".join(rf"(?<!{re.escape(word)})" for word in _POSTPOSITION_HEADS)
_CLAUSE_SPLIT = re.compile(
    rf"\s+(?:but|however|whereas|lekin|magar|लेकिन|मगर)\s+|"
    rf"(?<!\s){_AFTER_POSTPOSITION_HEAD}\s+(?:par|पर)\s+|[।]+", re.I
)
_LATER_FEE_AMOUNT = re.compile(
    r"\bno\s+upfront\s+processing\s+fee\b.{0,50}\bbut\b\s*"
    r"(?:₹|INR\b|Rs\.?\b)?\s*\d[\d,]*(?:\.\d+)?\s*"
    r"(?:rupees?|INR\b|Rs\.?\b)?[\s\S]{0,40}\bdeduct(?:ed|ion)\s+later\b", re.I)
_CONDITION = re.compile(
    r"\b(?:subject to|conditional(?:ly)?|provided that|only if|unless|if|upon|except|"
    r"for (?:certain|selected|eligible|qualifying)|(?<=waived )for|"
    r"may (?:be )?waiv(?:e|ed)|eligible borrowers|jab|agar|shart|keval|sirf)\b|"
    r"(?:यदि|अगर|शर्त|जब तक|केवल|सिवाय)", re.I)
_TERM_BREAK = re.compile(r"\b(?:and|aur|or|plus|lekin|whereas)\b|(?<!\S)(?:और|या)(?!\S)|,(?!\d{2,3}(?:,|\b))|;", re.I)
_CORRECTION = re.compile(
    r"^\s*(?:(?:nahi|nahin|no|नहीं)[\s,]+)?(?P<old>[\s\S]+?)"
    r"(?:\s+(?:nahi|nahin|not|नहीं)\s*[,;]?\s*|\s*[,;]\s*(?:no\s*[,;]\s*)?(?:it is|it's|actually)\s+)"
    r"(?P<new>[\s\S]+)", re.I)
_SPEECH_TERM_BREAK = re.compile(rf"{_TERM_BREAK.pattern}|{_CLAUSE_SPLIT.pattern}|[?!]|\.(?=\s|$)", re.I)


def _speaker(clause: str, default_speaker: str) -> str:
    if re.search(r"\b(?:agreement|document|contract|paper|kfs|written terms?)\s+(?:says?|states?|shows?)\b|(?:समझौते|दस्तावेज|कागज़|लिखित में)\s*(?:लिखा|कहता|के अनुसार)", clause, re.I):
        return "document"
    if re.search(r"\b(?:agent|lender|bank|representative)\s+(?:said|told|promised|mentioned)\b|\b(?:agent|lender)\s+ne\s+(?:bola|bataya|kaha)\b|(?:एजेंट|बैंक वाले)\s+ने\s+(?:कहा|बोला|बताया)", clause, re.I):
        return "reported_agent"
    if re.search(r"\b(?:i was told|they told me|agent said|lender said)\b", clause, re.I):
        return "reported_agent"
    return default_speaker


def _condition(clause: str) -> str | None:
    match = _CONDITION.search(clause)
    if not match:
        return None
    return clause[match.start():].strip() or clause.strip()


def _quantity_for(concept: Concept, text: str) -> ParsedQuantity | None:
    if concept in {Concept.INTEREST_RATE, Concept.APR}:
        return normalize_percentage(text)
    if concept == Concept.REPAYMENT_DURATION:
        return normalize_duration(text)
    value = normalize_number(text)
    return ParsedQuantity(value, "INR", text) if value is not None else None


def detect_speech_ambiguities(text: str) -> list[SpeechAmbiguity]:
    """Find narrow, high-impact money-context ambiguities without rewriting text.

    `lock` is only proposed as `lakh` when a currency marker follows. Legitimate
    lock-in terminology is therefore preserved as-is.
    """
    results: list[SpeechAmbiguity] = []
    currency_after = re.compile(r"^\s*(?:rupees?|rupaye|rupay|rupee|INR\b|Rs\.?\b|₹|रुपये|रुपए|रु\b)", re.I)
    token_re = re.compile(r"[\w\u0900-\u097f]+", re.UNICODE)
    for match in re.finditer(r"\block\b", text, re.I):
        after = text[match.end():match.end() + 36]
        currency = currency_after.search(after)
        if not currency:
            continue
        before = text[max(0, match.start() - 48):match.start()]
        tokens = list(token_re.finditer(before))
        amount_phrase = None
        amount_value = None
        span_start = match.start()
        for count in range(min(5, len(tokens)), 0, -1):
            phrase = " ".join(token[0] for token in tokens[-count:])
            value = normalize_number(phrase)
            if value is not None:
                amount_phrase, amount_value = phrase, value
                span_start = match.start() - len(before) + tokens[-count].start()
                break
        candidate_text = f"{amount_phrase} lakh rupees" if amount_phrase else None
        candidate_value = (amount_value * _SCALES["lakh"]
                           if amount_value is not None and amount_value < 1000 else None)
        raw_end = match.end() + currency.end()
        local = (_SPEECH_TERM_BREAK.split(text[:span_start])[-1] + text[span_start:raw_end]
                 + _SPEECH_TERM_BREAK.split(text[raw_end:], maxsplit=1)[0])
        concepts = {concept for concept, start, end, term in detect_concepts(local)
                    if not _is_referential_term(local, start, end, term)}
        # Keep the existing unlabeled loan read-back for a clearly reported amount.
        if not concepts and _speaker(local, "citizen_reported") == "reported_agent":
            concepts.add(Concept.PRINCIPAL)
        results.append(SpeechAmbiguity(
            kind="currency_lakh_lock_confusion",
            raw_text=text[span_start:raw_end], start=span_start, end=raw_end,
            candidate_text=candidate_text, candidate_value=candidate_value,
            reason="The recognized word 'lock' is unusual beside a currency marker; 'lakh' may be intended.",
            concept=next(iter(concepts)) if len(concepts) == 1 else None,
        ))
    # General Indian-English scale homophone check: a small cardinal followed by
    # 'lack' in a reported loan/promise context (never hardcoding trailing words).
    for match in re.finditer(r"\black\b", text, re.I):
        before = text[max(0, match.start() - 48):match.start()]
        tokens = list(token_re.finditer(before))
        amount_phrase = None
        amount_value = None
        span_start = match.start()
        for count in range(min(4, len(tokens)), 0, -1):
            phrase = " ".join(token[0] for token in tokens[-count:])
            value = normalize_number(phrase)
            if value is not None and 0 < value < 1000:
                amount_phrase, amount_value = phrase, value
                span_start = match.start() - len(before) + tokens[-count].start()
                break
        if amount_value is None:
            continue
        after = text[match.end():match.end() + 24]
        currency = currency_after.search(after)
        raw_end = match.end() + (currency.end() if currency else 0)
        local = (_SPEECH_TERM_BREAK.split(text[:span_start])[-1] + text[span_start:raw_end]
                 + _SPEECH_TERM_BREAK.split(text[raw_end:], maxsplit=1)[0])
        concepts = {concept for concept, start, end, term in detect_concepts(local)
                    if not _is_referential_term(local, start, end, term)}
        if not concepts and _speaker(local, "citizen_reported") == "reported_agent":
            concepts.add(Concept.PRINCIPAL)
        if not concepts:
            continue
        results.append(SpeechAmbiguity(
            kind="currency_lakh_lack_confusion",
            raw_text=text[span_start:raw_end], start=span_start, end=raw_end,
            candidate_text=f"{amount_phrase} lakh rupees",
            candidate_value=amount_value * _SCALES["lakh"],
            reason="The recognized word 'lack' after a number in a loan-promise context may be 'lakh'; please confirm before recording.",
            concept=next(iter(concepts)) if len(concepts) == 1 else None,
        ))
    return results


_NUMBER_WORDS = "|".join(re.escape(word) for word in dict.fromkeys((*_SMALL, *_SCALES, *_FRACTIONS)))
_PRINCIPAL_VALUE_START = re.compile(
    rf"^\s*[:=]?\s*(?:(?:is|was|of|around|approximately|amounts?\s+to)\s+)*"
    rf"(?:₹|\d|(?:INR|Rs|{_NUMBER_WORDS})(?![{_WORD_CHARS}]))", re.I
)
_DURATION_UNIT_START = re.compile(rf"(?:{'|'.join(_DURATION_UNITS)})(?![{_WORD_CHARS}])", re.I)


_CLAUSE_NUMBER_PREFIX = re.compile(
    r"^\s*(?:"
    r"(?:clause|section|article|item|point|part|schedule|annexure?|para(?:graph)?|sub-?clause)\s+"
    r"(?:no\.?\s*)?\d+(?:\.\d+)*\s*[:.)\-]?\s*"
    r"|\(\s*(?:\d+(?:\.\d+)*|[a-z]|[ivxlcdm]+)\s*\)\s*[:.\-]?\s*"
    r"|\d+(?:\.\d+)*\s*[.)]\s+"
    r"|\d+\.\d+\.\d+\s+"
    r")",
    re.I,
)
_INLINE_CLAUSE_NUMBER_SUFFIX = re.compile(
    r"(?:^|[.!?;]\s+)(?:"
    r"(?:clause|section|article|item|point|part|schedule|annexure?|para(?:graph)?|sub-?clause)\s+"
    r"(?:no\.?\s*)?\d+(?:\.\d+)*\s*[:.)\-]?\s*"
    r"|\(\s*(?:\d+(?:\.\d+)*|[a-z]|[ivxlcdm]+)\s*\)\s*[:.\-]?\s*"
    r"|\d+(?:\.\d+)*\s*[.)]\s+"
    r")$",
    re.I,
)
_PAREN_AFTER_AMOUNT = re.compile(
    r"^\s*(?:(?:inr|rs\.?|rupees?|rupaye?|only|%|percent(?:age)?|per\s+cent)\s*)*\(\s*([^()]{1,90})\s*\)",
    re.I,
)


def _strip_clause_numbering(before: str, at_clause_start: bool, concept: Concept) -> str:
    cleaned = before
    if at_clause_start:
        while True:
            updated = _CLAUSE_NUMBER_PREFIX.sub("", cleaned, count=1)
            if updated == cleaned:
                break
            cleaned = updated
        if (concept not in {Concept.INTEREST_RATE, Concept.APR, Concept.REPAYMENT_DURATION}
                and re.fullmatch(r"\s*\d+\.\d+\s*", cleaned)):
            return ""
    return _INLINE_CLAUSE_NUMBER_SUFFIX.sub("", cleaned)


def _check_parenthetical_amount(region: str, amount: ParsedQuantity,
                                concept: Concept) -> tuple[ParsedQuantity | None, str | None]:
    for match in _quantity_matches(region, amount):
        tail = region[match.end():match.end() + 120]
        paren = _PAREN_AFTER_AMOUNT.match(tail)
        if not paren:
            continue
        inner = paren.group(1).strip()
        if not inner:
            continue
        if amount.unit == "percent":
            parsed = normalize_percentage(inner)
        elif concept == Concept.REPAYMENT_DURATION:
            parsed = normalize_duration(inner)
        else:
            val = normalize_number(inner)
            parsed = ParsedQuantity(val, "INR", inner) if val is not None else None
        if parsed is None:
            continue
        if parsed.unit == amount.unit and parsed.value == amount.value:
            return amount, None
        return None, "Conflicting written values appear in the same clause; confirm which amount applies."
    return amount, None


def _extract_quantity(clause: str, start: int, end: int, concept: Concept, *,
                      allow_before: bool = True) -> ParsedQuantity | None:
    if concept == Concept.INSURANCE_OBLIGATION:
        return None
    # Prefer immediate post-term quantity, then a short pre-term phrase. Do not
    # scan the whole utterance: unrelated amounts must not be attached by proximity.
    after = clause[end:min(len(clause), end + 55)]
    before_start = max(0, start - 36)
    before = (_strip_clause_numbering(clause[before_start:start], before_start == 0, concept)
              if allow_before else "")
    condition = _CONDITION.search(after)
    if condition:
        after = after[:condition.start()]
    reference = re.search(r"\b(?:see|refer(?:s)? to|described in|defined in|mentioned in)\b", after, re.I)
    if reference:
        after = after[:reference.start()]
    if concept == Concept.PRINCIPAL and not after.strip():
        tokens = [m.group(0) for m in _TOKEN_RE.finditer(before)]
        for count in range(min(5, len(tokens)), 0, -1):
            phrase = " ".join(tokens[-count:])
            phrase = re.sub(r"\b(?:ka|ki|ke|का|की|के)$", "", phrase, flags=re.I).strip()
            value = normalize_number(phrase)
            if value is not None:
                return ParsedQuantity(value, "INR", phrase)
    if concept == Concept.PRINCIPAL and after.strip():
        # A nearby duration (e.g. “loan has a 6 month lock-in”) is not a
        # principal amount. Only parse a post-label value when it starts like
        # an amount expression.
        if not _PRINCIPAL_VALUE_START.match(after):
            after = ""
    if concept == Concept.INTEREST_RATE or concept == Concept.APR:
        parser = normalize_percentage
    elif concept == Concept.REPAYMENT_DURATION:
        parser = normalize_duration
    else:
        parser = lambda s: (ParsedQuantity(v, "INR", s) if (v := normalize_number(s)) is not None else None)
    for region, reverse_tokens in ((after, False), (before, True)):
        # Clip at the next conjunction or financial concept to avoid borrowing a
        # nearby figure from another term.
        region = _TERM_BREAK.split(region)[-1] if reverse_tokens else _TERM_BREAK.split(region, maxsplit=1)[0]
        if concept in CHARGE_CONCEPTS and not re.search(r"₹|\b(?:inr|rs|rupees?|rupaye)\b", region, re.I):
            if percentage := normalize_percentage(region):
                return percentage
        if re.search(r"\b(?:usd|eur|gbp|dollars?|euros?|pounds?)\b|[$€£]", region, re.I):
            continue
        if concept in {Concept.INTEREST_RATE, Concept.APR}:
            if parsed := parser(region):
                return parsed
        else:
            # First try a bounded number phrase beginning at each token.
            tokens = [m for m in _TOKEN_RE.finditer(region)]
            if reverse_tokens:
                tail = len(tokens)
                while tail and tokens[tail - 1].group(0).casefold() in {"a", "an", "the", "ka", "ki", "ke", "का", "की", "के"}:
                    tail -= 1
                for first in range(max(0, tail - 5), tail):
                    candidate = region[tokens[first].start():tokens[tail - 1].end()]
                    parsed = parser(candidate)
                    if parsed:
                        return parsed
                continue
            for token in tokens:
                fragment = region[token.start():min(len(region), token.start() + 44)]
                # Candidate prefixes are tested longest-first while requiring a
                # complete parse, so unrelated tail words are naturally rejected.
                words = [m for m in _TOKEN_RE.finditer(fragment)]
                for stop in range(min(len(words), 5), 0, -1):
                    candidate = fragment[:words[stop - 1].end()]
                    parsed = parser(candidate)
                    if parsed:
                        return parsed
    return None


_MIXED_DEDUCTION = r"deduct(?:ed)?\s+(?:hog[ai]|honge)\b"
_LOCAL_DEDUCTION_ACTION = rf"(?:kateg[ai]|kat\s+ja|कटेग[ाी]|काट[ाी]|{_MIXED_DEDUCTION})"


def _is_referential_term(clause: str, start: int, end: int, alias: str) -> bool:
    prefix = clause[max(0, start - 64):start]
    suffix = clause[end:]
    return bool(
        re.search(r"\b(?:recovered|deducted)\s+from\s+(?:the\s+)?$", prefix, re.I)
        or re.match(rf"\s+(?:se|से)\s+(?:(?:nahi|nahin|नहीं)\s+)?"
                    rf"(?:{_LOCAL_DEDUCTION_ACTION}|deduct\s+(?:nahi|nahin|नहीं)\s+hog[ai])", suffix, re.I)
        or (alias.casefold() in _GENERIC_LOANS and (
            re.search(r"\b(?:interest(?: rate)?|annual(?: percentage)? rate|nominal rate|apr)\s+"
                      r"(?:on|of|for)\s+(?:(?:my|your|our|the|this|that)\s+)?$", prefix, re.I)
            or re.search(r"(?:ब्याज(?:\s+दर)?|एपीआर|\bbyaj(?:\s+dar)?)\s+"
                         r"(?:(?:मेरे|आपके|इस|उस|mere|aapke|is|us)\s+)?$", prefix, re.I)
            and re.match(rf"\s+(?:par|ki|पर|की)(?![{_WORD_CHARS}])", suffix, re.I)
        ))
        or (alias.casefold() == "loan" and (
            re.search(r"\bfinanced\s+(?:as\s+part\s+of|within|in)\s+(?:the\s+)?$", prefix, re.I)
            or re.match(r"\s+categor(?:y|ies)\b", suffix, re.I))))


_NEGATED_DEDUCTION = re.compile(
    r"\b(?:not|never|won['’]t)\s+(?:be\s+)?(?:deducted|recovered)|"
    rf"(?:\b(?:nahi|nahin)\b|नहीं)\s+{_LOCAL_DEDUCTION_ACTION}|"
    r"\bdeduct\s+(?:nahi|nahin|नहीं)\s+hog[ai]\b", re.I
)
_LOCAL_DEDUCTION = re.compile(
    r"(?:loan(?: amount)?|लोन(?: की राशि)?|ऋण(?: की राशि)?)\s+"
    rf"(?:se|से)\s+{_LOCAL_DEDUCTION_ACTION}", re.I
)
_DENIED_WAIVER = re.compile(r"\b(?:not|never|nahi|nahin)\s+(?:be\s+)?waiv(?:e|ed)\b|"
                            r"\bwaiv(?:e|ed)\s+(?:nahi|nahin)\b|waiv(?:e|ed)\s+नहीं|"
                            r"माफ़?\s+नहीं|नहीं\s+माफ", re.I)
_REJECTED_VALUE_AFTER = re.compile(
    r"^\s*(?:is\s+)?(?:not\b(?!\s+(?:including|counting|only|refundable|upfront)\b)|nahi\b|nahin\b|नहीं)", re.I
)
_REJECTED_VALUE_BEFORE = re.compile(r"(?:\b(?:not|nahi|nahin)\b|नहीं)\s*$", re.I)


def _quantity_matches(region: str, amount: ParsedQuantity):
    phrase = r"\s*".join(re.escape(token) for token in amount.raw.split())
    return re.finditer(rf"(?<![{_WORD_CHARS}]){phrase}(?![{_WORD_CHARS}])", region, re.I)


def _amount_is_rejected(region: str, amount: ParsedQuantity) -> bool:
    # Reject an amount only when negation directly modifies it. A negation
    # elsewhere in the same transcript may apply to another financial term.
    for match in _quantity_matches(region, amount):
        if (_REJECTED_VALUE_BEFORE.search(region[:match.start()])
                or _REJECTED_VALUE_AFTER.match(region[match.end():])):
            return True
    return False


_PROMISED_DISBURSEMENT_RE = re.compile(
    r"\b(?:agent|lender|bank|representative|he|she|they)\s+"
    r"(?:promised|offered|sanctioned|approved|agreed\s+to\s+(?:give|lend|provide)|"
    r"said\s+(?:i\s+(?:will|would|can)\s+get|they\s+(?:will|would)\s+(?:give|lend|offer|provide|sanction))|"
    r"told\s+me\s+i\s+(?:will|would|can)\s+get)\b"
    r"|\bi\s+was\s+(?:promised|offered|approved\s+for|sanctioned)\b"
    r"|\b(?:promised|offered)\s+me\b"
    r"|(?:agent|lender|bank(?:\s+wale)?|एजेंट|बैंक\s+वाले|उन्होंने|उसने)\s+(?:ne|ने)\s+"
    r"(?:mujhe\s+|मुझे\s+)?(?:[\s\S]{0,40})?(?:vaada|wada|वादा|dene\s+(?:ka|ko)|denge|milega|milenge|देने\s+(?:का|को)|देंगे|मिलेगा|मिलेंगे)",
    re.I,
)
_NON_PRINCIPAL_ACTION_RE = re.compile(
    r"\b(?:charge|charges|charged|charging|fee|fees|cost|deduct\w*|pay|paid|paying|repay\w*|"
    r"install?ment|emi|premium|fine|penalty|deposit|tax|gst|cut|per\s+month|monthly|every\s+month|"
    r"did\s+not|didn['’]t|never|not|no|nahi|nahin)\b|शुल्क|फीस|कटौती|कटेग|किस्त|चुकाना|जमा|नहीं",
    re.I,
)
_EXPLICIT_CURRENCY_OR_SCALE_RE = re.compile(
    r"₹|\b(?:inr|rs\.?|rupees?|rupaye?|rupay|lakh|lac|crore)\b|रुपये|रुपए|रु\.?|लाख|करोड़|करोड",
    re.I,
)


def _infer_promised_principal(clause: str, clause_start: int, text: str,
                              local_mentions: list[tuple[Concept, int, int, str]],
                              default_speaker: str) -> FinancialMention | None:
    """Infer an implicit loan principal only for affirmative lender disbursement promises
    with an explicit currency/scale amount and no competing charge/negation predicate."""
    if default_speaker == "document" or "?" in clause:
        return None
    if any(concept == Concept.PRINCIPAL for concept, _, _, _ in local_mentions):
        return None
    lead_end = local_mentions[0][1] if local_mentions else len(clause)
    lead = clause[:lead_end]
    lead_sub = _TERM_BREAK.split(lead, maxsplit=1)[0]
    if not _PROMISED_DISBURSEMENT_RE.search(lead_sub):
        return None
    if _NON_PRINCIPAL_ACTION_RE.search(lead_sub):
        return None
    if not _EXPLICIT_CURRENCY_OR_SCALE_RE.search(lead_sub):
        return None
    tokens = list(_TOKEN_RE.finditer(lead_sub))
    amount: ParsedQuantity | None = None
    span_start = span_end = 0
    for idx in range(len(tokens)):
        start_pos = tokens[idx].start()
        if start_pos > 0 and lead_sub[start_pos - 1] == "₹":
            start_pos -= 1
        for stop in range(min(len(tokens), idx + 6), idx, -1):
            candidate = lead_sub[start_pos:tokens[stop - 1].end()]
            if not _EXPLICIT_CURRENCY_OR_SCALE_RE.search(candidate):
                continue
            val = normalize_number(candidate)
            if val is not None and val > 0:
                amount = ParsedQuantity(val, "INR", candidate)
                span_start = clause_start + start_pos
                span_end = clause_start + tokens[stop - 1].end()
                break
        if amount is not None:
            break
    if amount is None or _amount_is_rejected(lead_sub, amount):
        return None
    tail = lead_sub[span_end - clause_start:].lstrip()
    if _PERCENT_MARKER.match(tail) or _DURATION_UNIT_START.match(tail):
        return None
    condition = _condition(lead_sub)
    return FinancialMention(
        concept=Concept.PRINCIPAL,
        raw_text=text[span_start:span_end],
        start=span_start,
        end=span_end,
        source=clause.strip(),
        speaker=_speaker(lead_sub, "reported_agent"),
        value=amount.value,
        unit="INR",
        obligation="unknown",
        base_obligation="unknown",
        negated=False,
        condition=condition,
        timing=None,
        collection_method=None,
        certainty="explicit",
        rejected_value=None,
    )


def interpret_financial_text(text: str, default_speaker: str = "citizen_reported") -> list[FinancialMention]:
    """Extract conservative contextual candidates from short English/Hindi/Hinglish text.

    The source string and offsets are retained. This function intentionally does
    not resolve eligibility, legal obligations, or conflicting clauses.
    """
    mentions: list[FinancialMention] = []
    offset = 0
    clauses = [text] if _LATER_FEE_AMOUNT.search(text) else _CLAUSE_SPLIT.split(text)
    last_clause_concept: Concept | None = None
    for clause in clauses:
        if not clause.strip():
            offset += len(clause)
            continue
        clause_start = text.find(clause, offset)
        if clause_start < 0:
            clause_start = offset
        offset = clause_start + len(clause)
        local_mentions = [row for row in detect_concepts(clause)
                          if not _is_referential_term(clause, row[1], row[2], row[3])]
        if not local_mentions and last_clause_concept is not None and re.search(r"\b(?:it|them)\b", clause, re.I):
            local_mentions = [(last_clause_concept, 0, 0, last_clause_concept.value)]
        inferred_principal = _infer_promised_principal(clause, clause_start, text, local_mentions, default_speaker)
        if inferred_principal is not None:
            mentions.append(inferred_principal)
        last_clause_concept = local_mentions[0][0] if len(local_mentions) == 1 else (
            Concept.PRINCIPAL if inferred_principal is not None and not local_mentions else None
        )
        speaker = _speaker(clause, default_speaker)
        previous_amount = None
        for index, (concept, local_start, local_end, raw_term) in enumerate(local_mentions):
            span_start, span_end = clause_start + local_start, clause_start + local_end
            left = local_mentions[index - 1][2] if index else 0
            right = local_mentions[index + 1][1] if index + 1 < len(local_mentions) else len(clause)
            previous_gap = clause[left:local_start]
            allow_before = index == 0 or previous_amount is None or bool(_TERM_BREAK.search(previous_gap))
            region = clause[left:right]
            before = _TERM_BREAK.split(previous_gap)[-1].casefold() if allow_before else ""
            after = clause[local_end:right].casefold()
            negated_deduction = bool(_NEGATED_DEDUCTION.search(before + " " + after))
            condition = _condition(region if len(local_mentions) == 1 else before + " " + after)
            if condition is None and re.search(r"no\s+(?:upfront|advance).*?(?:may\s+be\s+deducted\s+later|baad\s+mein\s+kat)|(?:upfront|advance).*?नहीं.*?बाद में\s+कट", region, re.I):
                condition = "No upfront collection is stated; a later deduction is possible, but the total fee amount is not stated."
            timing = None
            if re.search(r"(?:no|not|nahi|nahin|नहीं)\s+(?:an?\s+)?(?:upfront|advance)|(?:upfront|advance)\s+(?:fee\s+)?(?:नहीं|नही)", before + after, re.I):
                timing = "not_upfront"
            elif re.search(r"upfront|advance|पहले|शुरुआत में", before + after, re.I):
                timing = "upfront"
            elif not negated_deduction and (
                re.search(r"deduct(?:ed|ion)?\s+(?:from|at)|recovered\s+from\s+(?:the\s+)?(?:sanctioned|loan)|काटकर|कटौती", after, re.I)
                or _LOCAL_DEDUCTION.search(after)
            ):
                timing = "deducted_from_disbursement"
            elif re.search(r"financed\s+(?:as\s+part\s+of|within|in)\s+(?:the\s+)?loan|loan में शामिल|लोन में जोड़", before + after, re.I):
                timing = "financed_in_loan"
            elif re.search(r"refund(?:ed|able)?\s+after\s+repayment", after, re.I):
                timing = "refunded_after_repayment"
            elif re.search(r"one[- ]time|at disbursement|disbursement पर|वितरण के समय", before + after, re.I):
                timing = "at_disbursement"

            amount = _extract_quantity(region, local_start - left, local_end - left, concept,
                                       allow_before=allow_before)
            applied_correction = False
            correction = _CORRECTION.match(clause) if index == 0 and default_speaker != "document" else None
            if (correction and correction.start("new") > local_end
                    and _extract_quantity(clause[:correction.end("old")], local_start, local_end, concept)):
                replacement = _TERM_BREAK.split(correction["new"], maxsplit=1)[0]
                revised = _extract_quantity(replacement, 0, 0, concept, allow_before=False)
                # A correction supplies a value immediately after the marker.
                # "Not including 500" does not replace the original amount.
                if (revised and replacement.lstrip().casefold().startswith(revised.raw.casefold())
                        and not detect_concepts(replacement) and not _amount_is_rejected(replacement, revised)):
                    amount = revised
                    applied_correction = True
            parenthetical_conflict = None
            if amount is not None:
                amount, parenthetical_conflict = _check_parenthetical_amount(region, amount, concept)
                if parenthetical_conflict:
                    condition = parenthetical_conflict
            rejected_amount = bool(amount and not applied_correction and _amount_is_rejected(region, amount))
            rejected_value = amount.value if amount and rejected_amount else None
            if rejected_amount:
                amount = None
            if amount and amount.unit == "INR":
                tails = (region[match.end():].lstrip() for match in _quantity_matches(region, amount))
                if any(_PERCENT_MARKER.match(tail) or (concept == Concept.PRINCIPAL and _DURATION_UNIT_START.match(tail))
                       for tail in tails):
                    amount = None
            previous_amount = amount
            if concept == Concept.PRINCIPAL and raw_term.casefold() in _GENERIC_LOANS and amount is None:
                # “Loan” alone names the product, not the principal amount.
                continue
            if concept == Concept.INTEREST_RATE and raw_term.casefold() in _GENERIC_INTEREST and amount is None:
                continue
            contextual = before + " " + after
            # Bare 'processing' only maps to PROCESSING_FEE when paired with a charge/payment/waiver cue.
            if concept == Concept.PROCESSING_FEE and raw_term.casefold() == "processing" and amount is None:
                if not re.search(r"\b(?:charge|fee|cost|pay|free|waiv\w*|deduct\w*|nothing|anything|zero|nil)\b|शुल्क|फीस|मुफ्त|माफ|कटेग", contextual, re.I):
                    continue
            value = amount.value if amount else None
            unit = amount.unit if amount else ("percent" if concept in {Concept.INTEREST_RATE, Concept.APR} else "month" if concept == Concept.REPAYMENT_DURATION else None)

            obligation = "unknown"
            negated = rejected_amount
            is_insurance = concept in {Concept.INSURANCE_OBLIGATION, Concept.INSURANCE_PREMIUM}
            if is_insurance:
                optional = bool(re.search(
                    r"\boptional\b|\bvoluntar(?:y|ily)\b|\b(?:can|may|free\s+to|allowed\s+to)\s+(?:decline|opt\s+out|refuse|skip|say\s+no)\b|वैकल्पिक|marzi|choice|इच्छा से|मर्ज़ी|मर्जी",
                    contextual, re.I))
                mandatory = bool(re.search(r"\b(?:mandatory|required|compulsory|obligatory|zaroori|jaroori)\b|अनिवार्य|जरूरी|ज़रूरी|मजबूरी", contextual, re.I))
                not_optional = bool(re.search(r"(?:not|n['’]t)\s+optional|optional\s+(?:nahi|nahin)|वैकल्पिक\s+नहीं", contextual, re.I))
                not_required = bool(re.search(
                    r"(?:not|n['’]t)\s+(?:be\s+)?(?:required|mandatory|compulsory|obligatory|necessary)|"
                    r"\b(?:required|mandatory|compulsory|zaroori|jaroori)\s+(?:nahi|nahin|नहीं)|(?:ज़रूरी|जरूरी|अनिवार्य)\s+नहीं",
                    contextual, re.I))
                mandatory_positive = mandatory and not not_required
                optional_positive = optional and not not_optional
                if mandatory_positive and optional_positive and not (condition and re.search(r"except|unless|only if|जब तक|सिवाय", condition, re.I)):
                    obligation = "conflicting"
                elif not_optional:
                    obligation, negated = "mandatory", True
                elif not_required and not optional_positive:
                    obligation, negated = "optional", True
                elif not_required and optional_positive:
                    obligation = "optional"
                elif mandatory_positive:
                    obligation = "mandatory"
                elif optional_positive:
                    obligation = "optional"
                if concept == Concept.INSURANCE_OBLIGATION and obligation == "unknown" and re.search(r"(?:not|n['’]t)\s+mandatory|mandatory\s+nahi|अनिवार्य\s+नहीं", contextual, re.I):
                    obligation, negated = "optional", True

            is_charge = concept in CHARGE_CONCEPTS
            negated_free = bool(re.search(r"\b(?:not|never|no|nahi|nahin|n['’]t)\s+free\b|free\s+(?:nahi|nahin|नहीं)|मुफ्त\s+नहीं", contextual, re.I))
            free_waiver = (not negated_free) and bool(re.search(r"\bfree\b|मुफ्त", contextual, re.I))
            # Compositional English/Hindi negation of charging/paying (excluding upfront-only timing).
            no_charge_predicate = bool(re.search(
                r"\b(?:won['’]t|will\s+not|don['’]t|do\s+not|doesn['’]t|does\s+not|needn['’]t|need\s+not|not\s+have\s+to)\s+(?:charge|pay|collect|levy|ask\s+for)\b"
                r"|\bnothing\s+to\s+pay\b|\bno\s+need\s+to\s+pay\b",
                contextual, re.I)) and not re.search(r"\b(?:upfront|advance|in\s+advance)\b", contextual, re.I)
            if re.search(r"\b(?:don['’]t|do\s+not|needn['’]t|need\s+not)\s+have\s+to\s+pay\b.*\b(?:upfront|advance)\b", contextual, re.I):
                timing = "not_upfront"
            absence = free_waiver or no_charge_predicate or bool(re.search(
                r"\b(?:no|zero|nil|waived|waive\s+hog[ai]|nahi|nahin|not applicable)\b|(?:नहीं|माफ|शून्य|मुक्त)",
                contextual, re.I))
            disclosure_missing = bool(re.search(
                r"\b(?:not|nothing|never)\s+(?:been\s+)?(?:disclosed|stated|discussed|shared|quoted|mentioned|specified)|"
                r"\bunspecified\b|"
                r"\b(?:nahi|nahin)\s+(?:batay[aei]|bol[aei]|kah[aei])\b|नहीं\s+(?:बताया|बताए|कहा)|"
                r"(?:उल्लेख|निर्दिष्ट)\s+नहीं", contextual, re.I))
            upfront_only = timing == "not_upfront"
            if is_charge:
                if (absence and not _DENIED_WAIVER.search(contextual) and not disclosure_missing and not upfront_only
                        and not rejected_amount and not negated_deduction and not parenthetical_conflict and (value is None or value == 0)):
                    obligation, negated = "absent", True
                    if value is None:
                        value = Decimal(0)
                        unit = "INR"
                elif value == 0 and not upfront_only and not rejected_amount and not _DENIED_WAIVER.search(contextual):
                    obligation, negated = "absent", True
                elif value is not None and obligation == "unknown":
                    obligation = "mandatory"

            base_obligation = obligation
            if condition and obligation in {"mandatory", "optional", "absent"}:
                obligation = "conditional"

            collection = ("deducted_from_disbursement" if timing == "deducted_from_disbursement"
                          else "deducted_later" if not negated_deduction and value is not None and re.search(r"deduct(?:ed|ion)?\s+later|बाद में\s+कट", after, re.I)
                          else None)
            if is_charge and collection and obligation == "unknown":
                obligation = "mandatory"
            has_relevant = value is not None or obligation != "unknown" or timing or (condition and not _DENIED_WAIVER.search(contextual))
            certainty = "conflicting" if parenthetical_conflict else ("explicit" if has_relevant else "insufficient")
            mentions.append(FinancialMention(
                concept=concept, raw_text=text[span_start:span_end], start=span_start, end=span_end,
                source=clause.strip(), speaker=speaker, value=value, unit=unit,
                obligation=obligation, base_obligation=base_obligation, negated=negated, condition=condition,
                timing=timing, collection_method=collection, certainty=certainty,
                rejected_value=rejected_value,
            ))
    return mentions


__all__ = [
    "Concept", "FinancialMention", "ParsedQuantity", "SpeechAmbiguity", "detect_speech_ambiguities", "detect_concepts",
    "interpret_financial_text", "normalize_duration", "normalize_money",
    "normalize_number", "normalize_percentage",
]
