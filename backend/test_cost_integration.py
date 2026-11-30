"""Source-backed cost analysis and deduction teach-back regressions."""
from asyncio import run
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

import main


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def upload(case_id, variant, parent=None):
    path = FIXTURES / f"fictional-lifecycle-{variant}.pdf"
    file = UploadFile(BytesIO(path.read_bytes()), filename=path.name,
                      headers=Headers({"content-type": "application/pdf"}))
    return run(main.upload_document(file, case_id, parent, "loan_agreement"))


def confirm_and_compare(case_id, document):
    proposed = main.promises(main.PromiseInput(case_id=case_id,
        transcript="Loan amount INR 100000. Processing fee INR 0. Insurance is optional."))["claims"]
    revisions = {claim["id"]: claim["revision"] for claim in proposed}
    main.confirm_claims(main.ClaimConfirmInput(case_id=case_id, claim_ids=list(revisions), claim_revisions=revisions))
    return main.verify(main.VerifyInput(case_id=case_id, document_id=document["id"], promises=[]))["findings"]


def test_real_pdf_supports_exact_net_and_limited_repayment_calculation():
    case_id = main.create_case(main.CaseInput())["case_id"]
    try:
        document = upload(case_id, "amortization")
        costs = main.get_costs(case_id)
        assert costs["agreement"]["sha256"] == document["sha256"]
        assert costs["net_disbursement"]["value"] == "97000"
        assert costs["net_disbursement"]["classification"] == "DOCUMENT_SUPPORTED"
        assert costs["repayment"]["value"] == "106618.55"
        assert costs["repayment"]["emi"] == "8884.88"
        assert costs["apr"]["value"] is None
    finally:
        main.delete_case(case_id)


def test_deduction_check_requires_evidence_and_keeps_findings_and_revision_lineage():
    case_id = main.create_case(main.CaseInput())["case_id"]
    try:
        original = upload(case_id, "agreement-v1")
        findings = confirm_and_compare(case_id, original)
        fee = next(item for item in findings if item["category"] == "processing_fee")
        check = main.start_understanding_check(main.UnderstandingStartInput(case_id=case_id,
            finding_id=fee["finding_id"], question_type="deduction"))
        answer = lambda text: main.UnderstandingAnswerInput(case_id=case_id, check_id=check["check_id"], answer=text)
        result = main.answer_understanding_check(answer("no"))
        assert result["status"] == "MISUNDERSTOOD"
        assert result["expected_value"] == "cannot_tell"
        result = main.answer_understanding_check(answer("cannot tell"))
        assert result["status"] == "UNDERSTOOD" and result["finding_resolved"] is False
        assert next(item for item in main.get_case(case_id)["findings"] if item["category"] == "processing_fee")["status"] == "CONTRADICTED"
        revision = upload(case_id, "agreement-v2", original["id"])
        assert check["check_id"] in revision["revision"]["invalidated_check_ids"]
        with pytest.raises(HTTPException) as stale:
            main.answer_understanding_check(answer("cannot tell"))
        assert stale.value.status_code == 409
    finally:
        main.delete_case(case_id)


@pytest.mark.parametrize(("clause", "metric"), [
    ("Approximate net disbursement: INR 97000.", "net_disbursement"),
    ("Net disbursement: up to INR 97000.", "net_disbursement"),
    ("Net disbursement: INR 97000 or INR 98000.", "net_disbursement"),
    ("Representative example: APR is 18.5%.", "apr"),
])
def test_qualified_values_do_not_become_exact_costs(clause, metric):
    document = {"id": "fictional", "sha256": "fixture", "version": 1,
                "pages": [{"page": 1, "text": clause, "method": "pdf_text", "quality": 1}]}
    costs = main.analyze_costs(main._document_terms(document))
    assert costs[metric]["classification"] == "CONDITIONAL"
    assert costs[metric]["value"] is None
