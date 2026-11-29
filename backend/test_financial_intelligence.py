from decimal import Decimal

import pytest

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
    assert normalize_number("डेढ़ लाख रुपये।") == Decimal("150000")
    assert normalize_number("1,250,000 INR") == Decimal("1250000")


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
    assert normalize_percentage("twelve point five zero percent").value == Decimal("12.50")
    assert normalize_percentage("12,5 percent") is None
    assert normalize_percentage("twelve point twenty five percent") is None


@pytest.mark.parametrize(
    ("utterance", "category", "value", "unit"),
    [
        ("डेढ़ लाख का लोन।", Concept.PRINCIPAL, "150000", "INR"),
        ("डेढ़ लाख का कर्ज़।", Concept.PRINCIPAL, "150000", "INR"),
        ("मुझे डेढ़ लाख रुपये का ऋण मिलेगा।", Concept.PRINCIPAL, "150000", "INR"),
        ("Mujhe 1 lakh rupe ka loan milega.", Concept.PRINCIPAL, "100000", "INR"),
        ("My loan amount is three hundred thousand rupees.", Concept.PRINCIPAL, "300000", "INR"),
        ("Loan amount paanch lakh rupaye hai.", Concept.PRINCIPAL, "500000", "INR"),
        ("Paanch sau administration charge.", Concept.ADMINISTRATION_FEE, "500", "INR"),
        ("Saade baarah percent interest.", Concept.INTEREST_RATE, "12.5", "percent"),
        ("साढ़े बारह प्रतिशत ब्याज।", Concept.INTEREST_RATE, "12.5", "percent"),
        ("Interest rate is twelve point five percent.", Concept.INTEREST_RATE, "12.5", "percent"),
        ("The interest rate on my loan is 11.5%.", Concept.INTEREST_RATE, "11.5", "percent"),
        ("The annual percentage rate on the loan is 14 percent.", Concept.APR, "14", "percent"),
        ("ब्याज दर मेरे ऋण पर साढ़े बारह प्रतिशत है।", Concept.INTEREST_RATE, "12.5", "percent"),
        ("Byaj dar mere loan par saade baarah percent hai.", Concept.INTEREST_RATE, "12.5", "percent"),
        ("Processing fee is 2.5 percent.", Concept.PROCESSING_FEE, "2.5", "percent"),
        ("प्रोसेसिंग फी नहीं लगेगी।", Concept.PROCESSING_FEE, "0", "INR"),
        ("Agent ne bola processing fee teen hazaar nahi paanch sau hai.", Concept.PROCESSING_FEE, "500", "INR"),
    ],
)
def test_financial_values_survive_script_and_word_order(utterance, category, value, unit):
    mentions = interpret_financial_text(utterance)
    assert [(m.concept, m.value, m.unit) for m in mentions] == [(category, Decimal(value), unit)]
    assert mentions[0].source in utterance
    assert utterance[mentions[0].start:mentions[0].end] == mentions[0].raw_text


def test_unlabeled_amount_and_narrative_kar_do_not_invent_claim_categories():
    assert not interpret_financial_text("Ek lakh rupaye.")
    assert not interpret_financial_text("एजेंट ने कहा पचास हजार जमा कर दो।")
    assert not interpret_financial_text("लोन में छह महीने का लॉक-इन है।")
    assert not interpret_financial_text("The loan has a two month lock-in.")
    assert not interpret_financial_text("Loan three months lock-in.")
    [principal] = interpret_financial_text("My loan amount is 11.5%.")
    assert principal.concept == Concept.PRINCIPAL
    assert principal.value is None


@pytest.mark.parametrize("utterance", ["बीमा जरूरी नहीं है।", "Bima zaroori nahi hai."])
def test_common_insurance_negation_is_never_inverted(utterance):
    [mention] = interpret_financial_text(utterance)
    assert (mention.concept, mention.obligation, mention.negated) == (Concept.INSURANCE_OBLIGATION, "optional", True)


@pytest.mark.parametrize("utterance", ["Processing fee loan amount se kategi.", "प्रोसेसिंग शुल्क लोन की राशि से कटेगा।",
                                       "Processing charge loan amount se deduct hoga."])
def test_deduction_context_does_not_invent_a_principal_or_fee_amount(utterance):
    [mention] = interpret_financial_text(utterance)
    assert (mention.concept, mention.value, mention.collection_method) == (
        Concept.PROCESSING_FEE, None, "deducted_from_disbursement",
    )


@pytest.mark.parametrize(
    "utterance",
    ["Processing fee teen hazaar nahi hai.", "Processing fee not zero.",
     "Processing fee won't be deducted from the loan amount.", "प्रोसेसिंग शुल्क लोन की राशि से नहीं कटेगा।",
     "Processing fee will not be waived.", "प्रोसेसिंग शुल्क माफ नहीं होगा।"],
)
def test_rejected_values_and_collection_do_not_create_a_fee(utterance):
    [mention] = interpret_financial_text(utterance)
    assert (mention.concept, mention.value, mention.collection_method, mention.obligation) == (
        Concept.PROCESSING_FEE, None, None, "unknown",
    )


def test_not_including_does_not_replace_the_stated_amount():
    [mention] = interpret_financial_text("Processing fee 3000 not including 500.")
    assert mention.value == Decimal("3000")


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


@pytest.mark.parametrize(("text", "condition"), [
    ("Processing fee waived subject to successful salary-account verification.", "subject to"),
    ("अगर भुगतान समय पर हो जाए तो प्रोसेसिंग शुल्क माफ होगा।", "अगर भुगतान समय पर"),
    ("Agar repayment time par ho, processing fee is waived.", "Agar repayment time par"),
    ("Agent ne bola processing fee sirf eligible customers ke liye waive hogi.", "sirf eligible"),
])
def test_conditional_waiver_is_not_treated_as_unconditional(text, condition):
    mention = next(m for m in interpret_financial_text(
        text
    ) if m.concept == Concept.PROCESSING_FEE)
    assert mention.value == Decimal("0")
    assert mention.obligation == "conditional"
    assert mention.condition.startswith(condition)


def test_fee_amount_does_not_borrow_an_earlier_loan_amount():
    mentions = interpret_financial_text(
        "Agent promised one lakh rupees, a zero processing fee, and optional insurance."
    )
    fee = next(m for m in mentions if m.concept == Concept.PROCESSING_FEE)
    assert fee.value == Decimal("0")
    assert fee.obligation == "absent"
    insurance = next(m for m in mentions if m.concept == Concept.INSURANCE_OBLIGATION)
    assert insurance.obligation == "optional"
