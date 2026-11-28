from pathlib import Path

import pytest

from persistence import (
    CaseRecord,
    ClauseEvidence,
    DocumentVersion,
    FinancialClaim,
    SQLiteStore,
    VerificationFinding,
    UnderstandingCheck,
)


def test_cases_are_isolated_and_restart_persists(tmp_path: Path):
    database = tmp_path / "cases.sqlite3"
    first = SQLiteStore(database)
    case_a = first.create_case(selected_language="hi", privacy_mode="saved")
    case_b = first.create_case(selected_language="en")
    claim = FinancialClaim(case_id=case_a.case_id, category="processing_fee", original_text="fee zero", normalized_value="0", unit="INR")
    first.save_claim(claim)

    reopened = SQLiteStore(database)
    assert reopened.get_case(case_a.case_id).selected_language == "hi"
    assert [item.claim_id for item in reopened.list_claims(case_a.case_id)] == [claim.claim_id]
    assert reopened.list_claims(case_b.case_id) == []
    assert reopened.get_case("missing") is None


def test_case_deletion_cascades_records_and_document_bytes(tmp_path: Path):
    store = SQLiteStore(tmp_path / "vault.sqlite3")
    case = store.create_case(CaseRecord(privacy_mode="saved"))
    document = DocumentVersion(case_id=case.case_id, sha256="a" * 64, filename="loan.pdf", page_count=1)
    store.save_document(document, content=b"fictional pdf bytes")
    evidence = ClauseEvidence(case_id=case.case_id, document_id=document.document_id, page_number=1, original_text="Fee INR 3000")
    store.save_evidence(evidence)
    finding = VerificationFinding(case_id=case.case_id, related_evidence_ids=[evidence.evidence_id], document_id=document.document_id, status="CONTRADICTED", explanation="Differs")
    store.save_finding(finding)
    check = UnderstandingCheck(case_id=case.case_id, finding_id=finding.finding_id, document_id=document.document_id, asked_question="How much?", expected_understanding="3000")
    store.save_understanding_check(check)

    assert store.read_document_content(case.case_id, document.document_id) == b"fictional pdf bytes"
    assert store.delete_case(case.case_id) is True
    assert store.get_case(case.case_id) is None
    assert store.list_documents(case.case_id) == []
    assert store.list_evidence(case.case_id) == []
    assert store.list_findings(case.case_id) == []
    assert store.list_understanding_checks(case.case_id) == []
    assert store.delete_case(case.case_id) is False


def test_cross_case_relationship_is_rejected(tmp_path: Path):
    store = SQLiteStore(tmp_path / "vault.sqlite3")
    case_a = store.create_case()
    case_b = store.create_case()
    document = DocumentVersion(case_id=case_a.case_id, sha256="b" * 64, filename="one.pdf", page_count=1)
    store.save_document(document)
    evidence = ClauseEvidence(case_id=case_b.case_id, document_id=document.document_id, page_number=1, original_text="not this case")
    with pytest.raises(ValueError, match="does not belong"):
        store.save_evidence(evidence)


def test_stable_id_cannot_be_reassigned_to_another_case(tmp_path: Path):
    store = SQLiteStore(tmp_path / "vault.sqlite3")
    case_a = store.create_case()
    case_b = store.create_case()
    claim = FinancialClaim(claim_id="stable-claim", case_id=case_a.case_id, category="fee", original_text="zero")
    store.save_claim(claim)
    moved = claim.model_copy(update={"case_id": case_b.case_id, "normalized_value": "3000"})
    with pytest.raises(ValueError, match="another case"):
        store.save_claim(moved)


def test_uploaded_content_is_bound_to_case_scope(tmp_path: Path):
    store = SQLiteStore(tmp_path / "vault.sqlite3")
    case_a = store.create_case()
    case_b = store.create_case()
    document = DocumentVersion(case_id=case_a.case_id, sha256="c" * 64, filename="one.pdf", page_count=1)
    store.save_document(document, b"private")
    assert store.read_document_content(case_b.case_id, document.document_id) is None
    assert store.delete_document(case_b.case_id, document.document_id) is False
    assert store.read_document_content(case_a.case_id, document.document_id) == b"private"


def test_removing_the_active_saved_document_clears_current_verification(tmp_path: Path):
    store = SQLiteStore(tmp_path / "vault.sqlite3")
    case = store.create_case(CaseRecord(privacy_mode="saved"))
    document = DocumentVersion(case_id=case.case_id, sha256="a" * 64, filename="loan.pdf", page_count=1)
    store.save_document(document, b"fictional")
    case.active_document_id = document.document_id
    case.current_verification_run_id = "prior-run"
    case.understanding_state = "UNDERSTOOD"
    store.save_case(case)

    assert store.delete_document(case.case_id, document.document_id)
    after = store.get_case(case.case_id)
    assert after.active_document_id is None
    assert after.current_verification_run_id is None
    assert after.understanding_state == "not_checked"
