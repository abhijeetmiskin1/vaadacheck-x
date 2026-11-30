"""Financial consequence controls independent of the reporting API."""

import json
from decimal import Decimal, localcontext

import pytest

from financial_consequences import analyze_costs
from main import _document_terms
from revision import ClauseEvidence, DocumentTerm


def term(key, value, unit="INR", *, clause=None, **metadata):
    return DocumentTerm(key=key, value=value, unit=unit, evidence=ClauseEvidence(
        document_id="fictional-d21", document_hash="fictional-d21-hash", page=2,
        text=clause or f"{key} = {value}",
    ), **metadata)


def extracted(text):
    return _document_terms({"id": "fictional-d21", "sha256": "fictional-d21-hash", "version": 1,
                            "pages": [{"page": 1, "text": text, "method": "pdf_text", "quality": 1}]})


def supported_terms(rate="12"):
    return [
        term("gross_disbursement", "100000"),
        term("disbursement_deductions_total", "3000"),
        term("repayment_principal", "100000"),
        term("interest_rate", rate, "percent_per_year"),
        term("repayment_duration", "12", "month"),
        term("repayment_structure", "fixed_rate_monthly_reducing_balance", "structure"),
        term("apr_cash_flows_complete", "complete", "structure"),
    ]


def test_independent_cash_flow_reference_and_explicit_rounding():
    # Spreadsheet PMT(12%/12, 12, -100000) = 8884.8788678 and
    # (1+IRR([97000, -8884.8788678, ..., -8884.8788678]))^12-1 = 19.3557418%.
    result = analyze_costs(supported_terms())
    assert (result["net_disbursement"]["classification"], result["net_disbursement"]["value"]) == (
        "DOCUMENT_SUPPORTED", "97000")
    repayment = result["repayment"]
    assert (repayment["classification"], repayment["emi"], repayment["value"], repayment["interest"]) == (
        "ESTIMATE", "8884.88", "106618.55", "6618.55")
    assert repayment["rounding"] and "unrounded" in repayment["assumptions"][0]
    assert (result["apr"]["classification"], result["apr"]["value"]) == ("ESTIMATE", "19.36")
    with localcontext() as caller_context:
        caller_context.prec = 8
        assert analyze_costs(supported_terms()) == result
    json.dumps(result, allow_nan=False)


def test_zero_rate_has_valid_level_payment_and_zero_interest():
    data = [item for item in supported_terms("0") if item.key != "disbursement_deductions_total"]
    result = analyze_costs([*data, term("net_disbursement", "100000")])
    repayment = result["repayment"]
    assert (repayment["emi"], repayment["value"], repayment["interest"]) == ("8333.33", "100000.00", "0.00")
    assert result["apr"]["value"] == "0.00"


def test_conflict_between_stated_net_and_complete_deductions_requires_reconciliation():
    result = analyze_costs([*supported_terms(), term("net_disbursement", "98000")])
    net = result["net_disbursement"]
    assert net["classification"] == "INSUFFICIENT_EVIDENCE"
    assert net["value"] is None
    assert net["missing"] == ["Reconcile the stated net amount with the gross amount minus complete deductions."]
    assert {"net_disbursement", "gross_disbursement", "disbursement_deductions_total"} <= net["inputs"].keys()
    assert result["apr"]["value"] is None


def test_current_document_extraction_preserves_net_and_apr_sources_separately():
    terms = extracted("Loan principal: INR 100000.\nProcessing fee: INR 3000.\n"
                      "Net disbursement: INR 97000.\nAPR: 18.75%.\nInterest rate: 12% per annum.\n"
                      "Loan tenure: 12 months.\nEMI: INR 8884.88.")
    result = analyze_costs(terms)
    assert result["net_disbursement"]["value"] == "97000"
    net_evidence = result["net_disbursement"]["inputs"]["net_disbursement"]["evidence"]
    assert net_evidence["text"] == "Net disbursement: INR 97000."
    assert net_evidence["page"] == 1
    assert (result["apr"]["value"], result["apr"]["method"]) == ("18.75", "documented_apr")
    assert result["repayment"]["value"] is None
    assert result["repayment"]["missing"]
    assert result["charges"][0]["value"] == "3000"
    assert result["charges"][0]["collection"] is None


@pytest.mark.parametrize("clause", [
    "Processing fee: INR 3000.",
    "Upfront processing fee: INR 3000.",
    "No upfront processing fee.",
    "Processing fee INR 3000 financed in the loan.",
    "Processing fee INR 3000 deducted from disbursement.",
])
def test_loan_amount_and_fee_disclosure_do_not_establish_complete_deductions(clause):
    result = analyze_costs(extracted(f"Loan principal: INR 100000.\nDisbursed amount: INR 100000.\n{clause}"))
    assert result["net_disbursement"]["classification"] == "INSUFFICIENT_EVIDENCE"
    assert result["net_disbursement"]["value"] is None
    assert any("complete" in prompt for prompt in result["net_disbursement"]["missing"])
    assert result["charges"][0]["evidence"]["text"] == clause
    if not result["charges"][0]["collection"]:
        assert any("processing fee" in prompt for prompt in result["net_disbursement"]["missing"])


@pytest.mark.parametrize("timing", ["not_upfront", "refunded_after_repayment"])
def test_zero_with_limited_timing_does_not_establish_zero_total_fee(timing):
    result = analyze_costs([term("processing_fee", "0", timing=timing)])
    charge = result["charges"][0]
    assert (charge["classification"], charge["timing"]) == ("CONDITIONAL", timing)
    assert charge["condition"]
    assert result["net_disbursement"]["value"] is None


@pytest.mark.parametrize("metadata", [
    {},
    {"timing": "upfront"},
    {"timing": "not_upfront"},
    {"timing": "financed_in_loan"},
    {"timing": "refunded_after_repayment"},
    {"timing": "deducted_from_disbursement", "condition": "If the borrower selects expedited processing"},
    {"timing": "deducted_from_disbursement", "confidence": 0.6},
])
def test_itemized_evidence_does_not_resolve_a_charge_with_unknown_applicability(metadata):
    result = analyze_costs([
        term("gross_disbursement", "100000"),
        term("disbursement_deductions_complete", "complete", "structure"),
        term("processing_fee", "3000", **metadata),
    ])
    assert result["net_disbursement"]["value"] is None
    assert any("processing fee" in prompt for prompt in result["net_disbursement"]["missing"])
    if "condition" in metadata:
        assert result["charges"][0]["classification"] == "CONDITIONAL"


def test_complete_itemized_deduction_and_separate_charge_remain_distinct():
    result = analyze_costs([
        term("gross_disbursement", "100000"),
        term("disbursement_deductions_complete", "complete", "structure"),
        term("processing_fee", "3000", timing="deducted_from_disbursement",
             collection_method="deducted_from_disbursement"),
        term("administration_fee", "500", collection_method="paid_separately"),
    ])
    assert result["net_disbursement"]["value"] == "97000"
    assert result["net_disbursement"]["method"] == "gross_minus_complete_itemized_deductions"
    assert [charge["collection"] for charge in result["charges"]] == [
        "deducted_from_disbursement", "paid_separately"]


def test_explicit_no_deductions_needs_a_documented_total_when_no_items_exist():
    gross = term("gross_disbursement", "100000")
    assert analyze_costs([gross, term("disbursement_deductions_complete", "complete", "structure")])[
        "net_disbursement"]["value"] is None
    assert analyze_costs([gross, term("disbursement_deductions_total", "0")])["net_disbursement"]["value"] == "100000"


def test_conflicting_deduction_amounts_and_unconfirmed_insurance_are_not_summed():
    result = analyze_costs([
        term("gross_disbursement", "100000"),
        term("disbursement_deductions_complete", "complete", "structure"),
        term("processing_fee", "3000", collection_method="deducted_from_disbursement"),
        term("processing_fee", "500", collection_method="deducted_from_disbursement"),
        term("insurance", "optional", "condition"),
        term("insurance_premium", "1000", collection_method="deducted_from_disbursement"),
    ])
    assert result["net_disbursement"]["value"] is None
    assert [charge["classification"] for charge in result["charges"]] == [
        "INSUFFICIENT_EVIDENCE", "INSUFFICIENT_EVIDENCE", "CONDITIONAL"]


def test_repayment_abstains_for_unvalidated_structure_and_inconsistent_installment():
    data = supported_terms()
    unsupported_rate = [item for item in data if item.key != "interest_rate"]
    unsupported_rate.append(term("interest_rate", "12", "percent"))
    assert analyze_costs(unsupported_rate)["repayment"]["value"] is None
    non_level = [item for item in data if item.key != "repayment_structure"]
    non_level.append(term("repayment_structure", "flat_rate", "structure"))
    assert analyze_costs(non_level)["repayment"]["value"] is None
    assert analyze_costs([*data, term("emi", "9000")])["repayment"]["value"] is None
    with_documented_period = [*unsupported_rate, term("interest_rate_period", "annual_nominal", "structure")]
    assert analyze_costs(with_documented_period)["repayment"]["value"] == "106618.55"


def test_apr_requires_all_cash_flows_or_an_explicit_apr():
    partial = [item for item in supported_terms() if item.key != "apr_cash_flows_complete"]
    result = analyze_costs(partial)
    assert result["repayment"]["value"] == "106618.55"
    assert result["apr"]["value"] is None
    assert any("cash flows" in prompt for prompt in result["apr"]["missing"])
    result = analyze_costs([*partial, term("apr", "15.5", "percent"), term("emi", "9900")])
    assert result["repayment"]["value"] is None
    assert (result["apr"]["classification"], result["apr"]["value"]) == ("DOCUMENT_SUPPORTED", "15.5")


def test_apr_abstains_when_separate_mandatory_charge_conflicts_with_complete_cash_flows():
    result = analyze_costs([*supported_terms(), term("documentation_fee", "500", collection_method="paid_separately")])
    assert result["apr"]["value"] is None
    assert any("separately paid" in prompt for prompt in result["apr"]["missing"])
    assert result["apr"]["inputs"]["documentation_fee"]["value"] == "500"


def test_scenario_keeps_original_sources_and_only_updates_assumed_deductions():
    terms = [*supported_terms(), term("processing_fee", Decimal("3000"),
                                      collection_method="deducted_from_disbursement")]
    baseline = analyze_costs(terms)
    request = {"processing_fee": "1200.25", "collection": "deducted_from_disbursement"}
    result = analyze_costs(terms, request)
    scenario = result.pop("scenario")
    assert result == baseline == analyze_costs(terms)
    assert scenario["changes"] == request
    assert scenario["net_disbursement"]["value"] == "98799.75"
    assert scenario["net_disbursement"]["classification"] == "USER_ASSUMPTION"
    assert scenario["repayment"]["value"] == "106618.55"
    assert scenario["apr"]["value"] is None
    assert scenario["charges"][0]["evidence"] is None
    assert terms[-1].value == Decimal("3000")


def test_scenario_cannot_fill_missing_current_collection_or_insurance_costs():
    terms = [*supported_terms(), term("processing_fee", "3000"), term("insurance", "required", "condition")]
    scenario = analyze_costs(terms, {"processing_fee": "0", "insurance": "optional"})["scenario"]
    assert scenario["net_disbursement"]["value"] is None
    assert len(scenario["net_disbursement"]["missing"]) == 2
    assert scenario["repayment"]["value"] is None
    assert scenario["charges"][1]["value"] == "optional"


def test_scenario_does_not_use_zero_upfront_as_a_waiver_for_the_full_fee():
    terms = [*supported_terms(), term("processing_fee", "0", timing="not_upfront")]
    scenario = analyze_costs(terms, {"collection": "deducted_from_disbursement"})["scenario"]
    assert scenario["charges"][0]["value"] is None
    assert scenario["net_disbursement"]["value"] is None
    assert scenario["repayment"]["value"] is None


@pytest.mark.parametrize("scenario", [
    {}, {"processing_fee": -1}, {"processing_fee": "1.001"}, {"processing_fee": True},
    {"processing_fee": "Infinity"}, {"collection": []}, {"insurance": "waived"}, {"interest_rate": "12"},
])
def test_invalid_scenario_is_rejected_without_affecting_the_baseline(scenario):
    with pytest.raises(ValueError):
        analyze_costs(supported_terms(), scenario)
    assert analyze_costs(supported_terms())["net_disbursement"]["value"] == "97000"


def test_paid_schedule_matches_independent_paise_reference_and_settles_the_final_residual():
    repayment = analyze_costs(supported_terms())["repayment"]
    schedule = repayment["schedule"]
    assert schedule["classification"] == "ESTIMATE"
    assert schedule["method"] == "fixed_rate_monthly_reducing_balance"
    assert "last installment" in schedule["rounding"]
    assert schedule["inputs"]["repayment_structure"]["evidence"]["page"] == 2
    # Independent integer-paise recurrence at exactly 1% per month, using a regular payment of 888488 paise.
    rows = schedule["installments"]
    assert len(rows) == 12
    assert [(row["amount"], row["principal"], row["interest"], row["outstanding_principal"]) for row in rows] == [
        ("8884.88", "7884.88", "1000.00", "92115.12"),
        ("8884.88", "7963.73", "921.15", "84151.39"),
        ("8884.88", "8043.37", "841.51", "76108.02"),
        ("8884.88", "8123.80", "761.08", "67984.22"),
        ("8884.88", "8205.04", "679.84", "59779.18"),
        ("8884.88", "8287.09", "597.79", "51492.09"),
        ("8884.88", "8369.96", "514.92", "43122.13"),
        ("8884.88", "8453.66", "431.22", "34668.47"),
        ("8884.88", "8538.20", "346.68", "26130.27"),
        ("8884.88", "8623.58", "261.30", "17506.69"),
        ("8884.88", "8709.81", "175.07", "8796.88"),
        ("8884.85", "8796.88", "87.97", "0.00"),
    ]
    assert [row["number"] for row in rows] == list(range(1, 13))
    assert all(row["due_date"] is None for row in rows)
    assert schedule["total_amount"] == "106618.53"
    assert schedule["total_interest"] == "6618.53"
    assert repayment["value"] == "106618.55"


def test_zero_rate_schedule_still_adjusts_the_last_payment_and_displays_unsigned_zero():
    result = analyze_costs(supported_terms(), {"annual_rate": "0", "tenure_months": "3"})["scenario"]
    summary = result["repayment"]
    rows = summary["schedule"]["installments"]
    assert summary["value"] == summary["schedule"]["total_amount"] == "100000.00"
    assert summary["interest"] == summary["schedule"]["total_interest"] == "0.00"
    assert [row["amount"] for row in rows] == ["33333.33", "33333.33", "33333.34"]
    assert rows[-1]["outstanding_principal"] == "0.00"
    assert result["net_disbursement"]["value"] == "97000"
    assert result["apr"]["value"] is None


def test_repayment_dates_require_reliable_evidence_and_remain_out_of_scenarios():
    explicit_date = term("installment_due_date_1", "2027-01-12", "date", clause="Installment 1 due date: 2027-01-12.")
    data = [*supported_terms(), explicit_date,
            term("installment_due_date_2", "2027-02-12", "date", confidence=0.6),
            term("installment_due_date_3", "2027-02-30", "date"),
            term("installment_due_date_4", "2027-04-12", "date"),
            term("installment_due_date_4", "2027-04-15", "date"),
            term("installment_due_date_13", "2028-01-12", "date")]
    result = analyze_costs(data, {"frequency": "monthly"})
    baseline = result["repayment"]["schedule"]
    assert [row["due_date"] for row in baseline["installments"]] == ["2027-01-12", *([None] * 11)]
    assert baseline["inputs"][explicit_date.key]["evidence"]["text"] == explicit_date.evidence.text
    assert all(key not in baseline["inputs"] for key in ("installment_due_date_2", "installment_due_date_13"))
    hypothetical = result["scenario"]["repayment"]["schedule"]
    assert explicit_date.key not in hypothetical["inputs"]
    assert all(row["due_date"] is None for row in hypothetical["installments"])


def test_what_if_recalculates_principal_rate_and_duration_without_carrying_net_or_apr():
    data = [*supported_terms(), term("emi", "8884.88"), term("apr", "18.5", "percent")]
    request = {"principal": "50000", "annual_rate": "6", "tenure_months": "6", "frequency": "monthly"}
    overview = analyze_costs(data, request)
    scenario = overview.pop("scenario")
    assert overview == analyze_costs(data)
    assert scenario["changes"] == request
    assert scenario["net_disbursement"]["value"] is None
    assert scenario["apr"]["value"] is None
    repayment = scenario["repayment"]
    assert repayment["classification"] == "USER_ASSUMPTION"
    assert repayment["emi"] == "8479.77"
    schedule = repayment["schedule"]
    assert schedule["classification"] == "USER_ASSUMPTION"
    assert schedule["inputs"]["calculation_principal"] == "50000"
    assert "emi" not in schedule["inputs"]
    assert schedule["total_amount"] == "50878.65"
    assert schedule["total_interest"] == "878.65"
    assert len(schedule["installments"]) == 6
    assert schedule["installments"][-1] == {
        "number": 6, "amount": "8479.80", "principal": "8437.61", "interest": "42.19",
        "outstanding_principal": "0.00", "due_date": None,
    }


def test_assumed_collections_resolve_combined_net_only_with_known_deduction_effects():
    data = [*supported_terms(),
            term("processing_fee", "2000", collection_method="deducted_from_disbursement"),
            term("administration_fee", "1000", collection_method="deducted_from_disbursement"),
            term("insurance", "required", "condition"),
            term("insurance_premium", "1000", collection_method="paid_separately")]
    request = {"processing_fee": "1200", "administration_fee": "500", "administration_collection": "paid_separately",
               "insurance_cost": "700", "insurance_collection": "deducted_from_disbursement"}
    result = analyze_costs(data, request)["scenario"]
    assert result["net_disbursement"]["value"] == "98100"
    assert result["repayment"]["schedule"]["total_amount"] == "106618.53"
    assert [(charge["category"], charge["value"], charge["collection"]) for charge in result["charges"]] == [
        ("processing_fee", "1200", "deducted_from_disbursement"),
        ("administration_fee", "500", "paid_separately"),
        ("insurance_premium", "700", "deducted_from_disbursement"),
    ]
    assert all(charge["evidence"] is None for charge in result["charges"])


def test_known_financed_fee_deltas_adjust_principal_unless_total_principal_is_entered():
    data = [*supported_terms("0"), term("administration_fee", "500", collection_method="paid_separately"),
            term("insurance_premium", "200", collection_method="financed_in_loan")]
    request = {"administration_fee": "1700", "administration_collection": "financed_in_loan",
               "insurance_cost": "300", "insurance_collection": "paid_separately", "tenure_months": "2"}
    scenario = analyze_costs(data, request)["scenario"]
    assert scenario["net_disbursement"]["value"] is None
    assert scenario["repayment"]["schedule"]["inputs"]["calculation_principal"] == "101500"
    assert scenario["repayment"]["emi"] == "50750.00"
    absolute = analyze_costs(data, request | {"principal": "90000"})["scenario"]
    assert absolute["repayment"]["schedule"]["inputs"]["calculation_principal"] == "90000"
    assert absolute["repayment"]["emi"] == "45000.00"


def test_what_if_requires_financing_evidence_and_an_explicit_repayment_convention():
    data = supported_terms()
    result = analyze_costs(data, {"insurance_cost": "200"})["scenario"]
    assert result["repayment"]["schedule"] is None
    assert any("insurance premium is financed" in prompt for prompt in result["repayment"]["missing"])
    assert result["net_disbursement"]["value"] is None
    no_convention = [item for item in data if item.key != "repayment_structure"]
    result = analyze_costs(no_convention, {"principal": "50000", "annual_rate": "6",
                                          "tenure_months": "6", "frequency": "monthly"})["scenario"]
    assert result["repayment"]["schedule"] is None
    assert any("reducing-balance" in prompt for prompt in result["repayment"]["missing"])
    conflicting = analyze_costs([*data, term("emi", "8884.88"), term("emi", "9000")])
    assert conflicting["repayment"]["schedule"] is None
    assert any("Reconcile the written installment" in prompt for prompt in conflicting["repayment"]["missing"])


@pytest.mark.parametrize("request_body", [
    {"principal": "0"}, {"principal": "0.001"}, {"annual_rate": "100.0001"}, {"annual_rate": "NaN"},
    {"tenure_months": "0"}, {"tenure_months": "601"}, {"tenure_months": "3.5"}, {"frequency": "weekly"},
    {"administration_fee": "-1"}, {"insurance_cost": "1.001"}, {"insurance_collection": "weekly"},
])
def test_malformed_or_unsupported_new_scenario_fields_are_rejected(request_body):
    with pytest.raises(ValueError):
        analyze_costs(supported_terms(), request_body)


@pytest.mark.parametrize(("principal", "rate", "months", "estimated_total"), [
    ("100000", "100", "600", "5000000.00"),  # Regular payment would be entirely interest.
    ("10000", "100", "132", "110002.84"),  # Regular INR 833.35 would leave a final INR 3290.05.
    ("0.01", "0", "12", "0.01"),  # Regular payment would be zero paise.
    ("0.11", "0", "12", "0.11"),  # Regular payment would pay off the loan in month 11.
])
def test_schedule_abstains_when_paid_amounts_cannot_amortize_over_the_term(principal, rate, months, estimated_total):
    data = [item for item in supported_terms(rate) if item.key not in {"repayment_principal", "repayment_duration"}]
    data += [term("repayment_principal", principal), term("repayment_duration", months, "month")]
    result = analyze_costs(data, {"frequency": "monthly"})
    for repayment in (result["repayment"], result["scenario"]["repayment"]):
        assert repayment["schedule"] is None
        assert repayment["value"] == estimated_total
        assert "unrounded" in repayment["assumptions"][0]
        assert any("rounding limit of one paisa per installment" in reason for reason in repayment["missing"])
