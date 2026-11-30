"""Independent document intelligence & verification correctness evaluation suite.

Runnable standalone with ``python3.11 backend/test_document_intelligence_eval.py``
(no external dependencies required). Tests generalized extraction, clause-numbering
isolation, parenthetical amount reconciliation & conflict detection, explicit
non-disclosure handling, V1-equivalent and V2-equivalent comparison logic, and
false-positive/false-negative boundaries without hardcoding fixture values.
"""
from __future__ import annotations

import re
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from financial_intelligence import (
    CHARGE_CONCEPTS,
    Concept,
    interpret_financial_text,
    normalize_number,
)

# Mirror backend/main.py's explicit non-disclosure detector to verify end-to-end
# document-term aggregation and classification independently of FastAPI/Pydantic.
_EXPLICITLY_UNSPECIFIED_RE = re.compile(
    r"\b(?:not|never)\s+(?:been\s+)?(?:specified|disclosed|stated|mentioned|provided|included)\b|"
    r"\bunspecified\b|(?:उल्लेख|निर्दिष्ट)\s+नहीं",
    re.I,
)

_CATEGORY_MAP = {
    Concept.PRINCIPAL: "principal",
    Concept.SANCTIONED_AMOUNT: "sanctioned_amount",
    Concept.DISBURSED_AMOUNT: "disbursed_amount",
    Concept.NET_DISBURSEMENT: "net_disbursement",
    Concept.PROCESSING_FEE: "processing_fee",
    Concept.DOCUMENTATION_FEE: "documentation_fee",
    Concept.ADMINISTRATION_FEE: "administration_fee",
    Concept.PLATFORM_FEE: "platform_fee",
    Concept.SERVICE_CHARGE: "service_charge",
    Concept.TRANSACTION_FEE: "transaction_fee",
    Concept.INSURANCE_PREMIUM: "insurance_premium",
    Concept.INSURANCE_OBLIGATION: "insurance",
    Concept.INTEREST_RATE: "interest_rate",
    Concept.APR: "apr",
    Concept.EMI: "emi",
    Concept.REPAYMENT_DURATION: "repayment_duration",
    Concept.LATE_PAYMENT_CHARGE: "late_payment_charge",
    Concept.FORECLOSURE_CHARGE: "foreclosure_charge",
    Concept.PREPAYMENT_CHARGE: "prepayment_charge",
    Concept.PENALTY: "penalty",
    Concept.TAX: "tax",
    Concept.REFUND: "refund",
    Concept.SECURITY_DEPOSIT: "security_deposit",
    Concept.COLLATERAL: "collateral",
    Concept.GUARANTOR: "guarantor",
}


def extract_document_terms(pages: list[tuple[int, str]]) -> dict[str, dict]:
    """Replicate _document_terms aggregation over multi-page document text."""
    gathered: dict[str, list[dict]] = {}
    for page_num, page_text in pages:
        for line in page_text.splitlines():
            for mention in interpret_financial_text(line, default_speaker="document"):
                if mention.speaker not in {"document", "citizen_reported"}:
                    continue
                key = _CATEGORY_MAP[mention.concept]
                value = mention.value
                unit = mention.unit or ("INR" if mention.concept in CHARGE_CONCEPTS else None)
                condition = mention.condition
                if mention.concept == Concept.INSURANCE_OBLIGATION:
                    value = {"mandatory": "required", "optional": "optional", "absent": "absent"}.get(
                        mention.base_obligation
                    )
                    if mention.negated and value == "optional":
                        value = "not_required"
                    unit = "condition"
                if (
                    mention.certainty == "insufficient"
                    and value is None
                    and not condition
                    and not mention.timing
                    and not mention.collection_method
                    and not _EXPLICITLY_UNSPECIFIED_RE.search(line)
                ):
                    continue
                confidence = 0.5 if mention.certainty == "conflicting" else 1.0
                gathered.setdefault(key, []).append(
                    {
                        "key": key,
                        "value": value,
                        "unit": unit,
                        "condition": condition,
                        "timing": mention.timing,
                        "collection_method": mention.collection_method,
                        "confidence": confidence,
                        "page": page_num,
                        "text": line.strip(),
                    }
                )
    out: dict[str, dict] = {}
    for key, terms in gathered.items():
        applicable = [t for t in terms if t["value"] is not None or t["condition"] or t["timing"]]
        relevant = applicable or terms
        signatures = {
            (t["value"], t["unit"], t["condition"], t["timing"], t["collection_method"])
            for t in relevant
        }
        if len(signatures) == 1:
            out[key] = max(relevant, key=lambda t: t["confidence"])
        else:
            out[key] = {
                **relevant[-1],
                "value": None,
                "confidence": min(t["confidence"] for t in relevant) * 0.5,
                "condition": "Multiple clauses give different values or conditions. Check which clause applies.",
            }
    return out


def classify_document(pages: list[tuple[int, str]], claims: dict[str, tuple[Decimal | str, str]]) -> dict[str, dict]:
    """Run deterministic claim comparison + unclaimed charge detection."""
    terms = extract_document_terms(pages)
    findings: dict[str, dict] = {}
    for key, (promised_val, promised_unit) in claims.items():
        term = terms.get(key)
        if term is None:
            findings[key] = {"status": "NOT_FOUND", "document_value": None, "term": None}
            continue
        unspecified = (
            term["value"] is None
            and not term["condition"]
            and bool(_EXPLICITLY_UNSPECIFIED_RE.search(term["text"]))
        )
        if term["value"] is None or term["confidence"] < 0.75:
            status = "NOT_FOUND" if unspecified else "AMBIGUOUS"
        elif term["condition"]:
            status = "CONDITIONAL"
        elif term["value"] == promised_val:
            status = "MATCHED"
        else:
            status = "CONTRADICTED"
        findings[key] = {"status": status, "document_value": term["value"], "term": term}

    charge_keys = {_CATEGORY_MAP[c] for c in CHARGE_CONCEPTS}
    for key, term in terms.items():
        if key in claims or key not in charge_keys:
            continue
        clear = term["value"] is not None and term["confidence"] >= 0.75 and not term["condition"]
        unspecified = (
            term["value"] is None
            and not term["condition"]
            and not term["timing"]
            and not term["collection_method"]
            and bool(_EXPLICITLY_UNSPECIFIED_RE.search(term["text"]))
        )
        status = "ADDITIONAL_TERM" if clear else ("NOT_FOUND" if unspecified else "AMBIGUOUS")
        findings[key] = {"status": status, "document_value": term["value"], "term": term}
    return findings


def run_all() -> None:
    passed = 0

    def check(cond: bool, msg: str) -> None:
        nonlocal passed
        if not cond:
            raise AssertionError(f"FAILED: {msg}")
        passed += 1

    # 1. Clause/section numbering isolation across varied heading formats
    heading_cases = [
        "1. Loan principal",
        "2. Processing fee",
        "5. Insurance requirement",
        "2.1 Processing fee",
        "2.1.3 Administration fee",
        "Clause 3: Processing fee",
        "Section 4. Loan principal",
        "Article 7 - Documentation fee",
        "(1) Loan principal",
        "(b) Processing fee",
        "Item 6) Late payment charge",
    ]
    for line in heading_cases:
        mentions = interpret_financial_text(line, default_speaker="document")
        for m in mentions:
            check(m.value is None, f"Heading '{line}' leaked numeric value {m.value} for {m.concept}")

    # 2. Equivalent monetary formats & parenthetical reconciliation
    equiv_cases = [
        ("The loan principal is INR 100,000 (one lakh rupees).", Concept.PRINCIPAL, Decimal("100000")),
        ("The processing fee is INR 3,000 (three thousand rupees).", Concept.PROCESSING_FEE, Decimal("3000")),
        ("The processing fee is INR 3,000 (Rupees Three Thousand Only).", Concept.PROCESSING_FEE, Decimal("3000")),
        ("Loan principal is ₹2,50,000 (two and a half lakh rupees).", Concept.PRINCIPAL, Decimal("250000")),
        ("Loan amount: Rs. 75,000/- (seventy five thousand rupees only).", Concept.PRINCIPAL, Decimal("75000")),
        ("Documentation fee is Rs. 1,500 (one thousand five hundred rupees).", Concept.DOCUMENTATION_FEE, Decimal("1500")),
        ("Administration fee is ₹500 (five hundred rupees only).", Concept.ADMINISTRATION_FEE, Decimal("500")),
        ("Loan principal is INR 12,00,000 (twelve lakh rupees).", Concept.PRINCIPAL, Decimal("1200000")),
        ("Processing fee is 2.5% (two point five percent).", Concept.PROCESSING_FEE, Decimal("2.5")),
        ("Loan tenure is 24 months (two years).", Concept.REPAYMENT_DURATION, Decimal("24")),
        ("The loan principal is INR 450,000 (subject to verification).", Concept.PRINCIPAL, Decimal("450000")),
    ]
    for line, expected_concept, expected_val in equiv_cases:
        mentions = [m for m in interpret_financial_text(line, default_speaker="document") if m.concept == expected_concept]
        check(len(mentions) == 1, f"Expected 1 {expected_concept} mention in '{line}', got {mentions}")
        check(mentions[0].value == expected_val, f"'{line}' -> got {mentions[0].value}, expected {expected_val}")
        check(mentions[0].certainty == "explicit", f"'{line}' certainty -> {mentions[0].certainty}")

    # 3. Conflicting parenthetical amounts MUST remain uncertain (never silently pick one)
    conflict_cases = [
        ("The processing fee is INR 3,000 (five thousand rupees).", Concept.PROCESSING_FEE),
        ("The loan principal is INR 100,000 (two lakh rupees).", Concept.PRINCIPAL),
        ("Administration fee is Rs. 500 (one thousand rupees only).", Concept.ADMINISTRATION_FEE),
        ("Processing fee is 2% (five percent).", Concept.PROCESSING_FEE),
        ("Loan tenure is 24 months (three years).", Concept.REPAYMENT_DURATION),
    ]
    for line, expected_concept in conflict_cases:
        mentions = [m for m in interpret_financial_text(line, default_speaker="document") if m.concept == expected_concept]
        check(len(mentions) == 1, f"Expected 1 mention in conflict '{line}'")
        check(mentions[0].value is None, f"Conflict '{line}' must not pick a value, got {mentions[0].value}")
        check(mentions[0].certainty == "conflicting", f"Conflict '{line}' certainty -> {mentions[0].certainty}")
        check(mentions[0].condition and "Conflicting written values" in mentions[0].condition, f"Conflict condition missing in '{line}'")

    # 4. Number normalization extensions ('only', '/-', 'and a half')
    check(normalize_number("Rupees Three Thousand Only") == Decimal("3000"), "Rupees Three Thousand Only")
    check(normalize_number("₹1,00,000/-") == Decimal("100000"), "₹1,00,000/-")
    check(normalize_number("two and a half lakh") == Decimal("250000"), "two and a half lakh")
    check(normalize_number("one and a half thousand") == Decimal("1500"), "one and a half thousand")
    check(normalize_number("3,50,000 INR only") == Decimal("350000"), "3,50,000 INR only")

    # 5. V1-equivalent two-page agreement verification (owner-reported scenario)
    v1_pages = [
        (1, "\n".join([
            "SAMPLE LOAN AGREEMENT — VERSION 1",
            "1. Loan principal",
            "The loan principal is INR 100,000 (one lakh rupees).",
            "2. Processing fee",
            "The processing fee is INR 3,000 (three thousand rupees).",
            "3. Disbursement",
            "The actual net disbursement amount and the timing of any charge deductions are not specified in this agreement.",
        ])),
        (2, "\n".join([
            "4. Interest and repayment",
            "The interest rate, installment amount and repayment schedule are not specified in this sample agreement.",
            "5. Insurance requirement",
            "Insurance is mandatory. The borrower is required to obtain insurance as a condition of this loan. The insurance premium amount is not specified.",
            "6. Document version",
            "This is the original version of agreement DEMO-2026-001.",
        ])),
    ]
    v1_claims = {
        "principal": (Decimal("100000"), "INR"),
        "processing_fee": (Decimal("0"), "INR"),
        "insurance": ("optional", "condition"),
    }
    v1_findings = classify_document(v1_pages, v1_claims)
    check(v1_findings["principal"]["status"] == "MATCHED" and v1_findings["principal"]["document_value"] == Decimal("100000"),
          f"V1 principal: {v1_findings['principal']}")
    check(v1_findings["processing_fee"]["status"] == "CONTRADICTED" and v1_findings["processing_fee"]["document_value"] == Decimal("3000"),
          f"V1 processing_fee: {v1_findings['processing_fee']}")
    check(v1_findings["insurance"]["status"] == "CONTRADICTED" and v1_findings["insurance"]["document_value"] == "required",
          f"V1 insurance: {v1_findings['insurance']}")
    check(v1_findings["insurance_premium"]["status"] == "NOT_FOUND" and v1_findings["insurance_premium"]["document_value"] is None,
          f"V1 insurance_premium should be NOT_FOUND (unspecified), got {v1_findings['insurance_premium']}")

    # 6. V2-equivalent revised agreement (fee waived to 0, new admin fee 500, insurance still mandatory)
    v2_pages = [
        (1, "\n".join([
            "REVISED LOAN AGREEMENT — VERSION 2",
            "1. Loan principal",
            "The loan principal is INR 100,000 (one lakh rupees).",
            "2. Processing fee",
            "The processing fee is INR 0 (zero rupees).",
            "3. Administration fee",
            "An administration fee of INR 500 (five hundred rupees) applies.",
        ])),
        (2, "\n".join([
            "4. Insurance requirement",
            "Insurance is mandatory for this loan. The insurance premium amount is not specified.",
        ])),
    ]
    v2_findings = classify_document(v2_pages, v1_claims)
    check(v2_findings["principal"]["status"] == "MATCHED", f"V2 principal: {v2_findings['principal']}")
    check(v2_findings["processing_fee"]["status"] == "MATCHED" and v2_findings["processing_fee"]["document_value"] == Decimal("0"),
          f"V2 processing_fee: {v2_findings['processing_fee']}")
    check(v2_findings["insurance"]["status"] == "CONTRADICTED" and v2_findings["insurance"]["document_value"] == "required",
          f"V2 insurance: {v2_findings['insurance']}")
    check(v2_findings["administration_fee"]["status"] == "ADDITIONAL_TERM" and v2_findings["administration_fee"]["document_value"] == Decimal("500"),
          f"V2 administration_fee: {v2_findings['administration_fee']}")
    check(v2_findings["insurance_premium"]["status"] == "NOT_FOUND",
          f"V2 insurance_premium: {v2_findings['insurance_premium']}")

    # 7. Unseen independent loan agreement (different amounts, formats, currencies, clause numbering)
    unseen_pages = [
        (1, "\n".join([
            "Clause 1. Loan Principal",
            "The sanctioned loan amount is ₹4,50,000/- (Rupees Four Lakh Fifty Thousand Only).",
            "Clause 2. Processing Charge",
            "A one-time processing charge of Rs. 4,500 (four thousand five hundred rupees) is payable.",
            "Clause 3. Documentation Fee",
            "Documentation fee is INR 1,200 (two thousand rupees).",  # intentional parenthetical conflict!
        ])),
        (2, "\n".join([
            "Clause 4. Interest Rate",
            "The interest rate is 11.75% per annum.",
            "Clause 5. Insurance",
            "Credit life insurance is optional for the borrower.",
        ])),
    ]
    unseen_claims = {
        "principal": (Decimal("450000"), "INR"),
        "processing_fee": (Decimal("2000"), "INR"),
        "insurance": ("optional", "condition"),
        "interest_rate": (Decimal("11.75"), "percent"),
    }
    unseen_findings = classify_document(unseen_pages, unseen_claims)
    check(unseen_findings["principal"]["status"] == "MATCHED", f"Unseen principal: {unseen_findings['principal']}")
    check(unseen_findings["processing_fee"]["status"] == "CONTRADICTED" and unseen_findings["processing_fee"]["document_value"] == Decimal("4500"),
          f"Unseen processing_fee: {unseen_findings['processing_fee']}")
    check(unseen_findings["insurance"]["status"] == "MATCHED", f"Unseen insurance: {unseen_findings['insurance']}")
    check(unseen_findings["interest_rate"]["status"] == "MATCHED", f"Unseen interest_rate: {unseen_findings['interest_rate']}")
    check(unseen_findings["documentation_fee"]["status"] == "AMBIGUOUS" and unseen_findings["documentation_fee"]["document_value"] is None,
          f"Unseen conflicting doc fee must be AMBIGUOUS: {unseen_findings['documentation_fee']}")

    # 8. Preserved spoken / natural-language pre-term amounts (must NOT be broken by clause-number stripping)
    spoken_cases = [
        ("1.5 lakh ka loan milega.", Concept.PRINCIPAL, Decimal("150000")),
        ("Paanch sau administration charge.", Concept.ADMINISTRATION_FEE, Decimal("500")),
        ("2000 rupees processing fee.", Concept.PROCESSING_FEE, Decimal("2000")),
    ]
    for text, concept, expected in spoken_cases:
        mentions = [m for m in interpret_financial_text(text) if m.concept == concept]
        check(len(mentions) == 1 and mentions[0].value == expected, f"Spoken '{text}' -> {mentions}")

    print(f"DOCUMENT INTELLIGENCE EVAL PASSED: {passed}/{passed} assertions")


if __name__ == "__main__":
    run_all()
