"""Regressions for overlapping terms, qualified promises, and case lineage."""

from decimal import Decimal

import pytest
from fastapi import HTTPException

import main
from consent_loop import FindingContext, evaluate_answer, parse_spoken_amount


def document(text: str, version: int = 1) -> dict:
    return {
        "id": f"financial-fixture-v{version}",
        "sha256": f"fictional-hash-{version}",
        "version": version,
        "pages": [{"page": 1, "text": text, "method": "pdf_text", "quality": 1}],
    }


@pytest.mark.parametrize(
    ("category", "promise", "unit", "clause", "expected"),
    [
        ("processing_fee", "500", "INR", "Processing fee waived.", ("CONTRADICTED", "0")),
        ("processing_fee", "0", "INR", "Processing fee waived for eligible borrowers.", ("CONDITIONAL", "0")),
        ("processing_fee", "0", "INR", "No upfront processing fee.", ("AMBIGUOUS", None)),
        ("processing_fee", "0", "INR", "Processing fee refunded after repayment.", ("AMBIGUOUS", None)),
        ("processing_fee", "2", "INR", "Processing fee is 2%.", ("AMBIGUOUS", "2")),
        ("processing_fee", "0", "INR", "Insurance premium INR 3000 processing fee see schedule.", ("AMBIGUOUS", None)),
        ("processing_fee", "0", "INR", "Processing fee INR 3000\nProcessing fee INR 0", ("AMBIGUOUS", None)),
        ("principal", "100000", "INR", "Net disbursement INR 97000, loan principal INR 100000.", ("MATCHED", "100000")),
        ("principal", "100000", "INR", "Loan amount: INR 100000", ("MATCHED", "100000")),
        ("interest_rate", "12", "percent", "APR 15% interest rate 12%.", ("MATCHED", "12")),
        ("insurance", "required", "condition", "Insurance is mandatory for selected loan categories.", ("CONDITIONAL", "required")),
        ("insurance", "optional", "condition", "Insurance may be purchased voluntarily.", ("MATCHED", "optional")),
    ],
)
def test_comparisons_bind_amount_and_applicability_to_the_written_term(category, promise, unit, clause, expected):
    outcome = main.verify_claim({"category": category, "value": promise, "unit": unit}, document(clause))
    assert (outcome["status"], outcome["document_value"]) == expected
    assert outcome["evidence"]["text"] in clause
    assert outcome["evidence"]["document_version"] == 1


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ("Teen hazaar", "UNDERSTOOD"),
        ("Document mein teen hazaar rupaye processing fee likhi hai.", "UNDERSTOOD"),
        ("Agent ne zero bola tha, par agreement mein teen hazaar likha hai", "UNDERSTOOD"),
        ("Paanch sau administration fee hai aur teen hazaar processing fee", "UNDERSTOOD"),
        ("Insurance premium is 3000 rupees and processing fee is zero", "MISUNDERSTOOD"),
        ("Processing fee teen hazaar nahi hai", "MISUNDERSTOOD"),
        ("Mujhe lagta hai teen hazaar hai, par sure nahi hoon", "UNCERTAIN"),
    ],
)
def test_teachback_is_scoped_to_the_affirmative_written_term(answer, status):
    finding = FindingContext(category="processing_fee", document_value="3000", unit="INR")
    outcome = evaluate_answer(finding, answer, check_id="fee-check")
    assert outcome.status == status
    assert outcome.finding_resolved is False


def test_missing_fee_disclosure_and_conflicting_amounts_remain_unconfirmed():
    text = "Bank ke representative ne processing charges nahi bataye."
    assert main.extract_promises(text)[0]["value"] is None
    claims = main.extract_promises("Processing fee INR 0 and processing fee INR 3000.")
    assert len(claims) == 1
    assert claims[0]["value"] is None
    assert "conflicting_values" in claims[0]["ambiguity_indicators"]


def test_spoken_number_groups_always_advance_across_separate_phrases():
    assert parse_spoken_amount(
        "One figure is listed separately from three thousand rupees.", written_context=True
    ) == [Decimal(1), Decimal(3000)]


def test_scoped_correction_retains_raw_transcript_and_preserves_other_claims():
    case_id = main.create_case(main.CaseInput())["case_id"]
    try:
        main.promises(main.PromiseInput(
            case_id=case_id, transcript="Loan amount INR 100000. Processing fee INR 0."))
        raw = "Nahi, loan amount ek lakh nahi, dedh lakh hai."
        result = main.promises(main.PromiseInput(
            case_id=case_id, raw_transcript=raw, correction_category="principal",
            transcript=raw + " and processing fee INR 500", transcript_source="asr"))
        assert len(result["claims"]) == 1
        assert result["claims"][0]["source_reference"]["raw_transcript"] == raw
        assert Decimal(result["claims"][0]["value"]) == Decimal(150000)
        claims = {claim.category: claim for claim in main._claims_for_case(case_id)}
        assert claims["principal"].revision_number == 2
        assert claims["processing_fee"].normalized_value == "0"
    finally:
        main._remove_temporary_case(case_id)


def test_document_revision_and_delayed_checks_preserve_distinct_results():
    case_id = main.create_case(main.CaseInput())["case_id"]
    try:
        promises = main.promises(main.PromiseInput(
            case_id=case_id, transcript="Processing fee zero and insurance optional."))["claims"]
        main.confirm_claims(main.ClaimConfirmInput(
            case_id=case_id, claim_ids=[claim["id"] for claim in promises],
            claim_revisions={claim["id"]: claim["revision"] for claim in promises}))
        first = document("Processing fee INR 3000.\nInsurance is mandatory.")
        second = document("Processing fee INR 0.\nInsurance is mandatory.\nAdministration fee INR 500.", version=2)
        case = main.temporary_cases[case_id]
        for doc in (first, second):
            main.temporary_documents[doc["id"]] = {**doc, "case_id": case_id}
        case["record"] = case["record"].model_copy(update={"active_document_id": first["id"]})
        result = main.verify(main.VerifyInput(case_id=case_id, document_id=first["id"], promises=[]))
        findings = {finding["category"]: finding for finding in result["findings"]}
        assert findings["processing_fee"]["status"] == "CONTRADICTED"
        assert main.get_case(case_id)["findings"][0]["evidence"] == result["findings"][0]["evidence"]
        fee = main.UnderstandingStartInput(case_id=case_id, finding_id=findings["processing_fee"]["finding_id"])
        old = main.start_understanding_check(fee)
        current = main.start_understanding_check(fee)
        with pytest.raises(HTTPException, match="newer understanding"):
            main.answer_understanding_check(main.UnderstandingAnswerInput(
                case_id=case_id, check_id=old["check_id"], answer="Three thousand."))
        assert main.answer_understanding_check(main.UnderstandingAnswerInput(
            case_id=case_id, check_id=current["check_id"], answer="Three thousand."))["status"] == "UNDERSTOOD"
        insurance = main.start_understanding_check(main.UnderstandingStartInput(
            case_id=case_id, finding_id=findings["insurance"]["finding_id"]))
        case["record"] = case["record"].model_copy(update={"active_document_id": second["id"]})
        comparison = main._record_revision(case_id, first, second)
        by_term = {change["key"]: change for change in comparison["changes"]}
        assert by_term["processing_fee"]["category"] == "RESOLVED"
        assert by_term["insurance"]["category"] == "UNCHANGED"
        assert by_term["insurance"]["current_conflicted_with_promise"] is True
        assert by_term["administration_fee"]["category"] == "NEW_ADDITIONAL_TERM"
        assert current["check_id"] in comparison["invalidated_check_ids"]
        assert insurance["check_id"] not in comparison["invalidated_check_ids"]
    finally:
        main._remove_temporary_case(case_id)
