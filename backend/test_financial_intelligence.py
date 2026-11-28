from decimal import Decimal

from financial_intelligence import (
    Concept,
    detect_concepts,
    interpret_financial_text,
    normalize_duration,
    normalize_number,
    normalize_percentage,
)


def test_indian_grouping_and_local_numeric_forms_are_exact():
    assert normalize_number("₹1,00,000") == Decimal("100000")
    assert normalize_number("100000 INR") == Decimal("100000")
    assert normalize_number("एक लाख") == Decimal("100000")
    assert normalize_number("Ek lakh") == Decimal("100000")
    assert normalize_number("डेढ़ लाख") == Decimal("150000")
    assert normalize_number("sava lakh") == Decimal("125000")
    assert normalize_number("पौने दो लाख") == Decimal("175000")
    assert normalize_number("do lakh pachaas hazaar") == Decimal("250000")


def test_unsupported_number_phrases_abstain():
    assert normalize_number("roughly a lakh") is None
    assert normalize_number("somewhere around two lakh") is None
    assert normalize_number("12-ish") is None


def test_percentages_and_hindi_fraction_forms_are_exact():
    assert (normalize_percentage("12.5%").value, normalize_percentage("12.5%").unit) == (Decimal("12.5"), "percent")
    assert (normalize_percentage("बारह प्रतिशत").value, normalize_percentage("बारह प्रतिशत").unit) == (Decimal("12"), "percent")
    assert (normalize_percentage("साढ़े बारह प्रतिशत").value, normalize_percentage("साढ़े बारह प्रतिशत").unit) == (Decimal("12.5"), "percent")
    assert (normalize_percentage("paune do percent").value, normalize_percentage("paune do percent").unit) == (Decimal("1.75"), "percent")
    assert normalize_percentage("twelve") is None


def test_durations_convert_to_months_or_days_without_rounding():
    assert (normalize_duration("दो साल").value, normalize_duration("दो साल").unit) == (Decimal("24"), "month")
    assert (normalize_duration("chaubees mahine").value, normalize_duration("chaubees mahine").unit) == (Decimal("24"), "month")
    assert (normalize_duration("तीन हफ्ते").value, normalize_duration("तीन हफ्ते").unit) == (Decimal("21"), "day")
    assert (normalize_duration("two years").value, normalize_duration("two years").unit) == (Decimal("24"), "month")


def test_financial_concepts_remain_distinct():
    concepts = [row[0] for row in detect_concepts(
        "Sanctioned amount INR 100000; net disbursement INR 97000; "
        "processing fee INR 2000; administration fee INR 500; insurance premium INR 3000; APR 15%."
    )]
    assert Concept.SANCTIONED_AMOUNT in concepts
    assert Concept.NET_DISBURSEMENT in concepts
    assert Concept.PROCESSING_FEE in concepts
    assert Concept.ADMINISTRATION_FEE in concepts
    assert Concept.INSURANCE_PREMIUM in concepts
    assert Concept.APR in concepts
    assert Concept.PRINCIPAL not in concepts
    assert Concept.INTEREST_RATE not in concepts


def test_reported_agent_statement_is_separated_from_document_statement():
    mentions = interpret_financial_text(
        "Agent said no processing fee, but agreement says INR 3000 processing fee."
    )
    fee_mentions = [m for m in mentions if m.concept == Concept.PROCESSING_FEE]
    assert [(m.speaker, m.value, m.obligation) for m in fee_mentions] == [
        ("reported_agent", Decimal("0"), "absent"),
        ("document", Decimal("3000"), "mandatory"),
    ]


def test_no_upfront_fee_does_not_become_zero_total_fee():
    mention = next(m for m in interpret_financial_text(
        "Agent said no upfront processing fee; it may be deducted later."
    ) if m.concept == Concept.PROCESSING_FEE)
    assert mention.speaker == "reported_agent"
    assert mention.value is None
    assert mention.obligation == "unknown"
    assert mention.timing == "not_upfront"
    assert "later" in mention.condition
    assert mention.certainty == "explicit"


def test_fee_collection_mechanism_is_separate_from_fee_amount():
    mention = next(m for m in interpret_financial_text(
        "Processing charges will be recovered from the sanctioned amount."
    ) if m.concept == Concept.PROCESSING_FEE)
    assert mention.value is None
    assert mention.collection_method == "deducted_from_disbursement"
    assert mention.obligation == "mandatory"


def test_financed_insurance_is_not_assumed_mandatory():
    mention = next(m for m in interpret_financial_text(
        "Insurance premium will be financed as part of the loan."
    ) if m.concept == Concept.INSURANCE_PREMIUM)
    assert mention.timing == "financed_in_loan"
    assert mention.obligation == "unknown"


def test_insurance_negation_and_conditional_eligibility_are_preserved():
    not_optional = next(m for m in interpret_financial_text("Insurance optional nahi hai.") if m.concept == Concept.INSURANCE_OBLIGATION)
    assert not_optional.obligation == "mandatory"
    assert not_optional.negated

    conditional = next(m for m in interpret_financial_text(
        "Insurance is optional except for applicants under the secured-loan package."
    ) if m.concept == Concept.INSURANCE_OBLIGATION)
    assert conditional.obligation == "conditional"
    assert conditional.condition


def test_conditional_waiver_is_not_treated_as_unconditional():
    mention = next(m for m in interpret_financial_text(
        "Processing fee waived subject to successful salary-account verification."
    ) if m.concept == Concept.PROCESSING_FEE)
    assert mention.value == Decimal("0")
    assert mention.obligation == "conditional"
    assert "subject to" in mention.condition


def test_fee_amount_does_not_borrow_an_earlier_loan_amount():
    mentions = interpret_financial_text(
        "Agent promised one lakh rupees, a zero processing fee, and optional insurance."
    )
    fee = next(m for m in mentions if m.concept == Concept.PROCESSING_FEE)
    assert fee.value == Decimal("0")
    assert fee.obligation == "absent"
    insurance = next(m for m in mentions if m.concept == Concept.INSURANCE_OBLIGATION)
    assert insurance.obligation == "optional"
