from decimal import Decimal

from consent_loop import (
    FindingContext,
    UnderstandingStatus,
    create_check,
    evaluate_answer,
    generate_question,
    parse_spoken_amount,
)


def fee_finding():
    return FindingContext(
        finding_id="fee-1", category="processing_fee", verification_status="CONTRADICTED",
        promised_value="0", document_value="3000", unit="INR",
        evidence_text="Processing fee INR 3000 will be deducted.", evidence_page=1,
        document_version=1,
    )


def test_wrong_zero_fee_answer_is_misunderstood_and_does_not_resolve_finding():
    result = evaluate_answer(fee_finding(), "Kuch bhi nahi dena hoga", check_id="check-1")
    assert result.status == UnderstandingStatus.MISUNDERSTOOD
    assert result.actual_value == "0"
    assert result.expected_value == "3000"
    assert result.finding_resolved is False


def test_correct_fee_answer_is_understood_but_contradiction_remains():
    result = evaluate_answer(fee_finding(), "Teen hazaar rupaye dene honge", check_id="check-2")
    assert result.status == UnderstandingStatus.UNDERSTOOD
    assert result.actual_value == "3000"
    assert result.finding_resolved is False


def test_insurance_contrast_reports_document_requirement_not_agent_promise():
    finding = FindingContext(
        finding_id="insurance-1", category="insurance", verification_status="CONTRADICTED",
        promised_value="optional", document_value="required", unit="condition",
        evidence_text="Credit life insurance is mandatory.", evidence_page=1,
        document_version=1,
    )
    result = evaluate_answer(
        finding,
        "Agent ne optional bola tha, lekin document mein compulsory hai.",
        check_id="check-3",
    )
    assert result.status == UnderstandingStatus.UNDERSTOOD
    assert result.finding_resolved is False


def test_repeating_agent_promise_as_document_term_is_misunderstood():
    finding = FindingContext(category="insurance", document_value="required")
    result = evaluate_answer(finding, "Insurance optional hai", check_id="check-4")
    assert result.status == UnderstandingStatus.MISUNDERSTOOD


def test_negated_optional_is_not_misread_as_optional():
    finding = FindingContext(category="insurance", document_value="required")
    result = evaluate_answer(finding, "Insurance lena optional nahi hai", check_id="check-negated-optional")
    assert result.status == UnderstandingStatus.UNDERSTOOD


def test_bare_unrelated_number_does_not_pass_fee_assessment():
    result = evaluate_answer(fee_finding(), "Mera account number 3000 hai", check_id="check-5")
    assert result.status == UnderstandingStatus.UNCERTAIN


def test_expected_number_with_negation_does_not_pass():
    result = evaluate_answer(fee_finding(), "3000 nahi dena hoga", check_id="check-negation")
    assert result.status == UnderstandingStatus.MISUNDERSTOOD


def test_i_dont_know_is_declined_not_incorrect():
    result = evaluate_answer(fee_finding(), "Mujhe nahi pata", check_id="check-6")
    assert result.status == UnderstandingStatus.DECLINED_TO_ANSWER


def test_no_answer_and_revision_invalidation_are_distinct_states():
    assert evaluate_answer(fee_finding(), None, check_id="check-7").status == UnderstandingStatus.NOT_CHECKED
    assert evaluate_answer(fee_finding(), "Teen hazaar", check_id="check-8", invalidated=True).status == UnderstandingStatus.INVALIDATED_BY_REVISION


def test_question_and_check_are_contextual_and_carry_version():
    finding = fee_finding()
    check = create_check(finding, check_id="check-9")
    assert "कितनी फीस" in generate_question(finding)
    assert check.finding_id == "fee-1"
    assert check.document_version == 1


def test_indian_amounts_use_decimal_values():
    assert Decimal("3000") in parse_spoken_amount("teen hazaar rupaye")
    assert Decimal("150000") in parse_spoken_amount("dedh lakh rupees")
    assert Decimal("250000") in parse_spoken_amount("do lakh pachaas hazaar rupaye")
