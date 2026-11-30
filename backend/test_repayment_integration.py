"""Check the repayment contract using the actual fictional agreement bytes."""
from asyncio import run
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from fastapi import UploadFile
from starlette.datastructures import Headers

import main
from portable_evidence import build_evidence_package


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
GOLD = json.loads((FIXTURES / "financial-repayments-v1.json").read_text())


def _agreement(case_id):
    fixture = FIXTURES / GOLD["agreement"]
    file = UploadFile(BytesIO(fixture.read_bytes()), filename=fixture.name,
                      headers=Headers({"content-type": "application/pdf"}))
    return run(main.upload_document(file, case_id, None, "loan_agreement"))


def test_real_agreement_dates_and_stateless_scenario():
    case_id = main.create_case(main.CaseInput())["case_id"]
    try:
        agreement = _agreement(case_id)
        baseline = main.get_costs(case_id)
        repayment = baseline["repayment"]
        assert baseline["agreement"]["sha256"] == agreement["sha256"]
        assert repayment["emi"] == GOLD["monthly_emi_estimate_inr"]
        assert repayment["value"] == GOLD["unrounded_installment_series_total_inr"]

        rows = repayment["schedule"]["installments"]
        assert len(rows) == GOLD["tenure_months"]
        assert {str(row["number"]): row["due_date"] for row in rows if row["due_date"]} == GOLD["explicit_due_dates"]
        assert Decimal(rows[-1]["outstanding_principal"]) == Decimal(GOLD["closing_principal_inr"])
        assert sum(Decimal(row["principal"]) for row in rows) == Decimal(GOLD["principal_total_inr"])

        after = main.calculate_scenario(case_id, main.ScenarioInput(tenure_months=GOLD["hypothetical"]["tenure_months"]))
        scenario = after["scenario"]["repayment"]
        assert scenario["emi"] == GOLD["hypothetical"]["monthly_emi_estimate_inr"]
        assert all(row["due_date"] is None for row in scenario["schedule"]["installments"])
        assert main.get_costs(case_id) == baseline
    finally:
        main.delete_case(case_id)


def test_portable_repayments_include_only_selected_financial_provenance():
    citation = {"document_id": "receipt", "page": 1, "text": "Payment amount: INR 8500."}
    lifecycle = {
        "timeline": [{"kind": "payment_record_added", "created_at": "2027-02-15T00:00:00Z",
                      "document_id": "receipt", "label": "Private filename.pdf"}],
        "repayments": {"records": [{"amount": "8500.00", "status": "PARTIAL", "evidence": citation,
            "transaction_reference": "private-reference", "content": "private-binary-placeholder",
            "provenance": {"receipt_fields": {"amount": citation}}}], "missing_evidence": [], "schedules": {}},
    }
    snapshot = {"case": {"case_id": "fictional"}}
    payload, digest = build_evidence_package(["repayments", "timeline"], snapshot, lifecycle, {}, "test")
    content = json.loads(payload)
    assert content["schema_version"] == 2
    assert content["repayments"]["records"][0]["evidence"] == {"document_id": "receipt", "page": 1}
    assert b"private" not in payload.lower()
    assert b"Payment amount" not in payload
    assert sha256(payload).hexdigest() == digest
    assert sha256(payload + b" ").hexdigest() != digest
    quoted, _ = build_evidence_package(["repayments", "quotes"], snapshot, lifecycle, {}, "test")
    assert b"Payment amount: INR 8500." in quoted
    assert b"private-reference" not in quoted
