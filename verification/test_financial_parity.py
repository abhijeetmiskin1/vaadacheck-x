"""Golden outcomes for the authoritative Python workflow using fictional agreements."""

import asyncio
import io
import json
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

import main


ROOT = Path(__file__).resolve().parents[1]
GOLD = json.loads((ROOT / "fixtures/financial-parity-v1.json").read_text())


def values(items, *fields):
    return {item["category"]: {field: item[field] for field in fields} for item in items}


def upload_document(case_id, path, parent=None):
    with (ROOT / path).open("rb") as source:
        upload = UploadFile(io.BytesIO(source.read()), filename=Path(path).name,
                            headers=Headers({"content-type": "application/pdf"}))
        return asyncio.run(main.upload_document(upload, case_id=case_id, parent_document_id=parent,
                                                source_document_type="loan_agreement"))


def assert_findings(case_id, document, expected):
    result = main.verify(main.VerifyInput(case_id=case_id, document_id=document["id"], promises=[]))
    findings = {item["category"]: item for item in result["findings"]}
    for category, prediction in expected.items():
        found = findings[category]
        assert found["status"] == prediction["status"]
        assert found["document_value"] == prediction["document_value"]
        assert found["evidence"]["page"] == prediction["page"]
        assert found["evidence"]["document_version"] == document["version"]
        page = document["pages"][prediction["page"] - 1]
        assert found["evidence"]["text"] in page["text"]
    return findings


def test_golden_workflow():
    case_id = main.create_case(main.CaseInput())["case_id"]
    try:
        proposals = main.promises(main.PromiseInput(case_id=case_id, transcript=GOLD["transcript"]))["claims"]
        assert values(proposals, "value", "unit") == values(GOLD["reported"], "value", "unit")
        assert all(not item["confirmed"] for item in proposals)
        revisions = {claim["id"]: claim["revision"] for claim in proposals}

        v1, v2 = (GOLD["documents"][version] for version in ("v1", "v2"))
        first = upload_document(case_id, v1["file"])
        with pytest.raises(HTTPException) as unconfirmed:
            main.verify(main.VerifyInput(case_id=case_id, document_id=first["id"], promises=[]))
        assert unconfirmed.value.status_code == 409
        main.confirm_claims(main.ClaimConfirmInput(case_id=case_id, claim_ids=list(revisions),
                                                claim_revisions=revisions))
        before = main.get_case(case_id)["claims"]
        unclear = GOLD["ambiguous_capture"]
        assert values(main.extract_promises(unclear["transcript"], transcript_source=unclear["source"]),
                      "value") == values(unclear["proposals"], "value")
        with pytest.raises(HTTPException) as unsafe_capture:
            main.promises(main.PromiseInput(case_id=case_id, transcript=unclear["transcript"],
                                           transcript_source=unclear["source"]))
        assert unsafe_capture.value.status_code == unclear["existing_claim_response"]
        assert main.get_case(case_id)["claims"] == before

        first_findings = assert_findings(case_id, first, v1["findings"])
        fee = first_findings["processing_fee"]
        check_ids = []
        for example in GOLD["teach_back"]:
            check = main.start_understanding_check(main.UnderstandingStartInput(
                case_id=case_id, finding_id=fee["finding_id"], language="en-IN"))
            check_ids.append(check["check_id"])
            answer = main.answer_understanding_check(main.UnderstandingAnswerInput(
                case_id=case_id, check_id=check["check_id"], answer=example["answer"]))
            for field in ("status", "finding_resolved"):
                assert answer[field] == example[field]
        assert any(item["finding_id"] == fee["finding_id"] and item["status"] == "CONTRADICTED"
                   for item in main.get_case(case_id)["findings"])

        revised = upload_document(case_id, v2["file"], parent=first["id"])
        assert revised["parent_document_id"] == first["id"]
        assert revised["version"] == 2
        changes = {item["key"]: item for item in revised["revision"]["changes"]}
        for category, expectation in GOLD["revision"].items():
            assert {field: changes[category][field] for field in expectation} == expectation
        assert set(check_ids) == set(revised["revision"]["invalidated_check_ids"])
        assert_findings(case_id, revised, v2["findings"])
        snapshot = main.get_case(case_id)
        assert snapshot["claims"] == before
        assert len(snapshot["revisions"]) == 1
    finally:
        main.delete_case(case_id)


@pytest.mark.parametrize("example", GOLD["clause_controls"], ids=lambda example: example["status"] + " " + example["clause"])
def test_golden_clause_controls(example):
    doc = {"id": "control", "sha256": "fixture", "version": 1,
           "pages": [{"page": 1, "text": example["clause"], "method": "pdf_text", "quality": 1}]}
    outcome = main.verify_claim({"category": example["category"], "value": example["promise"],
                                 "unit": example["unit"]}, doc)
    assert outcome["status"] == example["status"]
    assert outcome["document_value"] == example["document_value"]


def test_missing_revised_evidence_does_not_establish_removal():
    case_id = main.create_case(main.CaseInput())["case_id"]
    scenario = GOLD["missing_revision"]
    try:
        old = upload_document(case_id, GOLD["documents"]["v1"]["file"])
        incomplete = {"id": "incomplete", "sha256": "fixture-incomplete", "version": 2,
                      "pages": [{"page": 1, "text": scenario["clause"], "method": "pdf_text", "quality": 1}]}
        changes = main._record_revision(case_id, main.temporary_documents[old["id"]], incomplete)["changes"]
        fee = next(change for change in changes if change["key"] == scenario["category"])
        assert fee["current_conflicted_with_promise"] is scenario["current_conflicted_with_promise"]
        assert fee["current"] is None
        assert "does not show that the obligation ended" in fee["explanation"]
    finally:
        main.delete_case(case_id)
