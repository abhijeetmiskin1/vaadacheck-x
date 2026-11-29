"""Case-scoped supporting evidence and deterministic lifecycle comparisons."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from functools import wraps
from threading import RLock
from uuid import NAMESPACE_URL, uuid4, uuid5
from weakref import WeakSet

from anyio import to_thread
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from persistence import SQLiteStore
from revision import DocumentTerm


class SourceType(str, Enum):
    FINANCIAL_DISCLOSURE = "financial_disclosure"
    SANCTION_LETTER = "sanction_letter"
    DISBURSEMENT_RECEIPT = "disbursement_receipt"
    WRITTEN_CLARIFICATION = "written_clarification"


class Relationship(str, Enum):
    SUPPLEMENTS = "supplements"
    RECORDS_EVENT = "records_event"
    CLARIFIES = "clarifies"


_RELATIONSHIPS = {
    SourceType.FINANCIAL_DISCLOSURE: Relationship.SUPPLEMENTS,
    SourceType.SANCTION_LETTER: Relationship.SUPPLEMENTS,
    SourceType.DISBURSEMENT_RECEIPT: Relationship.RECORDS_EVENT,
    SourceType.WRITTEN_CLARIFICATION: Relationship.CLARIFIES,
}
_SOURCE_LABELS = {
    SourceType.FINANCIAL_DISCLOSURE: "Financial disclosure added",
    SourceType.SANCTION_LETTER: "Sanction letter added",
    SourceType.DISBURSEMENT_RECEIPT: "Disbursement receipt added",
    SourceType.WRITTEN_CLARIFICATION: "Written clarification added",
}
_DISBURSEMENT_KEYS = {"disbursed_amount", "net_disbursement"}
_EXPECTED = re.compile(
    r"\b(?:expected|scheduled|proposed|estimated|planned|will be|to be|may be)\b|"
    r"(?:अपेक्षित|प्रस्तावित|संभावित|होगी|होगा)", re.I,
)
_NOT_OBSERVED = re.compile(r"\b(?:pending|failed|reversed|cancel[le]+d|not|no)\b|(?:रद्द|लंबित|विफल|नहीं)", re.I)
_UNPOSTED_STATUS = re.compile(
    r"^\s*(?:(?:transaction|payment|disbursement)\s+)?(?:status|state)\s*[:=-]?\s*"
    r"(?:pending|failed|reversed|cancel[le]+d|declined|awaiting|not (?:posted|credited|completed))\b"
    r"|^\s*स्थिति\s*[:=-]?\s*(?:रद्द|लंबित|विफल)", re.I,
)
_STATE_KEY = "lifecycle_documents"
_CLARIFICATIONS_KEY = "lifecycle_clarifications"
_ACTIONABLE_STATUSES = {"MISSING", "CONDITIONAL", "NEEDS_REVIEW", "DIFFERS", "UNEXPLAINED_DIFFERENCE"}
_case_mutex = RLock()
_initialized_stores: WeakSet[SQLiteStore] = WeakSet()


class SupportingDocument(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    sha256: str
    source_type: SourceType
    relationship: Relationship
    related_document_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    pages: list[dict]
    content_type: str

    def public(self) -> dict:
        return self.model_dump(mode="json", exclude={"pages", "content_type"}) | {
            "page_count": len(self.pages), "confirmation_status": "user_confirmed",
        }


class ClarificationEventKind(str, Enum):
    GENERATED = "generated"
    EDITED = "edited"
    SHARED = "shared"
    RESPONDED = "responded"


class ClarificationRequest(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    issue_id: str = Field(min_length=1, max_length=80)
    original_issue: dict
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ClarificationEvent(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    kind: ClarificationEventKind
    text: str
    document_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ClarificationSeed(BaseModel):
    issue_id: str = Field(min_length=1, max_length=80)


class ClarificationUpdate(BaseModel):
    kind: ClarificationEventKind
    text: str | None = Field(default=None, max_length=4000)
    document_id: str | None = Field(default=None, max_length=80)


def serialize_lifecycle_case(endpoint):
    """Coordinate support uploads with changes to case storage or agreement ownership."""
    @wraps(endpoint)
    def synchronized(*args, **kwargs):
        with _case_mutex:
            return endpoint(*args, **kwargs)
    return synchronized


@contextmanager
def _lifecycle_db(store: SQLiteStore):
    with closing(store._connect()) as db:
        with _case_mutex:
            if store not in _initialized_stores:
                with db:
                    db.executescript("""
                        CREATE TABLE IF NOT EXISTS supporting_documents (
                            document_id TEXT PRIMARY KEY,
                            case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                            related_document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
                            source_type TEXT NOT NULL,
                            sha256 TEXT NOT NULL,
                            created_at TEXT NOT NULL,
                            payload TEXT NOT NULL,
                            content BLOB NOT NULL,
                            UNIQUE(case_id, related_document_id, source_type, sha256)
                        );
                        CREATE TABLE IF NOT EXISTS clarification_requests (
                            clarification_id TEXT PRIMARY KEY,
                            case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                            related_document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
                            issue_id TEXT NOT NULL,
                            payload TEXT NOT NULL,
                            UNIQUE(case_id, issue_id)
                        );
                        CREATE TABLE IF NOT EXISTS clarification_events (
                            event_id TEXT PRIMARY KEY,
                            clarification_id TEXT NOT NULL REFERENCES clarification_requests(clarification_id) ON DELETE CASCADE,
                            payload TEXT NOT NULL
                        );
                        CREATE INDEX IF NOT EXISTS clarification_event_idx ON clarification_events(clarification_id);
                    """)
                _initialized_stores.add(store)
        with db:
            yield db


def _save_document(db: sqlite3.Connection, case_id: str, record: SupportingDocument, content: bytes) -> None:
    # The scoped SELECT also makes validation and insertion one SQL operation.
    cursor = db.execute("""
        INSERT INTO supporting_documents
            (document_id, case_id, related_document_id, source_type, sha256, created_at, payload, content)
        SELECT ?, ?, ?, ?, ?, ?, ?, ?
          FROM documents WHERE case_id = ? AND document_id = ?
    """, (record.id, case_id, record.related_document_id, record.source_type.value, record.sha256,
          record.created_at.isoformat(), record.model_dump_json(), content, case_id, record.related_document_id))
    if cursor.rowcount == 0:
        raise HTTPException(404, "The selected agreement is unavailable in this case.")


def persist_temporary_lifecycle(store: SQLiteStore, case_id: str, state: dict) -> None:
    entries = state.get(_STATE_KEY, {})
    clarifications = state.get(_CLARIFICATIONS_KEY, {})
    if not (entries or clarifications):
        return
    with _lifecycle_db(store) as db:
        for record, content in entries.values():
            _save_document(db, case_id, record, content)
        for request, events in clarifications.values():
            _insert_clarification(db, case_id, request)
            for event in events:
                _insert_event(db, request.id, event)


def remove_temporary_lifecycle_for_agreement(state: dict, document_id: str) -> None:
    entries = state.get(_STATE_KEY, {})
    for identifier, (record, _) in list(entries.items()):
        if record.related_document_id == document_id:
            del entries[identifier]
    clarifications = state.get(_CLARIFICATIONS_KEY, {})
    for identifier, (request, _) in list(clarifications.items()):
        if request.original_issue["related_document_id"] == document_id:
            del clarifications[identifier]


def _documents(runtime, case_id: str) -> list[SupportingDocument]:
    state = runtime.temporary_cases.get(case_id)
    if state is not None:
        return [record for record, _ in state.get(_STATE_KEY, {}).values()]
    with _lifecycle_db(runtime.store) as db:
        rows = db.execute(
            "SELECT payload FROM supporting_documents WHERE case_id = ? ORDER BY created_at, document_id",
            (case_id,),
        ).fetchall()
    return [SupportingDocument.model_validate_json(row["payload"]) for row in rows]


def _duplicate(runtime, case_id: str, document_id: str, source_type: SourceType, digest: str) -> SupportingDocument | None:
    state = runtime.temporary_cases.get(case_id)
    if state is not None:
        return next((record for record, _ in state.get(_STATE_KEY, {}).values()
                     if (record.related_document_id, record.source_type, record.sha256)
                     == (document_id, source_type, digest)), None)
    with _lifecycle_db(runtime.store) as db:
        row = db.execute("""
            SELECT payload FROM supporting_documents
             WHERE case_id = ? AND related_document_id = ? AND source_type = ? AND sha256 = ?
        """, (case_id, document_id, source_type.value, digest)).fetchone()
    return SupportingDocument.model_validate_json(row["payload"]) if row else None


def _content(runtime, case_id: str, document_id: str) -> tuple[str, bytes] | None:
    state = runtime.temporary_cases.get(case_id)
    if state is not None:
        entry = state.get(_STATE_KEY, {}).get(document_id)
        return (entry[0].content_type, entry[1]) if entry else None
    with _lifecycle_db(runtime.store) as db:
        row = db.execute("SELECT payload, content FROM supporting_documents WHERE case_id = ? AND document_id = ?",
                         (case_id, document_id)).fetchone()
    return (SupportingDocument.model_validate_json(row["payload"]).content_type, row["content"]) if row else None


def _require_case(runtime, case_id: str):
    case = runtime._get_case(case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    return case


def _require_agreement(runtime, case_id: str, document_id: str) -> dict:
    _require_case(runtime, case_id)
    agreement = runtime._find_document(case_id, document_id)
    if agreement is None or agreement.get("source_document_type", "loan_agreement") != "loan_agreement":
        raise HTTPException(404, "The selected agreement is unavailable in this case.")
    return agreement


def _store_upload(runtime, case_id: str, record: SupportingDocument, content: bytes) -> SupportingDocument:
    state = runtime.temporary_cases.get(case_id)
    if state is not None:
        state.setdefault(_STATE_KEY, {})[record.id] = (record, content)
        return record
    try:
        with _lifecycle_db(runtime.store) as db:
            _save_document(db, case_id, record, content)
    except sqlite3.IntegrityError:
        # Another process can complete an identical saved upload while extraction is running.
        duplicate = _duplicate(runtime, case_id, record.related_document_id, record.source_type, record.sha256)
        if duplicate is not None:
            return duplicate
        _require_agreement(runtime, case_id, record.related_document_id)
        raise
    return record


@serialize_lifecycle_case
def _check_upload(runtime, case_id: str, document_id: str, source_type: SourceType,
                  digest: str) -> SupportingDocument | None:
    agreement = _require_agreement(runtime, case_id, document_id)
    if agreement["sha256"] == digest:
        raise HTTPException(409, "This file is already the linked agreement.")
    return _duplicate(runtime, case_id, document_id, source_type, digest)


@serialize_lifecycle_case
def _commit_upload(runtime, case_id: str, record: SupportingDocument, data: bytes) -> SupportingDocument:
    duplicate = _check_upload(runtime, case_id, record.related_document_id, record.source_type, record.sha256)
    return duplicate or _store_upload(runtime, case_id, record, data)


def _reliable(term: DocumentTerm) -> bool:
    return (term.evidence is not None and term.confidence >= 0.75
            and term.value is not None and term.unit is not None)


def _status(agreement: DocumentTerm | None, support: DocumentTerm | None) -> tuple[str, str]:
    if agreement is None:
        return "MISSING", "The linked agreement has no extracted term in this category."
    if support is None:
        return "MISSING", "The supporting document has no extracted term in this category."
    if min(agreement.confidence, support.confidence) < 0.75:
        return "NEEDS_REVIEW", "The source is unclear or contains competing values."
    if agreement.condition or support.condition:
        return "CONDITIONAL", "At least one source states a condition. Review when it applies."
    if not (_reliable(agreement) and _reliable(support)):
        return "NEEDS_REVIEW", "Both sources need a readable value and unit for comparison."
    if (agreement.unit, agreement.timing, agreement.collection_method) != (
            support.unit, support.timing, support.collection_method):
        return "NEEDS_REVIEW", "The extracted unit, timing, or collection method differs between sources."
    if agreement.value == support.value:
        return "MATCHES", "Both sources state the same comparable term."
    return "DIFFERS", "The two sources state different comparable terms."


def _row(runtime, category: str, status: str, explanation: str, support_doc: dict, agreement_doc: dict,
         agreement: DocumentTerm | None, support: DocumentTerm | None) -> dict:
    issue_id = (_issue_id(support_doc["id"], category) if status in _ACTIONABLE_STATUSES else None)
    return {
        "category": category, "status": status, "explanation": explanation, "issue_id": issue_id,
        "document_id": support_doc["id"], "related_document_id": agreement_doc["id"],
        "agreement_value": str(agreement.value) if agreement and agreement.value is not None else None,
        "supporting_value": str(support.value) if support and support.value is not None else None,
        "unit": (support.unit if support else None) or (agreement.unit if agreement else None),
        "agreement_unit": agreement.unit if agreement else None, "supporting_unit": support.unit if support else None,
        "agreement_condition": agreement.condition if agreement else None,
        "supporting_condition": support.condition if support else None,
        "agreement_timing": agreement.timing if agreement else None,
        "supporting_timing": support.timing if support else None,
        "agreement_collection": agreement.collection_method if agreement else None,
        "supporting_collection": support.collection_method if support else None,
        "evidence": runtime._term_evidence(support_doc, support) if support else None,
        "agreement_evidence": runtime._term_evidence(agreement_doc, agreement) if agreement else None,
    }


def _receipt_terms(runtime, document: dict, *, expected: bool) -> dict:
    pages = [
        page | {"text": "\n".join(line for line in page["text"].splitlines() if bool(_EXPECTED.search(line)) == expected)}
        for page in document["pages"]
    ]
    return {term.key: term for term in runtime._document_terms(document | {"pages": pages})
            if term.key in _DISBURSEMENT_KEYS}


def _money_on_receipt(term: DocumentTerm) -> bool:
    return (_reliable(term) and not term.condition and term.unit == "INR"
            and isinstance(term.value, Decimal) and term.value.is_finite() and term.value >= 0)


def _receipt_rows(runtime, support_doc: dict, agreement_doc: dict, agreement_terms: dict) -> list[dict]:
    actual_terms = _receipt_terms(runtime, support_doc, expected=False)
    expected_terms = _receipt_terms(runtime, support_doc, expected=True)
    unposted = any(_UNPOSTED_STATUS.search(line) for page in support_doc["pages"]
                   for line in page["text"].splitlines())
    rows = []
    for category in sorted(actual_terms.keys() | expected_terms.keys()):
        agreement = agreement_terms.get(category)
        expected = expected_terms.get(category)
        actual = actual_terms.get(category)
        if expected:
            rows.append(_row(runtime, category, "NEEDS_REVIEW",
                             "This receipt line states an expected amount. Check for the completed disbursement.",
                             support_doc, agreement_doc, agreement, expected)
                        | {"receipt_amount_kind": "expected",
                           "issue_id": _issue_id(support_doc["id"], f"expected:{category}")})
        if actual is None:
            continue
        if unposted or not _money_on_receipt(actual) or _NOT_OBSERVED.search(actual.evidence.text):
            rows.append(_row(runtime, category, "NEEDS_REVIEW",
                             "Check the original receipt for a completed disbursement amount.",
                             support_doc, agreement_doc, agreement, actual))
            continue
        rows.append(_row(runtime, category, "OBSERVED", "The receipt records this disbursement amount.",
                         support_doc, agreement_doc, agreement, actual) | {"receipt_amount_kind": "observed"})
        if not (category == "net_disbursement" and agreement and _money_on_receipt(agreement)
                and (agreement.timing, agreement.collection_method) == (actual.timing, actual.collection_method)
                and (expected is None or (_money_on_receipt(expected) and expected.value == agreement.value))):
            continue
        difference = agreement.value - actual.value
        if difference:
            rows.append(_row(runtime, "unexplained_difference", "UNEXPLAINED_DIFFERENCE",
                             "The agreement and receipt give different amounts on the same basis. "
                             "These amounts alone do not identify the reason for the difference.",
                             support_doc, agreement_doc, agreement, actual)
                        | {"difference": str(abs(difference)), "comparison_category": category,
                           "issue_id": _issue_id(support_doc["id"], f"unexplained_difference:{category}")})
    return rows


def _comparison(runtime, record: SupportingDocument, agreement_doc: dict, agreement_terms: dict) -> list[dict]:
    support_doc = {"id": record.id, "sha256": record.sha256, "pages": record.pages}
    if record.source_type == SourceType.DISBURSEMENT_RECEIPT:
        return _receipt_rows(runtime, support_doc, agreement_doc, agreement_terms)
    terms = {term.key: term for term in runtime._document_terms(support_doc)}
    categories = terms.keys()
    if record.source_type == SourceType.FINANCIAL_DISCLOSURE:
        categories = categories | agreement_terms.keys()
    rows = []
    for category in sorted(categories):
        agreement = agreement_terms.get(category)
        support = terms.get(category)
        status, explanation = _status(agreement, support)
        rows.append(_row(runtime, category, status, explanation, support_doc, agreement_doc, agreement, support))
    return rows


def _timeline(runtime, case, documents: list[SupportingDocument]) -> list[dict]:
    case_id = case.case_id
    if case_id in runtime.temporary_cases:
        agreements = [
            (item["id"], item.get("version", 1), item.get("uploaded_at", case.created_at))
            for item in runtime.temporary_documents.values()
            if item["case_id"] == case_id and item.get("source_document_type", "loan_agreement") == "loan_agreement"
        ]
    else:
        agreements = [(item.document_id, item.version_number, item.uploaded_at)
                      for item in runtime.store.list_documents(case_id) if item.source_document_type == "loan_agreement"]
    events = [{
        "kind": "agreement_revised" if version > 1 else "agreement_uploaded",
        "label": f"Agreement version {version} uploaded", "created_at": created_at, "document_id": document_id,
    } for document_id, version, created_at in agreements]
    events.extend({
        "kind": "supporting_document_added", "label": _SOURCE_LABELS[record.source_type],
        "created_at": record.created_at, "document_id": record.id,
    } for record in documents)
    for event in events:
        if isinstance(event["created_at"], datetime):
            event["created_at"] = event["created_at"].isoformat()
    return sorted(events, key=lambda item: item["created_at"])



def _issue_id(document_id: str, category: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"vaadacheck:lifecycle:{document_id}:{category}"))


def _comparison_snapshot(runtime, case_id: str, documents: list[SupportingDocument]) -> tuple[list[dict], list[dict]]:
    comparisons, warnings = [], []
    agreements: dict = {}

    def warn(record: SupportingDocument, category: str, explanation: str):
        warnings.append({
            "issue_id": _issue_id(record.id, category), "category": category, "status": "NEEDS_REVIEW",
            "document_id": record.id, "related_document_id": record.related_document_id,
            "explanation": f"{record.name}: {explanation}",
        })

    for record in documents:
        if record.related_document_id not in agreements:
            agreement = runtime._find_document(case_id, record.related_document_id)
            if agreement:
                agreements[record.related_document_id] = (
                    agreement, {term.key: term for term in runtime._document_terms(agreement)},
                )
        linked = agreements.get(record.related_document_id)
        if linked is None:
            warn(record, "unavailable_agreement", "The linked agreement is unavailable.")
            continue
        rows = _comparison(runtime, record, *linked)
        comparisons.extend(rows)
        if not any(row["evidence"] for row in rows):
            warn(record, "unreadable_financial_terms", "No applicable financial terms were extracted.")
        if any(page.get("method") == "unreadable" for page in record.pages):
            warn(record, "unreadable_pages", "At least one page could not be read.")
    return comparisons, warnings


def _get_lifecycle(runtime, case_id: str) -> dict:
    case = _require_case(runtime, case_id)
    documents = _documents(runtime, case_id)
    comparisons, warnings = _comparison_snapshot(runtime, case_id, documents)
    return {
        "documents": [document.public() for document in documents], "comparisons": comparisons,
        "timeline": _timeline(runtime, case, documents),
        "warnings": [warning["explanation"] for warning in warnings], "warning_issues": warnings,
        "clarifications": [_public_clarification(request, events)
                           for request, events in _list_clarifications(runtime, case_id)],
    }


def _insert_clarification(db: sqlite3.Connection, case_id: str, request: ClarificationRequest) -> None:
    cursor = db.execute("""
        INSERT INTO clarification_requests(clarification_id, case_id, related_document_id, issue_id, payload)
        SELECT ?, ?, ?, ?, ? FROM documents WHERE case_id = ? AND document_id = ?
    """, (request.id, case_id, request.original_issue["related_document_id"], request.issue_id,
          request.model_dump_json(), case_id, request.original_issue["related_document_id"]))
    if cursor.rowcount == 0:
        raise HTTPException(404, "The agreement for this clarification is unavailable in this case.")


def _insert_event(db: sqlite3.Connection, clarification_id: str, event: ClarificationEvent) -> None:
    db.execute("INSERT INTO clarification_events(event_id, clarification_id, payload) VALUES(?, ?, ?)",
               (event.id, clarification_id, event.model_dump_json()))


def _list_clarifications(runtime, case_id: str, *, db: sqlite3.Connection | None = None) -> list[tuple]:
    state = runtime.temporary_cases.get(case_id)
    if state is not None:
        return list(state.get(_CLARIFICATIONS_KEY, {}).values())
    if db is None:
        with _lifecycle_db(runtime.store) as connection:
            return _list_clarifications(runtime, case_id, db=connection)
    rows = db.execute("""
        SELECT requests.payload AS request, events.payload AS event
          FROM clarification_requests AS requests
          JOIN clarification_events AS events ON requests.clarification_id = events.clarification_id
         WHERE requests.case_id = ?
         ORDER BY requests.rowid, events.rowid
    """, (case_id,)).fetchall()
    records = {}
    for row in rows:
        request = ClarificationRequest.model_validate_json(row["request"])
        if request.id not in records:
            records[request.id] = (request, [])
        records[request.id][1].append(ClarificationEvent.model_validate_json(row["event"]))
    return list(records.values())


def _public_clarification(request: ClarificationRequest, events: list[ClarificationEvent]) -> dict:
    latest = events[-1]
    state = {
        ClarificationEventKind.GENERATED: "DRAFT", ClarificationEventKind.EDITED: "DRAFT",
        ClarificationEventKind.SHARED: "PENDING_RESPONSE", ClarificationEventKind.RESPONDED: "RESPONSE_RECORDED",
    }[latest.kind]
    if latest.kind == ClarificationEventKind.RESPONDED and latest.document_id:
        state = "EVIDENCE_LINKED"
    return request.model_dump(mode="json") | {
        "state": state, "issue_state": "EVIDENCE_LINKED" if state == "EVIDENCE_LINKED" else "PENDING",
        "events": [event.model_dump(mode="json") for event in events],
    }


def _require_clarification(runtime, case_id: str, clarification_id: str, *, db=None) -> tuple:
    entry = next(((request, events) for request, events in _list_clarifications(runtime, case_id, db=db)
                  if request.id == clarification_id), None)
    if entry is None:
        raise HTTPException(404, "Clarification not found in this case.")
    return entry


def _find_issue(runtime, case_id: str, issue_id: str) -> dict:
    comparisons, warnings = _comparison_snapshot(runtime, case_id, _documents(runtime, case_id))
    issue = next((item for item in comparisons + warnings if item["issue_id"] == issue_id), None)
    if issue is not None and issue["category"] != "unavailable_agreement":
        return issue | {"source": "supporting_document"}
    case = runtime.get_case(case_id)
    finding = next((item for item in case["findings"] if item["finding_id"] == issue_id
                    and item["status"] != "MATCHED"), None)
    if finding is None:
        raise HTTPException(404, "Clarification issue not found in this case.")
    return finding | {"issue_id": issue_id, "source": "verification",
                      "related_document_id": case["case"]["active_document_id"]}


def _generated_question(issue: dict) -> str:
    category = issue.get("comparison_category", issue["category"] or "loan terms").replace("_", " ")
    if issue["category"] in {"unreadable_financial_terms", "unreadable_pages"}:
        return ("Could you provide a clear, complete copy of the supporting document and point to the pages "
                "that explain the financial terms for this loan?")
    if issue["status"] == "UNEXPLAINED_DIFFERENCE":
        return (
            f"The linked agreement lists {issue['agreement_value']} INR for {category} and the receipt lists "
            f"{issue['supporting_value']} INR. Could you explain the {issue['difference']} INR difference "
            "in writing and provide an itemized breakdown or a reference to the relevant clauses?"
        )
    if issue["status"] == "DIFFERS" and issue["unit"] == "INR":
        return (f"The linked agreement lists {issue['agreement_value']} INR for {category} and the supporting "
                f"document lists {issue['supporting_value']} INR. Could you confirm the amount that applies "
                "in writing and point to the relevant clauses?")
    return (f"Could you confirm in writing which {category} terms apply to this loan, including any amounts, "
            "conditions, and collection timing, and point to the relevant clauses?")


def _seed_clarification(runtime, case_id: str, issue_id: str) -> dict:
    _require_case(runtime, case_id)
    previous = next(((request, events) for request, events in _list_clarifications(runtime, case_id)
                     if request.issue_id == issue_id), None)
    if previous is not None:
        return _public_clarification(*previous)
    issue = _find_issue(runtime, case_id, issue_id)
    _require_agreement(runtime, case_id, issue["related_document_id"])
    request = ClarificationRequest(issue_id=issue_id, original_issue=issue)
    event = ClarificationEvent(kind=ClarificationEventKind.GENERATED, text=_generated_question(issue))
    state = runtime.temporary_cases.get(case_id)
    if state is not None:
        state.setdefault(_CLARIFICATIONS_KEY, {})[request.id] = (request, [event])
    else:
        with _lifecycle_db(runtime.store) as db:
            db.execute("BEGIN IMMEDIATE")
            previous = next(((record, events) for record, events in _list_clarifications(runtime, case_id, db=db)
                             if record.issue_id == issue_id), None)
            if previous is not None:
                return _public_clarification(*previous)
            _insert_clarification(db, case_id, request)
            _insert_event(db, request.id, event)
    return _public_clarification(request, [event])


def _updated_event(runtime, case_id: str, request: ClarificationRequest, events: list[ClarificationEvent],
                   payload: ClarificationUpdate) -> ClarificationEvent:
    text = (payload.text or "").strip()
    if payload.kind == ClarificationEventKind.GENERATED:
        raise HTTPException(422, "The original question is generated when the clarification is created.")
    if payload.kind != ClarificationEventKind.RESPONDED and payload.document_id is not None:
        raise HTTPException(422, "A source document can be linked to a response.")
    if payload.kind == ClarificationEventKind.SHARED:
        if text:
            raise HTTPException(422, "Edit the draft before recording that it was shared.")
        text = next(event.text for event in reversed(events)
                    if event.kind in {ClarificationEventKind.GENERATED, ClarificationEventKind.EDITED})
    if payload.kind == ClarificationEventKind.EDITED and not text:
        raise HTTPException(422, "Enter the edited question.")
    if payload.kind == ClarificationEventKind.RESPONDED:
        if not (text or payload.document_id):
            raise HTTPException(422, "Enter the response or link a written clarification.")
        if payload.document_id and not any(
            record.id == payload.document_id and record.source_type == SourceType.WRITTEN_CLARIFICATION
            and record.related_document_id == request.original_issue["related_document_id"]
            for record in _documents(runtime, case_id)
        ):
            raise HTTPException(404, "The written clarification must be linked to the same agreement in this case.")
    return ClarificationEvent(kind=payload.kind, text=text, document_id=payload.document_id)


def _record_event(runtime, case_id: str, clarification_id: str, payload: ClarificationUpdate) -> dict:
    _require_case(runtime, case_id)
    if case_id in runtime.temporary_cases:
        request, events = _require_clarification(runtime, case_id, clarification_id)
        events.append(_updated_event(runtime, case_id, request, events, payload))
        return _public_clarification(request, events)
    with _lifecycle_db(runtime.store) as db:
        db.execute("BEGIN IMMEDIATE")
        request, events = _require_clarification(runtime, case_id, clarification_id, db=db)
        event = _updated_event(runtime, case_id, request, events, payload)
        _insert_event(db, request.id, event)
    return _public_clarification(request, events + [event])


def _export_clarification(request: ClarificationRequest, events: list[ClarificationEvent]) -> str:
    issue = request.original_issue
    lines = ["VaadaCheck X clarification", "",
             f"Issue: {issue.get('category') or 'Loan terms'} ({issue['status']})",
             issue.get("explanation") or "", f"Reference: {request.issue_id}", ""]
    for label, field in (("Agreement", "agreement_evidence"), ("Source", "evidence")):
        evidence = issue.get(field)
        if evidence:
            lines.extend((f"{label} — page {evidence['page']}, document {evidence['document_id']}",
                          evidence["text"], ""))
    for event in events:
        label = "Reported shared by user" if event.kind == ClarificationEventKind.SHARED else event.kind.value.title()
        lines.extend((f"{label} — {event.created_at.isoformat()}", event.text))
        if event.document_id:
            lines.append(f"Written clarification document: {event.document_id}")
        lines.append("")
    return "\n".join(lines)

def install_lifecycle(app: FastAPI, runtime) -> Callable[[str], dict]:
    with _lifecycle_db(runtime.store):
        pass

    @app.get("/api/cases/{case_id}/lifecycle")
    @serialize_lifecycle_case
    def get_lifecycle(case_id: str) -> dict:
        return _get_lifecycle(runtime, case_id)

    @app.post("/api/cases/{case_id}/supporting-documents")
    async def upload_supporting_document(
        case_id: str, file: UploadFile = File(...), source_type: SourceType = Form(...),
        relationship: Relationship = Form(...), related_document_id: str = Form(...),
        confirmed: str = Form(...),
    ) -> dict:
        if confirmed.strip().lower() != "true":
            raise HTTPException(422, "Confirm the supporting document type and its relationship to the agreement.")
        if relationship != _RELATIONSHIPS[source_type]:
            raise HTTPException(422, "The selected relationship does not apply to this document type.")
        content_type = file.content_type
        if content_type not in runtime.ALLOWED_TYPES:
            raise HTTPException(415, "Upload a PDF, JPEG, or PNG document.")
        data = await file.read(runtime.MAX_UPLOAD + 1)
        if len(data) > runtime.MAX_UPLOAD:
            raise HTTPException(413, "The document must be 12 MB or smaller.")
        digest = hashlib.sha256(data).hexdigest()
        duplicate = await to_thread.run_sync(_check_upload, runtime, case_id, related_document_id, source_type, digest)
        if duplicate:
            return {"document": duplicate.public(), "duplicate": True}
        if content_type == "application/pdf":
            text, pages = await to_thread.run_sync(runtime.extract_pdf, data, limiter=runtime.document_worker)
        else:
            filetype = "jpeg" if content_type == "image/jpeg" else "png"
            text, pages = await to_thread.run_sync(runtime.extract_image, data, filetype, limiter=runtime.document_worker)
        if not text:
            raise HTTPException(422, "No readable text was found. Upload a clearer copy or retake unreadable pages.")
        record = SupportingDocument(name=(file.filename or "Supporting document")[:120], sha256=digest,
                                    source_type=source_type, relationship=relationship, pages=pages,
                                    content_type=content_type, related_document_id=related_document_id)
        saved = await to_thread.run_sync(_commit_upload, runtime, case_id, record, data)
        return {"document": saved.public(), "duplicate": saved.id != record.id}

    @app.get("/api/cases/{case_id}/supporting-documents/{document_id}/file")
    @serialize_lifecycle_case
    def get_supporting_document_file(case_id: str, document_id: str) -> Response:
        _require_case(runtime, case_id)
        entry = _content(runtime, case_id, document_id)
        if entry is None:
            raise HTTPException(404, "Supporting document not found in this case.")
        declared_type, content = entry
        signatures = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n",
                      "image/jpeg": b"\xff\xd8\xff"}
        if not content.startswith(signatures[declared_type]):
            raise HTTPException(415, "The stored document type is not supported for preview.")
        return Response(content=content, media_type=declared_type,
                        headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff",
                                 "Cache-Control": "no-store"})


    @app.post("/api/cases/{case_id}/clarifications")
    @serialize_lifecycle_case
    def create_clarification(case_id: str, payload: ClarificationSeed) -> dict:
        return _seed_clarification(runtime, case_id, payload.issue_id)

    @app.post("/api/cases/{case_id}/clarifications/{clarification_id}/events")
    @serialize_lifecycle_case
    def update_clarification(case_id: str, clarification_id: str, payload: ClarificationUpdate) -> dict:
        return _record_event(runtime, case_id, clarification_id, payload)

    @app.get("/api/cases/{case_id}/clarifications/{clarification_id}/export")
    @serialize_lifecycle_case
    def export_clarification(case_id: str, clarification_id: str) -> Response:
        _require_case(runtime, case_id)
        request, events = _require_clarification(runtime, case_id, clarification_id)
        return Response(content=_export_clarification(request, events), media_type="text/plain",
                        headers={"Content-Disposition": 'attachment; filename="clarification.txt"',
                                 "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})

    return get_lifecycle
