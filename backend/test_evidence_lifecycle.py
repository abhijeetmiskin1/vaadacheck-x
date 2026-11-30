"""API regressions for explicitly linked and independently retained supporting evidence."""

import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

import main
from persistence import SQLiteStore


def pdf(text: str) -> bytes:
    # Keep OCR outside these tests while exercising multipart intake and the actual financial parser.
    return ("%PDF-1.4\n" + text).encode()


@pytest.fixture
def client(tmp_path, monkeypatch):
    def extract(data: bytes):
        text = data.decode().split("\n", 1)[1]
        return text, [{"page": 1, "text": text, "method": "pdf_text", "quality": 1,
                       "boxes": [{"text": line, "bbox": [4, 5, 8, 9]} for line in text.splitlines()]}]

    monkeypatch.setattr(main, "extract_pdf", extract)
    monkeypatch.setattr(main, "store", SQLiteStore(tmp_path / "lifecycle.sqlite3"))
    with TestClient(main.app, base_url="http://localhost") as test_client:
        yield test_client


def create_case(client, privacy_mode="temporary"):
    response = client.post("/api/cases", json={"privacy_mode": privacy_mode})
    assert response.status_code == 200, response.text
    return response.json()["case_id"]


def upload_agreement(client, case_id, text, parent=None):
    data = {"case_id": case_id}
    if parent:
        data["parent_document_id"] = parent
    response = client.post("/api/documents", data=data, files={"file": ("agreement.pdf", pdf(text), "application/pdf")})
    assert response.status_code == 200, response.text
    return response.json()


def supporting(client, case_id, document_id, text, source="financial_disclosure",
               relationship="supplements", confirmed="true"):
    return client.post(f"/api/cases/{case_id}/supporting-documents",
                       data={"related_document_id": document_id, "source_type": source,
                             "relationship": relationship, "confirmed": confirmed},
                       files={"file": ("support.pdf", pdf(text), "application/pdf")})


def lifecycle(client, case_id):
    response = client.get(f"/api/cases/{case_id}/lifecycle")
    assert response.status_code == 200, response.text
    return response.json()


def test_both_document_uploads_reject_a_mismatched_media_type_before_extraction(client):
    case_id = create_case(client)
    agreement = upload_agreement(client, case_id, "Processing fee: INR 3000")
    mislabeled = {"file": ("wrong.pdf", pdf("Processing fee: INR 0"), "image/png")}
    assert client.post("/api/documents", data={"case_id": case_id}, files=mislabeled).status_code == 415
    response = client.post(f"/api/cases/{case_id}/supporting-documents", files=mislabeled, data={
        "related_document_id": agreement["id"], "source_type": "financial_disclosure",
        "relationship": "supplements", "confirmed": "true",
    })
    assert response.status_code == 415
    client.delete(f"/api/cases/{case_id}")


def test_save_conversion_rolls_back_case_documents_and_support_together(client, monkeypatch):
    case_id = create_case(client)
    original = upload_agreement(client, case_id, "Processing fee: INR 3000")
    revised = upload_agreement(client, case_id, "Processing fee: INR 0", original["id"])
    support = supporting(client, case_id, revised["id"], "Processing fee: INR 500").json()["document"]

    def fail_revision(_event):
        with sqlite3.connect(main.store.path) as separate_reader:
            assert separate_reader.execute("SELECT count(*) FROM cases WHERE case_id=?", (case_id,)).fetchone() == (0,)
        raise RuntimeError("simulated storage failure")

    with monkeypatch.context() as failure:
        failure.setattr(main.store, "save_revision_event", fail_revision)
        with pytest.raises(RuntimeError, match="simulated storage failure"):
            client.post(f"/api/cases/{case_id}/save")
    assert main.store.get_case(case_id) is None
    assert case_id in main.temporary_cases
    assert client.get(f"/api/cases/{case_id}/supporting-documents/{support['id']}/file").status_code == 200
    assert client.post(f"/api/cases/{case_id}/save").status_code == 200
    assert case_id not in main.temporary_cases
    assert client.get(f"/api/cases/{case_id}/supporting-documents/{support['id']}/file").status_code == 200


def test_failed_saved_agreement_upload_leaves_no_document_or_evidence(client, monkeypatch):
    case_id = create_case(client, "saved")
    original = upload_agreement(client, case_id, "Processing fee: INR 3000")

    def fail_evidence(_evidence):
        raise RuntimeError("simulated evidence write failure")

    with monkeypatch.context() as failure:
        failure.setattr(main.store, "save_evidence", fail_evidence)
        with pytest.raises(RuntimeError, match="simulated evidence write failure"):
            upload_agreement(client, case_id, "Processing fee: INR 0", original["id"])
    assert main.store.get_case(case_id).active_document_id == original["id"]
    assert [item.document_id for item in main.store.list_documents(case_id)] == [original["id"]]
    assert len(main.store.list_evidence(case_id)) == 1
    assert main.store.list_revision_events(case_id) == []
    assert upload_agreement(client, case_id, "Processing fee: INR 0", original["id"])["version"] == 2


def test_supporting_documents_preserve_agreement_lineage_and_show_dual_source_evidence(client):
    case_id = create_case(client)
    original = upload_agreement(client, case_id, "Processing fee: INR 3000\nLoan principal: INR 100000")
    active = upload_agreement(client, case_id,
                              "Processing fee: INR 0\nLoan principal: INR 100000\nInterest rate: 12%",
                              original["id"])
    disclosure_text = "Processing fee waived for eligible borrowers.\nLoan principal: INR 100000\nAPR: 16%"
    response = supporting(client, case_id, active["id"], disclosure_text)
    assert response.status_code == 200, response.text
    support = response.json()["document"]
    assert support["confirmation_status"] == "user_confirmed"
    assert support["related_document_id"] == active["id"]
    assert support["page_count"] == 1
    assert supporting(client, case_id, active["id"], disclosure_text).json() == {
        "document": support, "duplicate": True,
    }

    state = lifecycle(client, case_id)
    fee = next(item for item in state["comparisons"] if item["category"] == "processing_fee")
    assert (fee["status"], fee["agreement_value"], fee["supporting_value"]) == ("CONDITIONAL", "0", "0")
    assert fee["evidence"]["text"] == "Processing fee waived for eligible borrowers."
    assert fee["evidence"]["page"] == fee["agreement_evidence"]["page"] == 1
    assert fee["evidence"]["bbox"] == [4, 5, 8, 9]
    assert fee["evidence"]["document_id"] == support["id"]
    assert fee["evidence"]["document_hash"] == support["sha256"]
    assert fee["agreement_evidence"]["document_id"] == active["id"]
    assert fee["agreement_evidence"]["document_version"] == 2
    comparisons = {item["category"]: item for item in state["comparisons"]}
    assert comparisons["principal"]["status"] == "MATCHES"
    assert comparisons["interest_rate"]["status"] == "MISSING"
    assert comparisons["interest_rate"]["evidence"] is None
    assert comparisons["apr"]["status"] == "MISSING"
    assert comparisons["apr"]["agreement_evidence"] is None
    assert [event["document_id"] for event in state["timeline"]] == [original["id"], active["id"], support["id"]]

    # An older version remains an explicit, independent comparison reference.
    historical = supporting(client, case_id, original["id"], "Processing fee: INR 1000")
    assert historical.status_code == 200, historical.text
    historical_id = historical.json()["document"]["id"]
    historical_fee = next(item for item in lifecycle(client, case_id)["comparisons"]
                          if item["document_id"] == historical_id and item["category"] == "processing_fee")
    assert (historical_fee["status"], historical_fee["agreement_value"]) == ("DIFFERS", "3000")
    case = client.get(f"/api/cases/{case_id}").json()
    assert case["case"]["active_document_id"] == active["id"]
    assert {item["id"] for item in case["documents"]} == {original["id"], active["id"]}
    assert len(case["revisions"]) == 1

    wrong_case = create_case(client)
    original_path = f"supporting-documents/{support['id']}/file"
    assert client.get(f"/api/cases/{wrong_case}/{original_path}").status_code == 404
    file_response = client.get(f"/api/cases/{case_id}/{original_path}")
    assert file_response.content == pdf(disclosure_text)
    assert file_response.headers["cache-control"] == "no-store"
    client.delete(f"/api/cases/{case_id}")
    client.delete(f"/api/cases/{wrong_case}")


@pytest.mark.parametrize(("agreement_text", "expected_gap"), [
    ("Loan principal: INR 100000\nNet disbursement: INR 100000", "3000"),
    ("Loan principal: INR 100000\nSanctioned amount: INR 100000", None),
    ("Loan principal: INR 100000\nDisbursed amount: INR 100000", None),
    ("Loan principal: INR 100000\nNet disbursement: INR 100000 for eligible borrowers.", None),
])
def test_disbursement_requires_comparable_basis_and_does_not_attribute_a_gap(client, agreement_text, expected_gap):
    case_id = create_case(client)
    active = upload_agreement(client, case_id, f"{agreement_text}\nProcessing fee: INR 0")
    response = supporting(client, case_id, active["id"], "Amount credited: INR 97000",
                          source="disbursement_receipt", relationship="records_event")
    assert response.status_code == 200, response.text
    rows = lifecycle(client, case_id)["comparisons"]
    observed = next(row for row in rows if row["status"] == "OBSERVED")
    assert (observed["category"], observed["supporting_value"]) == ("net_disbursement", "97000")
    assert observed["evidence"]["text"] == "Amount credited: INR 97000"
    gap = next((row for row in rows if row["status"] == "UNEXPLAINED_DIFFERENCE"), None)
    if expected_gap:
        assert gap["difference"] == expected_gap
        assert gap["comparison_category"] == "net_disbursement"
        assert gap["agreement_evidence"]["text"] == "Net disbursement: INR 100000"
    else:
        assert gap is None
    assert all(row["category"] != "processing_fee" for row in rows)
    client.delete(f"/api/cases/{case_id}")


def test_unposted_or_ambiguous_receipt_stays_in_review(client):
    case_id = create_case(client)
    agreement = upload_agreement(client, case_id, "Net disbursement: INR 100000")
    response = supporting(client, case_id, agreement["id"], "Expected net disbursement: INR 97000",
                          source="disbursement_receipt", relationship="records_event")
    assert response.status_code == 200, response.text
    assert [item["status"] for item in lifecycle(client, case_id)["comparisons"]] == ["NEEDS_REVIEW"]
    client.delete(f"/api/cases/{case_id}")


def test_confirmation_roles_and_case_scope_are_enforced(client):
    case_id, other_case = create_case(client), create_case(client)
    active = upload_agreement(client, case_id, "Processing fee: INR 1000")
    other = upload_agreement(client, other_case, "Processing fee: INR 0")
    text = "Processing fee: INR 100"
    assert supporting(client, case_id, other["id"], text).status_code == 404
    assert supporting(client, case_id, active["id"], text, confirmed="false").status_code == 422
    assert supporting(client, case_id, active["id"], text, source="loan_agreement").status_code == 422
    assert supporting(client, case_id, active["id"], text, relationship="clarifies").status_code == 422
    assert supporting(client, case_id, active["id"], "Processing fee: INR 1000").status_code == 409
    assert lifecycle(client, case_id)["documents"] == []
    client.delete(f"/api/cases/{case_id}")
    client.delete(f"/api/cases/{other_case}")


def test_temporary_evidence_expires_and_saved_evidence_round_trips(client, monkeypatch):
    case_id = create_case(client)
    active = upload_agreement(client, case_id, "Processing fee: INR 0")
    text = "Processing fee waived."
    response = supporting(client, case_id, active["id"], text, source="written_clarification", relationship="clarifies")
    assert response.status_code == 200, response.text
    support = response.json()["document"]
    assert main.store.get_case(case_id) is None
    before = lifecycle(client, case_id)
    assert client.post(f"/api/cases/{case_id}/save").status_code == 200
    assert case_id not in main.temporary_cases
    monkeypatch.setattr(main, "store", SQLiteStore(main.store.path))
    assert lifecycle(client, case_id) == before
    original_path = f"/api/cases/{case_id}/supporting-documents/{support['id']}/file"
    assert client.get(original_path).content == pdf(text)
    assert client.delete(f"/api/documents/{active['id']}?case_id={case_id}").json() == {"deleted": True}
    assert lifecycle(client, case_id)["documents"] == []
    assert client.get(original_path).status_code == 404
    client.delete(f"/api/cases/{case_id}")

    temporary_id = create_case(client)
    active = upload_agreement(client, temporary_id, "Processing fee: INR 100")
    assert supporting(client, temporary_id, active["id"], text).status_code == 200
    now = time.monotonic()
    main.temporary_cases[temporary_id]["last_accessed"] = now - main.TEMPORARY_CASE_TTL_SECONDS - 1
    assert main._purge_expired_temporary_cases(now) == [temporary_id]
    assert client.get(f"/api/cases/{temporary_id}/lifecycle").status_code == 404


@pytest.mark.parametrize(("agreement_text", "receipt_text", "status"), [
    ("Disbursed amount: INR 100000", "Disbursed amount: INR 97000", "OBSERVED"),
    ("Net disbursement: INR 100000", "Amount credited: INR 97000\nStatus: Pending", "NEEDS_REVIEW"),
    ("Net disbursement: INR 100000", "Amount credited: INR 97000\nStatus: Refunded", "NEEDS_REVIEW"),
])
def test_receipt_requires_completed_status_and_explicit_net_basis(client, agreement_text, receipt_text, status):
    case_id = create_case(client)
    agreement = upload_agreement(client, case_id, agreement_text)
    response = supporting(client, case_id, agreement["id"], receipt_text,
                          source="disbursement_receipt", relationship="records_event")
    assert response.status_code == 200, response.text
    assert [row["status"] for row in lifecycle(client, case_id)["comparisons"]] == [status]
    client.delete(f"/api/cases/{case_id}")


def test_receipt_expected_and_observed_values_remain_separate(client):
    case_id = create_case(client)
    agreement = upload_agreement(client, case_id, "Net disbursement: INR 100000")
    response = supporting(client, case_id, agreement["id"],
                          "Expected net disbursement: INR 99000\nAmount credited: INR 97000",
                          source="disbursement_receipt", relationship="records_event")
    assert response.status_code == 200, response.text
    rows = lifecycle(client, case_id)["comparisons"]
    assert [(row["receipt_amount_kind"], row["supporting_value"]) for row in rows] == [
        ("expected", "99000"), ("observed", "97000"),
    ]
    assert all(row["status"] != "UNEXPLAINED_DIFFERENCE" for row in rows)
    client.delete(f"/api/cases/{case_id}")


def test_clarification_keeps_original_issue_and_append_only_events(client, monkeypatch):
    case_id = create_case(client)
    first = upload_agreement(client, case_id, "Net disbursement: INR 100000")
    receipt = supporting(client, case_id, first["id"], "Amount credited: INR 97000",
                         source="disbursement_receipt", relationship="records_event")
    assert receipt.status_code == 200, receipt.text
    gap = next(row for row in lifecycle(client, case_id)["comparisons"] if row["status"] == "UNEXPLAINED_DIFFERENCE")
    case_path = f"/api/cases/{case_id}"
    question_route = f"{case_path}/clarifications"
    created = client.post(question_route, json={"issue_id": gap["issue_id"]})
    assert created.status_code == 200, created.text
    draft = created.json()
    assert draft["state"] == "DRAFT"
    assert draft["original_issue"]["agreement_evidence"] == gap["agreement_evidence"]
    assert "3000 INR difference" in draft["events"][0]["text"]
    assert client.post(question_route, json={"issue_id": gap["issue_id"]}).json() == draft

    second = upload_agreement(client, case_id, "Net disbursement: INR 98000", first["id"])
    later = supporting(client, case_id, second["id"], "Net disbursement: INR 97500",
                       source="written_clarification", relationship="clarifies")
    existing = supporting(client, case_id, first["id"], "Net disbursement: INR 97000",
                          source="written_clarification", relationship="clarifies")
    assert later.status_code == existing.status_code == 200
    issue_path = f"{question_route}/{draft['id']}"
    events = f"{issue_path}/events"
    edited = client.post(events, json={"kind": "edited", "text": "Please send the itemized calculation."})
    assert edited.status_code == 200, edited.text
    assert [event["kind"] for event in edited.json()["events"]] == ["generated", "edited"]
    shared = client.post(events, json={"kind": "shared"}).json()
    assert shared["state"] == "PENDING_RESPONSE"
    assert shared["events"][-1]["text"] == "Please send the itemized calculation."
    assert client.post(events, json={"kind": "responded",
                                     "document_id": later.json()["document"]["id"]}).status_code == 404
    response = client.post(events, json={"kind": "responded", "text": "Breakdown received separately."})
    assert response.json()["state"] == "RESPONSE_RECORDED"

    assert client.post(f"{case_path}/save").status_code == 200
    monkeypatch.setattr(main, "store", SQLiteStore(main.store.path))
    linked = client.post(events, json={"kind": "responded", "document_id": existing.json()["document"]["id"]})
    assert linked.status_code == 200, linked.text
    history = linked.json()
    assert history["state"] == "EVIDENCE_LINKED"
    assert history["original_issue"] == draft["original_issue"]
    assert [event["kind"] for event in history["events"]] == ["generated", "edited", "shared", "responded", "responded"]
    assert lifecycle(client, case_id)["clarifications"] == [history]
    exported = client.get(f"{issue_path}/export")
    assert exported.status_code == 200
    assert "Reported shared by user" in exported.text
    assert "Net disbursement: INR 100000" in exported.text
    assert "Amount credited: INR 97000" in exported.text
    other = create_case(client)
    assert client.get(f"/api/cases/{other}/clarifications/{draft['id']}/export").status_code == 404
    assert client.delete(f"/api/documents/{first['id']}?case_id={case_id}").json() == {"deleted": True}
    assert lifecycle(client, case_id)["clarifications"] == []
    client.delete(case_path)
    client.delete(f"/api/cases/{other}")


_REPAYMENT_AGREEMENT = "\n".join((
    "Loan principal: INR 100000.",
    "Processing fee: INR 0.",
    "Principal used to calculate installments: INR 100000.",
    "Nominal annual interest rate: 12%.",
    "Repayment duration: 12 months.",
    "Repayment schedule: fixed-rate, equal monthly reducing balance; starts month 1; no grace or balloon.",
    "Installment 1 due date: 2027-01-15.",
))


def payment_receipt(client, case_id, document_id, text):
    response = supporting(client, case_id, document_id, text, "payment_receipt", "records_event")
    assert response.status_code == 200, response.text
    return response.json()


def test_payment_receipts_compare_only_to_linked_agreement_and_preserve_citations(client, monkeypatch):
    case_id = create_case(client)
    path = f"/api/cases/{case_id}"
    original = upload_agreement(client, case_id, _REPAYMENT_AGREEMENT)
    revised = upload_agreement(client, case_id, _REPAYMENT_AGREEMENT.replace("100000", "200000"), original["id"])
    match = ("Payment status: completed.\nPayment amount: INR 8,884.88.\n"
             "Installment number: 1.\nPayment date: 2027-01-16.")
    exact = payment_receipt(client, case_id, original["id"], match)["document"]
    assert payment_receipt(client, case_id, original["id"], match) == {"document": exact, "duplicate": True}
    payment_receipt(client, case_id, original["id"], "Payment amount: INR 8500\nInstallment number: 2\nStatus: Paid")
    payment_receipt(client, case_id, original["id"], "Payment amount: INR 9000\nInstallment number: 3\nStatus: Paid")

    state = lifecycle(client, case_id)
    rows = state["repayments"]["records"]
    assert [(row["status"], row["expected_amount"], row["difference"]) for row in rows] == [
        ("MATCHES", "8884.88", "0.00"), ("PARTIAL", "8884.88", "-384.88"), ("ADDITIONAL", "8884.88", "115.12"),
    ]
    assert state["comparisons"] == []
    assert rows[0]["document_id"] == exact["id"]
    assert rows[0]["evidence"]["text"] == "Payment amount: INR 8,884.88."
    assert rows[0]["evidence"]["document_hash"] == exact["sha256"]
    assert rows[0]["evidence"]["bbox"] == [4, 5, 8, 9]
    assert rows[0]["agreement_evidence"]["document_id"] == original["id"]
    assert rows[0]["agreement_evidence"]["document_version"] == 1
    assert rows[0]["payment_date"] == "2027-01-16"
    assert rows[0]["due_date"] == "2027-01-15"
    assert rows[0]["provenance"]["due_date_evidence"]["text"] == "Installment 1 due date: 2027-01-15."
    assert rows[0]["provenance"]["receipt_fields"]["installment_number"]["text"] == "Installment number: 1."
    missing = state["repayments"]["missing_evidence"]
    assert [row["installment_number"] for row in missing if row["related_document_id"] == original["id"]] == list(range(4, 13))
    revised_first = next(row for row in missing if row["related_document_id"] == revised["id"])
    assert (revised_first["status"], revised_first["expected_amount"], revised_first["due_date"]) == (
        "MISSING_EVIDENCE", "17769.76", "2027-01-15",
    )
    assert "Payment status is unknown" in revised_first["reason"]

    for issue in (rows[1], revised_first):
        draft = client.post(f"{path}/clarifications", json={"issue_id": issue["issue_id"]})
        assert draft.status_code == 200, draft.text
        assert draft.json()["original_issue"]["status"] == issue["status"]
    assert "installment 1" in draft.json()["events"][0]["text"]
    before_save = lifecycle(client, case_id)
    assert client.post(f"{path}/save").status_code == 200
    monkeypatch.setattr(main, "store", SQLiteStore(main.store.path))
    assert lifecycle(client, case_id) == before_save
    assert client.get(f"{path}/supporting-documents/{exact['id']}/file").content == pdf(match)
    assert client.delete(path).status_code == 200


@pytest.mark.parametrize(("text", "status", "number"), [
    ("Payment amount: INR 8884.88\nPayment date: 2027-01-15", "NEEDS_REVIEW", None),
    ("Payment amount: INR 8884.88\nInstallment number: 1 or 2", "NEEDS_REVIEW", None),
    ("Payment amount: INR 8884.88\nInstallment number: 1\nInstallment number: 2", "NEEDS_REVIEW", None),
    ("Payment amount: INR 8884.88\nPayment amount: INR 400\nInstallment number: 1", "NEEDS_REVIEW", 1),
    ("Payment amount: INR 8884.88\nInstallment number: 1\nPayment date: 2027-02-29", "NEEDS_REVIEW", 1),
    ("Payment amount: INR 8884.88\nInstallment number: 1\nPayment status: Pending", "NEEDS_REVIEW", 1),
    ("Payment amount: INR 8884.88\nInstallment number: 1\nPayment has been refunded.", "NEEDS_REVIEW", 1),
    ("Payment amount: INR 8884.88\nInstallment number: 1\nTransaction was charged back.", "NEEDS_REVIEW", 1),
    ("Payment amount: INR 8884.88\nInstallment number: 1\nPayment date: 2027-01-15\nPayment date: 2027-01-16", "NEEDS_REVIEW", 1),
    ("Payment amount: INR 8884.88\nInstallment number: 13", "NEEDS_REVIEW", 13),
])
def test_payment_receipt_ambiguity_never_becomes_a_comparison(client, text, status, number):
    case_id = create_case(client)
    agreement = upload_agreement(client, case_id, _REPAYMENT_AGREEMENT)
    payment_receipt(client, case_id, agreement["id"], f"{text}\nPayment status: Completed")
    repayments = lifecycle(client, case_id)["repayments"]
    row, = repayments["records"]
    assert (row["status"], row["installment_number"], row["difference"]) == (status, number, None)
    assert len(repayments["missing_evidence"]) == 12
    client.delete(f"/api/cases/{case_id}")


def test_receipt_without_completed_status_retains_quote_for_review(client):
    case_id = create_case(client)
    agreement = upload_agreement(client, case_id, _REPAYMENT_AGREEMENT)
    payment_receipt(client, case_id, agreement["id"], "Payment amount: INR 8884.88\nInstallment number: 1")
    row, = lifecycle(client, case_id)["repayments"]["records"]
    assert row["status"] == "NEEDS_REVIEW"
    assert row["amount"] is None
    assert row["difference"] is None
    assert row["evidence"]["text"] == "Payment amount: INR 8884.88"
    client.delete(f"/api/cases/{case_id}")


def test_receipt_conflicts_do_not_double_count_or_cross_case_boundaries(client):
    case_id = create_case(client)
    other_case = create_case(client)
    original = upload_agreement(client, case_id, _REPAYMENT_AGREEMENT)
    revised = upload_agreement(client, case_id, _REPAYMENT_AGREEMENT.replace("100000", "200000"), original["id"])
    other = upload_agreement(client, other_case, "Loan principal: INR 100000.")
    text = "Payment amount: INR 8884.88\nInstallment number: 1\nPayment status: Completed"
    a = payment_receipt(client, case_id, original["id"], text)["document"]["id"]
    b = payment_receipt(client, case_id, original["id"], text.replace("8884.88", "4000"))["document"]["id"]
    c = payment_receipt(client, case_id, revised["id"], text)["document"]["id"]
    assert supporting(client, case_id, other["id"], text, "payment_receipt", "records_event").status_code == 404
    payment_receipt(client, other_case, other["id"], text)

    repayments = lifecycle(client, case_id)["repayments"]
    by_id = {row["document_id"]: row for row in repayments["records"]}
    assert set(by_id) == {a, b, c}
    assert all(row["status"] == "NEEDS_REVIEW" and row["difference"] is None for row in by_id.values())
    assert set(by_id[a]["provenance"]["conflicting_document_ids"]) == {b, c}
    assert by_id[b]["provenance"]["conflicting_document_ids"] == [a]
    assert by_id[c]["provenance"]["conflicting_document_ids"] == [a]
    assert len(repayments["missing_evidence"]) == 24
    uncomparable, = lifecycle(client, other_case)["repayments"]["records"]
    assert uncomparable["status"] == "UNCOMPARABLE"
    assert uncomparable["provenance"]["conflicting_document_ids"] == []
    assert uncomparable["amount"] == "8884.88"
    client.delete(f"/api/cases/{case_id}")
    client.delete(f"/api/cases/{other_case}")
