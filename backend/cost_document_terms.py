"""Read explicitly labeled calculation inputs from agreement pages."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
import re

from revision import ClauseEvidence, DocumentTerm


_AMOUNT = r"([0-9]{1,12}(?:\.[0-9]{1,2})?)"
_CURRENCY_FIELDS = {
    "gross_disbursement": "Gross disbursement before deductions",
    "disbursement_deductions_total": "Total of all disbursement deductions",
    "repayment_principal": "Principal used to calculate installments",
}
_CONVENTION = re.compile(
    r"Repayment schedule: fixed-rate, equal monthly reducing balance; starts month 1; no grace or balloon\.?",
    re.IGNORECASE,
)
_ANNUAL_RATE = re.compile(r"(?:Fixed )?Nominal annual interest rate: " + _AMOUNT + r"%\.?", re.IGNORECASE)
_SEPARATE_CHARGE = re.compile(
    r"(?:processing|administration|documentation|service|platform) fee: INR "
    + _AMOUNT + r", paid separately upfront\.?", re.IGNORECASE,
)
_DUE_DATE = re.compile(r"Installment ([1-9][0-9]{0,2}) due date: ([0-9]{4}-[0-9]{2}-[0-9]{2})\.?", re.IGNORECASE)


def explicitly_paid_separately(clause: str) -> bool:
    return _SEPARATE_CHARGE.fullmatch(clause) is not None


def calculation_terms(document: dict, extracted: list[DocumentTerm]) -> list[DocumentTerm]:
    """Add narrow structural inputs without replacing conflicting extracted values."""
    results = {term.key: term for term in extracted}
    structural = defaultdict(list)
    for page in document["pages"]:
        for raw in page["text"].splitlines():
            clause = raw.strip()
            fields = []
            for key, label in _CURRENCY_FIELDS.items():
                match = re.fullmatch(label + r": INR " + _AMOUNT + r"\.?", clause, re.IGNORECASE)
                if match:
                    fields.append((key, Decimal(match[1]), "INR"))
            if _CONVENTION.fullmatch(clause):
                fields.append(("repayment_structure", "fixed_rate_monthly_reducing_balance", None))
            annual = _ANNUAL_RATE.fullmatch(clause)
            if annual:
                fields.extend([
                    ("interest_rate", Decimal(annual[1]), "percent"),
                    ("interest_rate_period", "annual_nominal", None),
                ])
            duration = re.fullmatch(r"Repayment duration: ([0-9]{1,3}) months\.?", clause, re.IGNORECASE)
            if duration:
                fields.append(("repayment_duration", Decimal(duration[1]), "month"))
            due = _DUE_DATE.fullmatch(clause)
            if due:
                try:
                    due_date = date.fromisoformat(due[2]).isoformat()
                except ValueError:
                    pass
                else:
                    fields.append((f"installment_due_date_{due[1]}", due_date, "date"))
            for key, value, unit in fields:
                structural[key].append(DocumentTerm(key=key, value=value, unit=unit,
                    confidence=page.get("quality", 0), evidence=ClauseEvidence(document_id=document["id"],
                        document_hash=document["sha256"], page=page["page"], text=clause, method=page["method"])))

    for key, candidates in structural.items():
        previous = results.get(key)
        values = {(term.value, term.unit) for term in candidates}
        if previous is not None:
            values.add((previous.value, previous.unit))
        if len(values) != 1 or (previous is not None and previous.condition):
            results[key] = (previous or candidates[0]).model_copy(update={"value": None,
                "condition": "Potentially conflicting source clauses require review."})
        else:
            results[key] = max(candidates, key=lambda term: term.confidence)
    return list(results.values())
