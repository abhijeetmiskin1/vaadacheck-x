"""Local loan-cost analysis of the agreement's normalized, cited terms.

Structural terms supplied by a document adapter are explicit assertions:
``gross_disbursement`` is the amount before deductions;
``disbursement_deductions_total`` is the complete aggregate, or
``disbursement_deductions_complete=complete`` certifies the itemized deductions.
``repayment_principal`` includes amounts financed into the balance. The
``fixed_rate_monthly_reducing_balance`` structure means level payments starting
one month after disbursement, with no grace period or balloon payment.
``apr_cash_flows_complete=complete`` certifies that net proceeds and those
payments cover all mandatory borrower cash flows. Unrecognized structures and
missing assertions remain unresolved.
"""
from __future__ import annotations

from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from typing import Any, Sequence

from financial_intelligence import CHARGE_CONCEPTS
from revision import DocumentTerm

DOCUMENT_SUPPORTED = "DOCUMENT_SUPPORTED"
CONDITIONAL = "CONDITIONAL"
USER_ASSUMPTION = "USER_ASSUMPTION"
ESTIMATE = "ESTIMATE"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

INR = "INR"
PERCENT = "percent"
_CENT = Decimal("0.01")
_ZERO = Decimal(0)
_CHARGES = {concept.value for concept in CHARGE_CONCEPTS}
_ON_CREDIT = "deducted_from_disbursement"
_FINANCED = "financed_in_loan"
_SEPARATE = "paid_separately"
_LATER = "deducted_later"
_NOT_UPFRONT = "not_upfront"
_COLLECTIONS = {_ON_CREDIT, _FINANCED, _SEPARATE, _LATER, _NOT_UPFRONT}
_SCENARIO_KEYS = {"processing_fee", "collection", "insurance"}
_ROUNDING = "Round half up to two decimal places for display."


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (Decimal, str, int, float)):
        return None
    raw = str(value)
    if len(raw) > 80:
        return None
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return None
    if not number.is_finite() or not 0 <= number < 10**15:
        return None
    # Use bounded fixed-point inputs, including cent amounts and precise rates.
    if number and number.adjusted() < -18:
        return None
    return abs(number) if not number else number


def _exact(value: Decimal) -> str:
    return format(value, "f") if value else "0"


def _rounded(value: Decimal) -> str:
    # Cash-flow rates can occupy more digits than the loan amounts that produced them.
    with localcontext() as context:
        context.prec = max(context.prec, value.adjusted() + 4)
        return format(value.quantize(_CENT, rounding=ROUND_HALF_UP), "f")


def _cited(term: DocumentTerm | None) -> bool:
    return term is not None and term.evidence is not None and term.confidence >= 0.75


def _documented(term: DocumentTerm | None) -> bool:
    return _cited(term) and not term.condition


def _quantity(term: DocumentTerm | None, *units: str) -> Decimal | None:
    if not _documented(term) or term.unit not in units:
        return None
    return _decimal(term.value)


def _states(term: DocumentTerm | None, value: str) -> bool:
    return _documented(term) and term.value == value


def _sources(*terms: DocumentTerm | None) -> dict:
    return {term.key: term.model_dump(mode="json") for term in terms if term is not None}


def _metric(unit: str, classification: str = INSUFFICIENT_EVIDENCE, *, value: str | None = None,
            method: str | None = None, inputs: dict | None = None, missing: Sequence[str] = (),
            assumptions: Sequence[str] = (), rounding: str | None = None, **details: Any) -> dict:
    return {"classification": classification, "value": value, "unit": unit, "method": method,
            "inputs": inputs or {}, "missing": list(missing), "assumptions": list(assumptions),
            "rounding": rounding, **details}


def _collection(term: DocumentTerm) -> str | None:
    method, timing = term.collection_method, term.timing
    if method in _COLLECTIONS:
        if timing in _COLLECTIONS and timing != method and (timing, method) != (_NOT_UPFRONT, _LATER):
            return None
        return method
    return timing if timing in _COLLECTIONS else None


def _insurance_condition(insurance: DocumentTerm | None) -> str | None:
    if insurance is not None and not _states(insurance, "required"):
        return "Confirm whether insurance applies to this loan."
    return None


def _charge(term: DocumentTerm, insurance: DocumentTerm | None, duplicate: bool) -> dict:
    number = _decimal(term.value)
    condition = term.condition
    if term.key == "insurance_premium":
        condition = condition or _insurance_condition(insurance)
    if number == 0 and term.timing == _NOT_UPFRONT:
        condition = condition or "Only upfront collection is stated as zero. Confirm the full charge and any later collection."
    if number == 0 and term.timing == "refunded_after_repayment":
        condition = condition or "Confirm the original charge and the conditions for a later refund."
    if duplicate or not _cited(term):
        classification = INSUFFICIENT_EVIDENCE
    elif condition:
        classification = CONDITIONAL
    elif number is None:
        classification = INSUFFICIENT_EVIDENCE
    else:
        classification = DOCUMENT_SUPPORTED
    return {"category": term.key, "value": _exact(number) if number is not None else None,
            "unit": term.unit, "timing": term.timing, "collection": term.collection_method,
            "condition": condition, "evidence": term.evidence.model_dump(mode="json") if term.evidence else None,
            "classification": classification}


def _deduction(amount: Decimal | None, collection: str | None, timing: str | None = None) -> Decimal | None:
    if collection in {_SEPARATE, _LATER}:
        return _ZERO
    if collection == _ON_CREDIT:
        return amount
    if amount == 0 and collection != _NOT_UPFRONT and timing != "refunded_after_repayment":
        return _ZERO
    return None


def _fee_amount(term: DocumentTerm | None) -> Decimal | None:
    amount = _quantity(term, INR)
    if amount == 0 and term.timing in {_NOT_UPFRONT, "refunded_after_repayment"}:
        return None
    return amount


def _original_charge(term: DocumentTerm | None, insurance: DocumentTerm | None = None) -> Decimal | None:
    if not _documented(term) or _insurance_condition(insurance):
        return None
    return _deduction(_fee_amount(term), _collection(term), term.timing)


def _net(terms: dict[str, DocumentTerm], charges: Sequence[DocumentTerm]) -> dict:
    stated = terms.get("net_disbursement")
    documented = _quantity(stated, INR)
    gross_term = terms.get("gross_disbursement")
    total_term = terms.get("disbursement_deductions_total")
    complete_term = terms.get("disbursement_deductions_complete")
    gross = _quantity(gross_term, INR)
    total = _quantity(total_term, INR)
    method = "gross_minus_documented_total_deductions"
    sources = _sources(stated, gross_term, total_term, complete_term)
    missing = []
    if gross is None:
        missing.append("Confirm the exact amount credited or the gross amount before all deductions.")
    if total is None:
        insurance = terms.get("insurance")
        itemized = _states(complete_term, "complete")
        if itemized:
            method = "gross_minus_complete_itemized_deductions"
            total = _ZERO
            sources.update(_sources(*charges, insurance))
            if not charges:
                missing.append("Confirm the itemized deductions or an explicit zero total for deductions.")
        else:
            missing.append("Confirm the complete total or itemized list of deductions taken at disbursement.")
        for charge in charges:
            applicable_insurance = insurance if charge.key == "insurance_premium" else None
            deduction = _original_charge(charge, applicable_insurance) if charge.key in terms else None
            if deduction is None:
                name = charge.key.replace("_", " ")
                prompt = f"Confirm whether the {name} is deducted at disbursement and its applicable amount."
                if prompt not in missing:
                    missing.append(prompt)
                sources.update(_sources(charge, applicable_insurance))
            elif itemized:
                total += deduction
    if total is not None and gross is not None and total > gross:
        return _metric(INR, inputs=sources,
                       missing=["Reconcile the deductions, which exceed the stated gross amount."])
    if documented is not None:
        if not missing and documented != gross - total:
            return _metric(INR, inputs=sources,
                           missing=["Reconcile the stated net amount with the gross amount minus complete deductions."])
        return _metric(INR, DOCUMENT_SUPPORTED, value=_exact(documented), method="documented_net_amount",
                       inputs=sources if not missing else _sources(stated))
    if missing:
        status = CONDITIONAL if _cited(stated) and stated.condition else INSUFFICIENT_EVIDENCE
        return _metric(INR, status, inputs=sources, missing=missing)
    return _metric(INR, DOCUMENT_SUPPORTED, value=_exact(gross - total), method=method, inputs=sources)


def _repayment(terms: dict[str, DocumentTerm]) -> tuple[dict, tuple[Decimal, int] | None]:
    principal_term = terms.get("repayment_principal")
    structure = terms.get("repayment_structure")
    rate_term = terms.get("interest_rate")
    rate_period = terms.get("interest_rate_period")
    tenure_term = terms.get("repayment_duration")
    emi_term = terms.get("emi")
    inputs = _sources(principal_term, structure, rate_term, rate_period, tenure_term, emi_term)
    missing = []
    principal = _quantity(principal_term, INR)
    rate = _quantity(rate_term, "percent_per_year")
    if rate is None and _states(rate_period, "annual_nominal"):
        rate = _quantity(rate_term, PERCENT)
    months = _quantity(tenure_term, "month")
    if principal is None or principal <= 0:
        missing.append("Confirm the principal used to calculate installments, including any financed fees.")
    if rate is None or rate > 100:
        missing.append("Confirm the fixed nominal annual interest rate, from 0% to 100%.")
    if months is None or not 1 <= months <= 600 or months != months.to_integral_value():
        missing.append("Confirm the repayment duration in whole months, from 1 to 600.")
    if not _states(structure, "fixed_rate_monthly_reducing_balance"):
        missing.append("Confirm equal monthly reducing-balance payments at a fixed rate, starting in one month, with no grace period or balloon payment.")
    if missing:
        return _metric(INR, inputs=inputs, missing=missing, emi=None, interest=None), None

    count = int(months)
    monthly_rate = rate / 1200
    if monthly_rate:
        installment = principal * monthly_rate / (1 - (1 + monthly_rate) ** -count)
    else:
        installment = principal / count
    stated_emi = _quantity(emi_term, INR)
    if emi_term is not None and (stated_emi is None or _rounded(stated_emi) != _rounded(installment)):
        missing.append("Reconcile the written installment with the fixed-rate reducing-balance calculation.")
        return _metric(INR, inputs=inputs, missing=missing, emi=None, interest=None), None
    total = installment * count
    result = _metric(INR, ESTIMATE, value=_rounded(total), method="fixed_rate_monthly_reducing_balance",
                     inputs=inputs, assumptions=["Total repayment uses the unrounded monthly installment."],
                     rounding=_ROUNDING, emi=_rounded(installment), interest=_rounded(total - principal))
    return result, (installment, count)


def _apr(terms: dict[str, DocumentTerm], net: dict, schedule: tuple[Decimal, int] | None,
         charges: Sequence[DocumentTerm]) -> dict:
    stated = terms.get("apr")
    documented = _quantity(stated, PERCENT)
    if documented is not None:
        return _metric(PERCENT, DOCUMENT_SUPPORTED, value=_exact(documented), method="documented_apr",
                       inputs=_sources(stated))
    complete = terms.get("apr_cash_flows_complete")
    inputs = _sources(stated, complete)
    missing = []
    proceeds = _decimal(net["value"])
    if proceeds is None or proceeds <= 0:
        missing.append("Confirm the positive net amount received at disbursement.")
    if schedule is None:
        missing.append("Confirm the installment amounts and the payment schedule.")
    if not _states(complete, "complete"):
        missing.append("Confirm all mandatory cash flows, including fees paid separately, before estimating APR.")
    else:
        insurance_condition = _insurance_condition(terms.get("insurance"))
        separately_paid = [charge for charge in charges if _documented(charge)
                           and _collection(charge) == _SEPARATE and _fee_amount(charge) != 0
                           and (charge.key != "insurance_premium" or not insurance_condition)]
        if separately_paid:
            missing.append("Reconcile separately paid charges with the cash flows used to estimate APR.")
            inputs.update(_sources(*separately_paid))
    if missing:
        status = CONDITIONAL if _cited(stated) and stated.condition else INSUFFICIENT_EVIDENCE
        return _metric(PERCENT, status, inputs=inputs, missing=missing)

    installment, count = schedule
    inputs |= {"net_disbursement": net["value"], "unrounded_monthly_installment": _exact(installment),
               "installments": count}
    if installment * count < proceeds - Decimal("0.000000001"):
        return _metric(PERCENT, inputs=inputs,
                       missing=["Reconcile the installments with proceeds before estimating a nonnegative APR."])
    low, high = _ZERO, installment / proceeds
    # For level installments, present value decreases monotonically as the rate rises.
    for _ in range(192):
        middle = (low + high) / 2
        discount = 1 + middle
        present_value = (installment * (1 - discount ** -count) / middle
                         if middle and discount > 1 else installment * count)
        if present_value > proceeds:
            low = middle
        else:
            high = middle
    annual_percent = ((1 + (low + high) / 2) ** 12 - 1) * 100
    return _metric(PERCENT, ESTIMATE, value=_rounded(annual_percent), method="annualized_monthly_cash_flow_irr",
                   inputs=inputs, assumptions=["Effective annual rate based on net proceeds and monthly installments."],
                   rounding=_ROUNDING)


def _scenario_changes(request: dict) -> dict:
    if not isinstance(request, dict) or not request or request.keys() - _SCENARIO_KEYS:
        raise ValueError("Enter a processing fee, collection method, or insurance assumption.")
    changes = {}
    if "processing_fee" in request:
        amount = _decimal(request["processing_fee"])
        if amount is None or amount != amount.quantize(_CENT):
            raise ValueError("Enter a nonnegative processing fee in INR with at most two decimal places.")
        changes["processing_fee"] = _exact(amount)
    if "collection" in request:
        collection = request["collection"]
        if not isinstance(collection, str) or collection not in _COLLECTIONS:
            raise ValueError("Choose a supported processing fee collection method.")
        changes["collection"] = collection
    if "insurance" in request:
        insurance = request["insurance"]
        if insurance not in ("optional", "required"):
            raise ValueError("Choose optional or required insurance.")
        changes["insurance"] = insurance
    return changes


def _hypothetical_charge(category: str, value: str | None, unit: str, collection: str | None) -> dict:
    return {"category": category, "value": value, "unit": unit, "timing": None, "collection": collection,
            "condition": None, "evidence": None, "classification": USER_ASSUMPTION}


def _scenario(terms: dict[str, DocumentTerm], baseline: dict, changes: dict) -> dict:
    fee_term = terms.get("processing_fee")
    insurance_term = terms.get("insurance")
    fee_changed = bool(changes.keys() & {"processing_fee", "collection"})
    changes_insurance = "insurance" in changes and not _states(insurance_term, changes["insurance"])
    assumptions = ["The calculation applies your selected assumptions to the documented loan terms."]
    scenario_charges = []
    missing = []
    result = _decimal(baseline["net_disbursement"]["value"])
    original_collection = _collection(fee_term) if _documented(fee_term) else None
    collection = changes.get("collection", original_collection)
    original_amount = _fee_amount(fee_term)
    amount = _decimal(changes["processing_fee"]) if "processing_fee" in changes else original_amount
    if result is None:
        missing.append("Confirm the baseline amount credited before adjusting it.")
    if fee_changed:
        scenario_charges.append(_hypothetical_charge("processing_fee", _exact(amount) if amount is not None else None,
                                                     INR, collection))
        before = _original_charge(fee_term)
        after = _deduction(amount, collection, fee_term.timing if "collection" not in changes and fee_term else None)
        if before is None or after is None:
            missing.append("Confirm how much of the processing fee is withheld under the current and assumed terms.")
        elif result is not None:
            result += before - after
            if result < 0:
                missing.append("Reconcile the assumed deduction, which exceeds the available proceeds.")
    if "insurance" in changes:
        scenario_charges.append(_hypothetical_charge("insurance", changes["insurance"], "condition", None))
    if changes_insurance:
        missing.append("Confirm whether insurance is selected, the premium, and when it would be collected.")
    inputs = {"documented_net": baseline["net_disbursement"], "changes": changes} | _sources(fee_term, insurance_term)
    net = (_metric(INR, inputs=inputs, missing=missing, assumptions=assumptions) if missing else
           _metric(INR, USER_ASSUMPTION, value=_exact(result), method="adjust_documented_net_for_assumed_charges",
                   inputs=inputs, assumptions=assumptions))
    repayments = baseline["repayment"]
    can_affect_financed_balance = fee_changed and (
        (original_amount != 0 and original_collection not in {_ON_CREDIT, _SEPARATE, _LATER})
        or (amount != 0 and collection not in {_ON_CREDIT, _SEPARATE, _LATER})
    )
    if can_affect_financed_balance or changes_insurance:
        repayment_missing = ["Confirm the principal and payment schedule under the assumed terms."]
        repayments = _metric(INR, inputs=inputs, missing=repayment_missing, emi=None, interest=None)
    elif repayments["value"] is not None:
        repayments = repayments | {"classification": USER_ASSUMPTION,
                                   "assumptions": repayments["assumptions"] + assumptions}
    apr = _metric(PERCENT, inputs=inputs,
                  missing=["Confirm the complete repayment and fee cash flows under the assumed terms."])
    return {"classification": USER_ASSUMPTION, "changes": changes, "assumptions": assumptions,
            "net_disbursement": net, "repayment": repayments, "apr": apr, "charges": scenario_charges}


def analyze_costs(terms: Sequence[DocumentTerm], scenario: dict | None = None) -> dict:
    """Return a JSON-ready cost analysis and an optional independent what-if.

    Scenario fields are ``processing_fee`` (INR), ``collection`` (processing
    fee collection method), and ``insurance`` (``optional`` or ``required``).
    Invalid scenario inputs raise ``ValueError`` and never alter the base terms.
    """
    mapped = {}
    duplicates = set()
    for term in terms:
        if term.key in mapped:
            duplicates.add(term.key)
        mapped[term.key] = term
    unique_terms = {key: term for key, term in mapped.items() if key not in duplicates}
    charges = [term for term in terms if term.key in _CHARGES]
    insurance = unique_terms.get("insurance")
    with localcontext(Context(prec=100)):
        net = _net(unique_terms, charges)
        repayment, schedule = _repayment(unique_terms)
        result = {"net_disbursement": net, "repayment": repayment,
                  "apr": _apr(unique_terms, net, schedule, charges),
                  "charges": [_charge(term, insurance, term.key in duplicates) for term in charges],
                  "known_terms": [term.model_dump(mode="json") for term in terms]}
        if scenario is not None:
            result["scenario"] = _scenario(unique_terms, result, _scenario_changes(scenario))
    return result
