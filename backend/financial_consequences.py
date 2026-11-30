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

from datetime import date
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
_SCENARIO_CHARGES = (
    ("processing_fee", "processing_fee", "collection"),
    ("administration_fee", "administration_fee", "administration_collection"),
    ("insurance_premium", "insurance_cost", "insurance_collection"),
)
_SCENARIO_KEYS = {"principal", "annual_rate", "tenure_months", "frequency", "insurance"} | {
    key for _, amount_key, collection_key in _SCENARIO_CHARGES for key in (amount_key, collection_key)
}
_REPAYMENT_METHOD = "fixed_rate_monthly_reducing_balance"
_ROUNDING = "Round half up to two decimal places for display."
_SCHEDULE_ROUNDING = ("Round principal, the regular installment and monthly interest half up to the nearest paise. "
                      "The last installment settles the remaining principal and that month's interest. "
                      "Its rounding adjustment is limited to one paisa per scheduled installment in total.")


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
        rounded = value.quantize(_CENT, rounding=ROUND_HALF_UP)
        return format(rounded if rounded else rounded.copy_abs(), "f")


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


def _repayment_terms(terms: dict[str, DocumentTerm]) -> tuple[dict, Decimal | None, Decimal | None, Decimal | None]:
    principal_term = terms.get("repayment_principal")
    structure = terms.get("repayment_structure")
    rate_term = terms.get("interest_rate")
    rate_period = terms.get("interest_rate_period")
    tenure_term = terms.get("repayment_duration")
    emi_term = terms.get("emi")
    inputs = _sources(principal_term, structure, rate_term, rate_period, tenure_term, emi_term)
    rate = _quantity(rate_term, "percent_per_year")
    if rate is None and _states(rate_period, "annual_nominal"):
        rate = _quantity(rate_term, PERCENT)
    return inputs, _quantity(principal_term, INR), rate, _quantity(tenure_term, "month")


def _schedule_dates(terms: dict[str, DocumentTerm], count: int) -> dict[int, DocumentTerm]:
    dates = {}
    for number in range(1, count + 1):
        term = terms.get(f"installment_due_date_{number}")
        if not _documented(term) or term.unit != "date" or not isinstance(term.value, str):
            continue
        try:
            parsed = date.fromisoformat(term.value)
        except ValueError:
            continue
        if parsed.isoformat() == term.value:
            dates[number] = term
    return dates


def _installment_schedule(principal: Decimal, monthly_rate: Decimal, installment: Decimal, count: int,
                          classification: str, inputs: dict, dates: dict[int, DocumentTerm]) -> dict | None:
    balance = principal.quantize(_CENT, rounding=ROUND_HALF_UP)
    regular_amount = installment.quantize(_CENT, rounding=ROUND_HALF_UP)
    if not balance:
        return None
    total_amount = total_interest = _ZERO
    installments = []
    for number in range(1, count + 1):
        interest = (balance * monthly_rate).quantize(_CENT, rounding=ROUND_HALF_UP)
        principal_paid = balance if number == count else regular_amount - interest
        if number < count and not 0 < principal_paid < balance:
            return None
        amount = principal_paid + interest
        if number == count and abs(amount - regular_amount) > count * _CENT:
            return None
        balance -= principal_paid
        total_amount += amount
        total_interest += interest
        due = dates.get(number)
        installments.append({"number": number, "amount": _rounded(amount), "principal": _rounded(principal_paid),
                             "interest": _rounded(interest), "outstanding_principal": _rounded(balance),
                             "due_date": due.value if due else None})
    return {"classification": classification, "method": _REPAYMENT_METHOD, "rounding": _SCHEDULE_ROUNDING,
            "inputs": inputs | _sources(*dates.values()), "total_amount": _rounded(total_amount),
            "total_interest": _rounded(total_interest), "installments": installments}


def _repayment(terms: dict[str, DocumentTerm], *, overrides: dict | None = None, emi_conflicted: bool = False,
               assumptions: Sequence[str] = (), missing: Sequence[str] = ()) -> tuple[dict, tuple[Decimal, int] | None]:
    inputs, principal, rate, months = _repayment_terms(terms)
    baseline = overrides is None
    check_written_emi = True
    if not baseline:
        assumed_principal = overrides.get("principal", principal)
        assumed_rate = overrides.get("annual_rate", rate)
        assumed_months = overrides.get("tenure_months", months)
        check_written_emi = (assumed_principal, assumed_rate, assumed_months) == (principal, rate, months)
        principal, rate, months = assumed_principal, assumed_rate, assumed_months
        inputs |= overrides["charge_sources"] | {
            "changes": overrides["changes"],
            "calculation_principal": _exact(principal) if principal is not None else None,
            "annual_nominal_interest_rate": _exact(rate) if rate is not None else None,
            "tenure_months": _exact(months) if months is not None else None,
        }
    missing = list(missing)
    if principal is None or principal <= 0:
        missing.append("Confirm the principal used to calculate installments, including any financed fees.")
    if rate is None or rate > 100:
        missing.append("Confirm the fixed nominal annual interest rate, from 0% to 100%.")
    if months is None or not 1 <= months <= 600 or months != months.to_integral_value():
        missing.append("Confirm the repayment duration in whole months, from 1 to 600.")
    if not _states(terms.get("repayment_structure"), _REPAYMENT_METHOD):
        missing.append("Confirm equal monthly reducing-balance payments at a fixed rate, starting in one month, with no grace period or balloon payment.")
    if missing:
        return _metric(INR, inputs=inputs, missing=missing, assumptions=assumptions,
                       emi=None, interest=None, schedule=None), None

    count = int(months)
    monthly_rate = rate / 1200
    if monthly_rate:
        installment = principal * monthly_rate / (1 - (1 + monthly_rate) ** -count)
    else:
        installment = principal / count
    emi_term = terms.get("emi")
    stated_emi = _quantity(emi_term, INR)
    if check_written_emi and (emi_conflicted or (emi_term is not None and (
            stated_emi is None or _rounded(stated_emi) != _rounded(installment)))):
        missing.append("Reconcile the written installment with the fixed-rate reducing-balance calculation.")
        return _metric(INR, inputs=inputs, missing=missing, assumptions=assumptions,
                       emi=None, interest=None, schedule=None), None
    if not check_written_emi:
        inputs.pop("emi", None)
    total = installment * count
    classification = ESTIMATE if baseline else USER_ASSUMPTION
    dates = _schedule_dates(terms, count) if baseline else {}
    schedule = _installment_schedule(principal, monthly_rate, installment, count, classification, inputs, dates)
    if schedule is None:
        missing.append("Paise-rounded installments cannot amortize the balance over this term within the model's "
                       "rounding limit of one paisa per installment. Confirm the lender's payment schedule and rounding rules.")
    result = _metric(INR, classification, value=_rounded(total), method=_REPAYMENT_METHOD,
                     inputs=inputs, missing=missing,
                     assumptions=["Total repayment uses the unrounded monthly installment.", *assumptions],
                     rounding=_ROUNDING, emi=_rounded(installment), interest=_rounded(total - principal),
                     schedule=schedule)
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
        raise ValueError("Enter at least one supported loan or fee assumption.")
    changes = {}
    monetary_fields = {"principal": "repayment principal", "processing_fee": "processing fee",
                       "administration_fee": "administration fee", "insurance_cost": "insurance cost"}
    for key, label in monetary_fields.items():
        if key not in request:
            continue
        amount = _decimal(request[key])
        minimum = _CENT if key == "principal" else _ZERO
        if amount is None or amount < minimum or amount != amount.quantize(_CENT):
            sign = "positive" if key == "principal" else "nonnegative"
            raise ValueError(f"Enter a {sign} {label} in INR with at most two decimal places.")
        changes[key] = _exact(amount)
    for _, amount_key, collection_key in _SCENARIO_CHARGES:
        if collection_key not in request:
            continue
        collection = request[collection_key]
        if not isinstance(collection, str) or collection not in _COLLECTIONS:
            raise ValueError(f"Choose a supported {monetary_fields[amount_key]} collection method.")
        changes[collection_key] = collection
    if "annual_rate" in request:
        rate = _decimal(request["annual_rate"])
        if rate is None or rate > 100:
            raise ValueError("Enter the fixed nominal annual interest rate from 0% to 100%.")
        changes["annual_rate"] = _exact(rate)
    if "tenure_months" in request:
        months = _decimal(request["tenure_months"])
        if months is None or not 1 <= months <= 600 or months != months.to_integral_value():
            raise ValueError("Enter the repayment duration in whole months, from 1 to 600.")
        changes["tenure_months"] = _exact(months)
    if "frequency" in request:
        if request["frequency"] != "monthly":
            raise ValueError("Only monthly payments are supported by the reducing-balance calculation.")
        changes["frequency"] = "monthly"
    if "insurance" in request:
        insurance = request["insurance"]
        if insurance not in ("optional", "required"):
            raise ValueError("Choose optional or required insurance.")
        changes["insurance"] = insurance
    return changes


def _hypothetical_charge(category: str, value: str | None, unit: str, collection: str | None) -> dict:
    return {"category": category, "value": value, "unit": unit, "timing": None, "collection": collection,
            "condition": None, "evidence": None, "classification": USER_ASSUMPTION}


def _financed_component(amount: Decimal | None, collection: str | None) -> Decimal | None:
    if amount == 0 or collection in {_ON_CREDIT, _SEPARATE, _LATER}:
        return _ZERO
    return amount if collection == _FINANCED else None


def _scenario(terms: dict[str, DocumentTerm], baseline: dict, changes: dict, *, emi_conflicted: bool) -> dict:
    insurance_term = terms.get("insurance")
    changes_insurance = "insurance" in changes and not _states(insurance_term, changes["insurance"])
    assumptions = ["The calculation applies your selected assumptions to the documented loan terms."]
    scenario_charges = []
    charge_sources = _sources(insurance_term)
    net_missing = []
    repayment_missing = []
    proceeds = _decimal(baseline["net_disbursement"]["value"])
    documented_principal = _quantity(terms.get("repayment_principal"), INR)
    overrides = {key: _decimal(changes[key]) for key in ("principal", "annual_rate", "tenure_months") if key in changes}
    financed_adjustment = _ZERO
    if proceeds is None:
        net_missing.append("Confirm the baseline amount credited before adjusting it.")
    if "principal" in overrides and overrides["principal"] != documented_principal:
        net_missing.append("Confirm the gross amount and deductions under the assumed repayment principal.")
    for category, amount_key, collection_key in _SCENARIO_CHARGES:
        if amount_key not in changes and collection_key not in changes:
            continue
        original = terms.get(category)
        charge_sources.update(_sources(original))
        original_collection = _collection(original) if _documented(original) else None
        original_amount = _fee_amount(original)
        collection = changes.get(collection_key, original_collection)
        amount = _decimal(changes[amount_key]) if amount_key in changes else original_amount
        scenario_charges.append(_hypothetical_charge(category, _exact(amount) if amount is not None else None,
                                                     INR, collection))
        is_insurance = category == "insurance_premium"
        before = _original_charge(original, insurance_term if is_insurance else None)
        timing = original.timing if collection_key not in changes and original else None
        after = _deduction(amount, collection, timing)
        label = category.replace("_", " ")
        if before is None or after is None:
            net_missing.append(f"Confirm how much of the {label} is withheld under the current and assumed terms.")
        elif proceeds is not None:
            proceeds += before - after

        if "principal" not in overrides:
            if is_insurance and _insurance_condition(insurance_term):
                original_amount = None
            before_financed = _financed_component(original_amount, original_collection)
            after_financed = _financed_component(amount, collection)
            if before_financed is None or after_financed is None:
                repayment_missing.append(f"Confirm how much of the {label} is financed under the current and assumed terms, "
                                         "or enter the total principal used to calculate installments.")
            else:
                financed_adjustment += after_financed - before_financed
    if "insurance" in changes:
        scenario_charges.append(_hypothetical_charge("insurance", changes["insurance"], "condition", None))
    if changes_insurance and "insurance_cost" not in changes:
        net_missing.append("Confirm whether insurance is selected, the premium, and when it would be collected.")
        if "principal" not in overrides:
            repayment_missing.append("Confirm the financed insurance premium under the assumed terms or enter the total principal.")
    if "principal" not in overrides and financed_adjustment and documented_principal is not None:
        overrides["principal"] = documented_principal + financed_adjustment
    if proceeds is not None and proceeds < 0:
        net_missing.append("Reconcile the assumed deductions, which exceed the available proceeds.")

    inputs = {"documented_net": baseline["net_disbursement"], "changes": changes} | charge_sources
    net = (_metric(INR, inputs=inputs, missing=net_missing, assumptions=assumptions) if net_missing else
           _metric(INR, USER_ASSUMPTION, value=_exact(proceeds), method="adjust_documented_net_for_assumed_charges",
                   inputs=inputs, assumptions=assumptions))
    repayments, _ = _repayment(terms, overrides=overrides | {"changes": changes, "charge_sources": charge_sources},
                               emi_conflicted=emi_conflicted, assumptions=assumptions, missing=repayment_missing)
    apr = _metric(PERCENT, inputs=inputs,
                  missing=["Confirm the complete repayment and fee cash flows under the assumed terms."])
    return {"classification": USER_ASSUMPTION, "changes": changes, "assumptions": assumptions,
            "net_disbursement": net, "repayment": repayments, "apr": apr, "charges": scenario_charges}


def analyze_costs(terms: Sequence[DocumentTerm], scenario: dict | None = None) -> dict:
    """Return a JSON-ready cost analysis and an optional independent what-if.

    Scenario terms can override the total installment principal, nominal annual
    rate, monthly tenure, and processing, administration and insurance charges.
    A principal override already includes any assumed financed charges. Without
    it, the baseline principal is adjusted only for known changes in financed fees.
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
        emi_conflicted = "emi" in duplicates
        repayment, schedule = _repayment(unique_terms, emi_conflicted=emi_conflicted)
        result = {"net_disbursement": net, "repayment": repayment,
                  "apr": _apr(unique_terms, net, schedule, charges),
                  "charges": [_charge(term, insurance, term.key in duplicates) for term in charges],
                  "known_terms": [term.model_dump(mode="json") for term in terms]}
        if scenario is not None:
            result["scenario"] = _scenario(unique_terms, result, _scenario_changes(scenario),
                                           emi_conflicted=emi_conflicted)
    return result
