"""SQLite-backed case store for locally retained VaadaCheck records.

The caller must explicitly provide the database path. Uploaded document bytes
may be retained as SQLite blobs; no paths supplied by a user are opened.
Schema versioning is applied by ``SQLiteStore.initialize`` on every startup.
"""
from __future__ import annotations

import json
import os
import sqlite3
import stat
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseRecord(Record):
    case_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
    selected_language: str = "auto"
    privacy_mode: str = "temporary"
    active_document_id: str | None = None
    status: str = "draft"
    confirmed_claim_ids: list[str] = Field(default_factory=list)
    current_verification_run_id: str | None = None
    understanding_state: str = "not_checked"


class FinancialClaim(Record):
    claim_id: str = Field(default_factory=lambda: str(uuid4()))
    case_id: str
    category: str
    original_text: str
    normalized_value: str | None = None
    unit: str | None = None
    currency: str | None = None
    comparison_operator: str | None = None
    condition: str | None = None
    negated: bool = False
    source_reference: dict[str, Any] = Field(default_factory=dict)
    confirmed: bool = False
    revision_number: int = 1
    extraction_method: str = "local_rules"
    ambiguity_indicators: list[str] = Field(default_factory=list)


class DocumentVersion(Record):
    document_id: str = Field(default_factory=lambda: str(uuid4()))
    case_id: str
    document_family_id: str = Field(default_factory=lambda: str(uuid4()))
    version_number: int = 1
    sha256: str
    filename: str
    page_count: int
    extraction_status: str = "complete"
    uploaded_at: datetime = Field(default_factory=_now)
    parent_document_id: str | None = None
    source_document_type: str = "loan_agreement"
    extracted_text: str = ""


class ClauseEvidence(Record):
    evidence_id: str = Field(default_factory=lambda: str(uuid4()))
    case_id: str
    document_id: str
    page_number: int
    original_text: str
    heading: str | None = None
    clause_number: str | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    bounding_box: tuple[float, float, float, float] | None = None
    extraction_method: str = "pdf_text"
    ocr_uncertainty: float | None = None
    normalized_term_references: list[str] = Field(default_factory=list)


class VerificationFinding(Record):
    finding_id: str = Field(default_factory=lambda: str(uuid4()))
    case_id: str
    related_claim_ids: list[str] = Field(default_factory=list)
    related_evidence_ids: list[str] = Field(default_factory=list)
    document_id: str | None = None
    term_category: str | None = None
    status: str
    normalized_promise: str | None = None
    normalized_document_term: str | None = None
    normalized_document_unit: str | None = None
    evidence_excerpt: dict[str, Any] | None = None
    claim_revision: int | None = None
    explanation: str
    financial_difference: str | None = None
    conditions: list[str] = Field(default_factory=list)
    clarification_recommendation: str | None = None
    dependency_references: list[str] = Field(default_factory=list)


class UnderstandingCheck(Record):
    check_id: str = Field(default_factory=lambda: str(uuid4()))
    case_id: str
    finding_id: str
    document_id: str
    asked_question: str
    expected_understanding: str
    question_type: str = "amount"
    actual_user_response: str | None = None
    response_transcript: str | None = None
    evaluation_result: str = "NOT_CHECKED"
    explanation: str | None = None
    invalidated: bool = False
    created_at: datetime = Field(default_factory=_now)


class RevisionEvent(Record):
    revision_event_id: str = Field(default_factory=lambda: str(uuid4()))
    case_id: str
    previous_document_id: str
    new_document_id: str
    changed_terms: list[dict[str, Any]] = Field(default_factory=list)
    resolved_findings: list[str] = Field(default_factory=list)
    unchanged_findings: list[str] = Field(default_factory=list)
    new_findings: list[str] = Field(default_factory=list)
    invalidated_check_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_now)


M = TypeVar("M", bound=Record)


class SQLiteStore:
    """Small scoped data vault; callers control the on-disk location."""

    SCHEMA_VERSION = 1

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path).expanduser().resolve()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == "posix":
            try:
                descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                current_mode = stat.S_IMODE(self.path.stat().st_mode)
                if current_mode & 0o077:
                    self.path.chmod(current_mode & 0o600)
            else:
                os.close(descriptor)
        self._transaction_connection: ContextVar[sqlite3.Connection | None] = ContextVar(
            "vaadacheck_sqlite_transaction", default=None)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA secure_delete = ON")
        return connection

    @contextmanager
    def connection(self):
        active = self._transaction_connection.get()
        if active is not None:
            yield active
        else:
            with closing(self._connect()) as db, db:
                yield db

    @contextmanager
    def transaction(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            token = self._transaction_connection.set(db)
            try:
                yield
            finally:
                self._transaction_connection.reset(token)

    def initialize(self) -> None:
        """Create or migrate the schema. Current schema version: 1."""
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS schema_meta (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    version INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                    uploaded_at TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    content BLOB
                );
                CREATE INDEX IF NOT EXISTS documents_case_idx ON documents(case_id, uploaded_at);
                CREATE TABLE IF NOT EXISTS claims (
                    claim_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS claims_case_idx ON claims(case_id);
                CREATE TABLE IF NOT EXISTS evidence (
                    evidence_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                    document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS evidence_doc_idx ON evidence(document_id);
                CREATE TABLE IF NOT EXISTS findings (
                    finding_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                    document_id TEXT REFERENCES documents(document_id) ON DELETE CASCADE,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS findings_case_idx ON findings(case_id);
                CREATE TABLE IF NOT EXISTS understanding_checks (
                    check_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                    finding_id TEXT NOT NULL REFERENCES findings(finding_id) ON DELETE CASCADE,
                    document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS checks_case_idx ON understanding_checks(case_id);
                CREATE TABLE IF NOT EXISTS revision_events (
                    revision_event_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
                    previous_document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
                    new_document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS revisions_case_idx ON revision_events(case_id);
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
            row = db.execute("SELECT version FROM schema_meta WHERE singleton=1").fetchone()
            if row is None:
                db.execute("INSERT OR IGNORE INTO schema_meta(singleton, version) VALUES(1, ?)", (self.SCHEMA_VERSION,))
            elif row["version"] > self.SCHEMA_VERSION:
                raise RuntimeError("Database schema is newer than this application.")

    def probe(self) -> bool:
        """Confirm the configured database is readable and the schema exists."""
        with self.connection() as db:
            db.execute("SELECT version FROM schema_meta WHERE singleton=1").fetchone()
            db.execute("SELECT 1").fetchone()
        return True

    @staticmethod
    def _dump(record: Record) -> str:
        return json.dumps(record.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _load(model: type[M], row: sqlite3.Row) -> M:
        return model.model_validate_json(row["payload"])

    @staticmethod
    def _require_same_case(db: sqlite3.Connection, case_id: str, table: str, key: str, value: str) -> None:
        row = db.execute(f"SELECT case_id FROM {table} WHERE {key}=?", (value,)).fetchone()
        if row is None or row["case_id"] != case_id:
            raise ValueError(f"{key} does not belong to case {case_id}.")

    def create_case(self, record: CaseRecord | None = None, **fields: Any) -> CaseRecord:
        case = record or CaseRecord(**fields)
        payload = self._dump(case)
        with self.connection() as db:
            db.execute("INSERT INTO cases VALUES(?,?,?,?)", (case.case_id, case.created_at.isoformat(), case.updated_at.isoformat(), payload))
        return case

    def get_case(self, case_id: str) -> CaseRecord | None:
        with self.connection() as db:
            row = db.execute("SELECT payload FROM cases WHERE case_id=?", (case_id,)).fetchone()
        return CaseRecord.model_validate_json(row["payload"]) if row else None

    def list_cases(self) -> list[CaseRecord]:
        with self.connection() as db:
            rows = db.execute("SELECT payload FROM cases ORDER BY created_at DESC").fetchall()
        return [CaseRecord.model_validate_json(row["payload"]) for row in rows]

    def delete_case(self, case_id: str) -> bool:
        with self.connection() as db:
            cursor = db.execute("DELETE FROM cases WHERE case_id=?", (case_id,))
        return cursor.rowcount > 0

    def save_case(self, case: CaseRecord) -> CaseRecord:
        case.updated_at = _now()
        with self.connection() as db:
            if case.active_document_id:
                self._require_same_case(db, case.case_id, "documents", "document_id", case.active_document_id)
            for claim_id in case.confirmed_claim_ids:
                self._require_same_case(db, case.case_id, "claims", "claim_id", claim_id)
            cursor = db.execute("UPDATE cases SET updated_at=?, payload=? WHERE case_id=?", (case.updated_at.isoformat(), self._dump(case), case.case_id))
        if cursor.rowcount == 0:
            raise KeyError(case.case_id)
        return case

    def _save_record(self, table: str, key: str, record: Record, *, content: bytes | None = None) -> None:
        case_id = getattr(record, "case_id")
        payload = self._dump(record)
        if table == "documents":
            with self.connection() as db:
                cursor = db.execute("INSERT INTO documents(document_id,case_id,uploaded_at,payload,content) VALUES(?,?,?,?,?) ON CONFLICT(document_id) DO UPDATE SET payload=excluded.payload, content=excluded.content WHERE documents.case_id=excluded.case_id", (getattr(record, key), case_id, getattr(record, "uploaded_at").isoformat(), payload, content))
        else:
            with self.connection() as db:
                cursor = db.execute(f"INSERT INTO {table}({key},case_id,payload) VALUES(?,?,?) ON CONFLICT({key}) DO UPDATE SET payload=excluded.payload WHERE {table}.case_id=excluded.case_id", (getattr(record, key), case_id, payload))
        if cursor.rowcount == 0:
            raise ValueError(f"{key} is already owned by another case.")

    def save_claim(self, claim: FinancialClaim) -> FinancialClaim:
        self._save_record("claims", "claim_id", claim)
        return claim

    def save_document(self, document: DocumentVersion, content: bytes | None = None) -> DocumentVersion:
        if document.parent_document_id:
            parent = self.get_document(document.case_id, document.parent_document_id)
            if parent is None:
                raise ValueError("Parent document must belong to the same case.")
        self._save_record("documents", "document_id", document, content=content)
        return document

    def read_document_content(self, case_id: str, document_id: str) -> bytes | None:
        with self.connection() as db:
            row = db.execute("SELECT content FROM documents WHERE case_id=? AND document_id=?", (case_id, document_id)).fetchone()
        if row is None:
            return None
        return row["content"]

    def save_evidence(self, evidence: ClauseEvidence) -> ClauseEvidence:
        with self.connection() as db:
            self._require_same_case(db, evidence.case_id, "documents", "document_id", evidence.document_id)
            cursor = db.execute("INSERT INTO evidence(evidence_id,case_id,document_id,payload) VALUES(?,?,?,?) ON CONFLICT(evidence_id) DO UPDATE SET payload=excluded.payload WHERE evidence.case_id=excluded.case_id AND evidence.document_id=excluded.document_id", (evidence.evidence_id, evidence.case_id, evidence.document_id, self._dump(evidence)))
        if cursor.rowcount == 0:
            raise ValueError("evidence_id is already owned by another case or document.")
        return evidence

    def save_finding(self, finding: VerificationFinding) -> VerificationFinding:
        with self.connection() as db:
            if finding.document_id:
                self._require_same_case(db, finding.case_id, "documents", "document_id", finding.document_id)
            for claim_id in finding.related_claim_ids:
                self._require_same_case(db, finding.case_id, "claims", "claim_id", claim_id)
            for evidence_id in finding.related_evidence_ids:
                self._require_same_case(db, finding.case_id, "evidence", "evidence_id", evidence_id)
        self._save_record("findings", "finding_id", finding)
        return finding

    def save_understanding_check(self, check: UnderstandingCheck) -> UnderstandingCheck:
        with self.connection() as db:
            self._require_same_case(db, check.case_id, "findings", "finding_id", check.finding_id)
            self._require_same_case(db, check.case_id, "documents", "document_id", check.document_id)
            cursor = db.execute("INSERT INTO understanding_checks(check_id,case_id,finding_id,document_id,payload) VALUES(?,?,?,?,?) ON CONFLICT(check_id) DO UPDATE SET payload=excluded.payload WHERE understanding_checks.case_id=excluded.case_id AND understanding_checks.finding_id=excluded.finding_id AND understanding_checks.document_id=excluded.document_id", (check.check_id, check.case_id, check.finding_id, check.document_id, self._dump(check)))
        if cursor.rowcount == 0:
            raise ValueError("check_id is already owned by another case or dependency.")
        return check

    def save_revision_event(self, event: RevisionEvent) -> RevisionEvent:
        with self.connection() as db:
            self._require_same_case(db, event.case_id, "documents", "document_id", event.previous_document_id)
            self._require_same_case(db, event.case_id, "documents", "document_id", event.new_document_id)
            db.execute("INSERT INTO revision_events VALUES(?,?,?,?,?,?)", (event.revision_event_id, event.case_id, event.previous_document_id, event.new_document_id, event.created_at.isoformat(), self._dump(event)))
        return event

    def get_document(self, case_id: str, document_id: str) -> DocumentVersion | None:
        with self.connection() as db:
            row = db.execute("SELECT payload FROM documents WHERE case_id=? AND document_id=?", (case_id, document_id)).fetchone()
        return DocumentVersion.model_validate_json(row["payload"]) if row else None

    def _list(self, model: type[M], table: str, case_id: str, *, document_id: str | None = None) -> list[M]:
        with self.connection() as db:
            if document_id is None:
                rows = db.execute(f"SELECT payload FROM {table} WHERE case_id=?", (case_id,)).fetchall()
            else:
                rows = db.execute(f"SELECT payload FROM {table} WHERE case_id=? AND document_id=?", (case_id, document_id)).fetchall()
        return [model.model_validate_json(row["payload"]) for row in rows]

    def list_documents(self, case_id: str) -> list[DocumentVersion]:
        with self.connection() as db:
            rows = db.execute("SELECT payload FROM documents WHERE case_id=? ORDER BY uploaded_at", (case_id,)).fetchall()
        return [DocumentVersion.model_validate_json(row["payload"]) for row in rows]

    def list_claims(self, case_id: str) -> list[FinancialClaim]:
        return self._list(FinancialClaim, "claims", case_id)

    def list_evidence(self, case_id: str, document_id: str | None = None) -> list[ClauseEvidence]:
        return self._list(ClauseEvidence, "evidence", case_id, document_id=document_id)

    def list_findings(self, case_id: str) -> list[VerificationFinding]:
        return self._list(VerificationFinding, "findings", case_id)

    def clear_findings(self, case_id: str, document_id: str | None = None) -> int:
        """Clear stale results and their dependent teach-back checks before rerun."""
        with self.connection() as db:
            if document_id is None:
                cursor = db.execute("DELETE FROM findings WHERE case_id=?", (case_id,))
            else:
                cursor = db.execute("DELETE FROM findings WHERE case_id=? AND document_id=?", (case_id, document_id))
        return cursor.rowcount

    def list_understanding_checks(self, case_id: str) -> list[UnderstandingCheck]:
        return self._list(UnderstandingCheck, "understanding_checks", case_id)

    def list_revision_events(self, case_id: str) -> list[RevisionEvent]:
        with self.connection() as db:
            rows = db.execute("SELECT payload FROM revision_events WHERE case_id=? ORDER BY created_at", (case_id,)).fetchall()
        return [RevisionEvent.model_validate_json(row["payload"]) for row in rows]

    def delete_document(self, case_id: str, document_id: str) -> bool:
        with self.connection() as db:
            cursor = db.execute("DELETE FROM documents WHERE case_id=? AND document_id=?", (case_id, document_id))
            if cursor.rowcount == 0:
                return False
            row = db.execute("SELECT payload FROM cases WHERE case_id=?", (case_id,)).fetchone()
            case = CaseRecord.model_validate_json(row["payload"])
            if case.active_document_id == document_id:
                case.active_document_id = None
                case.current_verification_run_id = None
                case.understanding_state = "not_checked"
                case.updated_at = _now()
                db.execute("UPDATE cases SET updated_at=?, payload=? WHERE case_id=?",
                           (case.updated_at.isoformat(), self._dump(case), case_id))
            return True
