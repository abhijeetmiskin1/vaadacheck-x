import time

import pytest
import main
from fastapi import HTTPException
from main import extract_promises, verify_claim


def test_mixed_language_promises_extract_fee_and_insurance():
    claims = extract_promises("Agent ne bola mujhe ek lakh ka loan milega, processing fee zero hai, insurance optional hai aur interest rate 12 percent rahega.")
    values = {(claim["category"], claim["value"]) for claim in claims}
    assert ("principal", "100000") in values
    assert ("processing_fee", "0") in values
    assert ("insurance", "optional") in values
    insurance = next(claim for claim in claims if claim["category"] == "insurance")
    assert insurance["unit"] == "condition"
    assert ("interest_rate", "12") in values


def test_fee_contradiction_uses_document_evidence():
    doc = {"id": "doc1", "sha256": "abc", "pages": [{"page": 1, "text": "Processing fee of INR 3000 will be deducted from disbursement.", "method": "pdf_text"}]}
    claim = {"id": "c1", "category": "processing_fee", "value": "0", "unit": "INR"}
    result = verify_claim(claim, doc)
    assert result["status"] == "CONTRADICTED"
    assert result["document_value"] == "3000"
    assert result["evidence"]["page"] == 1


def test_principal_after_loan_label_is_supported():
    claims = extract_promises("Loan amount INR 100000, processing fee zero.")
    assert ("principal", "100000") in {(claim["category"], claim["value"]) for claim in claims}


def test_optional_insurance_matches_consent_language():
    doc = {"id": "doc1", "sha256": "abc", "pages": [{"page": 2, "text": "Insurance cover is optional and subject to borrower consent.", "method": "pdf_text"}]}
    result = verify_claim({"id": "c2", "category": "insurance", "value": "optional"}, doc)
    assert result["status"] == "MATCHED"


def test_missing_clause_is_not_invented():
    doc = {"id": "doc1", "sha256": "abc", "pages": [{"page": 1, "text": "Loan principal INR 100000.", "method": "pdf_text"}]}
    result = verify_claim({"id": "c3", "category": "processing_fee", "value": "0"}, doc)
    assert result["status"] == "NOT_FOUND"
    assert result["evidence"] is None


def test_expired_temporary_case_reaper_removes_associated_documents(monkeypatch):
    case_id = "temporary-expiry-test"
    document_id = "temporary-expiry-document"
    monkeypatch.setattr(main, "TEMPORARY_CASE_TTL_SECONDS", 60)
    monkeypatch.setitem(main.temporary_cases, case_id, {
        "record": main.CaseRecord(case_id=case_id), "claims": {}, "findings": [],
        "checks": [], "revisions": [], "last_accessed": 100.0,
    })
    monkeypatch.setitem(main.temporary_documents, document_id, {
        "id": document_id, "case_id": case_id, "name": "fictional.pdf", "content": b"%PDF-fictional",
    })
    monkeypatch.setitem(main.temporary_evidence, case_id, {document_id: {}})

    assert main._purge_expired_temporary_cases(now=161.0) == [case_id]
    assert case_id not in main.temporary_cases
    assert document_id not in main.temporary_documents
    assert case_id not in main.temporary_evidence


def test_original_document_file_is_case_scoped_and_not_cached():
    case_id = "temporary-file-test"
    other_case_id = "other-temporary-file-test"
    document_id = "temporary-file-document"
    content = b"%PDF-1.4\nfictional document"
    main.temporary_cases[case_id] = {
        "record": main.CaseRecord(case_id=case_id), "claims": {}, "findings": [],
        "checks": [], "revisions": [], "last_accessed": time.monotonic(),
    }
    main.temporary_documents[document_id] = {
        "id": document_id, "case_id": case_id, "name": "fictional.pdf", "sha256": "fictional",
        "pages": [], "text": "", "version": 1, "family_id": "family", "content": content,
    }
    try:
        response = main.get_document_file(document_id, case_id)
        assert response.body == content
        assert response.media_type == "application/pdf"
        assert response.headers["cache-control"] == "no-store"
        with pytest.raises(HTTPException) as exc:
            main.get_document_file(document_id, other_case_id)
        assert exc.value.status_code == 404
    finally:
        main._remove_temporary_case(case_id)

