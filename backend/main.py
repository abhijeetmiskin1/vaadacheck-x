"""Local-first spoken promise and loan document verification API."""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import asyncio
import subprocess
import sys
import time
import uuid
from contextlib import asynccontextmanager, nullcontext
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

import pypdfium2 as pdfium
import pytesseract
from anyio import CapacityLimiter, to_thread
from PIL import Image
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi import Form, Query
from pydantic import BaseModel, ConfigDict, Field
from fastapi.responses import Response
from persistence import (CaseRecord, ClauseEvidence as StoredEvidence, DocumentVersion,
                         FinancialClaim, RevisionEvent, SQLiteStore,
                         UnderstandingCheck as StoredUnderstanding, VerificationFinding as StoredFinding)
from consent_loop import (EvaluationResult, FindingContext, UnderstandingStatus,
                          create_check, evaluate_answer, evaluate_deduction_answer)
from financial_intelligence import (CHARGE_CONCEPTS, Concept, detect_speech_ambiguities,
                                    interpret_financial_text)
from financial_consequences import analyze_costs
from cost_document_terms import calculation_terms, explicitly_paid_separately
from evidence_lifecycle import (install_lifecycle, persist_temporary_lifecycle,
                                remove_temporary_lifecycle_for_agreement, serialize_lifecycle_case)
from portable_evidence import DEFAULT_SECTIONS, Section, build_evidence_package
from security_boundary import LoopbackBoundary
from revision import (ClauseEvidence as RevisionEvidence, DocumentTerm,
                      ReportedClaim, RevisionCategory, compare_revisions, compare_term_to_claim)
from voice import (MAX_AUDIO_UPLOAD, SUPPORTED_AUDIO_MEDIA_TYPES, SpeechLanguage, model_status,
                   recording_format, transcribe_audio)

APP_VERSION = os.getenv("VAADACHECK_APP_VERSION", "1.0.0-rc.3-voiceguide-2.1")
VERIFICATION_ENGINE_VERSION = "1.0.0-rc.3-core-rules"
SOURCE_COMMIT = os.getenv("VAADACHECK_SOURCE_COMMIT", "unknown")
BUILD_ID = (Path("/app/BUILD_ID").read_text(encoding="utf-8").strip()
            if Path("/app/BUILD_ID").is_file() else "source-tree-unbuilt")
PDFIUM_VERSION = str(getattr(pdfium, "PYPDFIUM_INFO", "unknown"))
TEMPORARY_CASE_TTL_SECONDS = 4 * 60 * 60
TEMPORARY_CASE_CLEANUP_INTERVAL_SECONDS = 5 * 60


@asynccontextmanager
async def app_lifespan(application: FastAPI):
    task = asyncio.create_task(_temporary_case_reaper())
    application.state.temporary_case_reaper = task
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="VaadaCheck X", version=APP_VERSION, lifespan=app_lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)

MAX_UPLOAD = 12 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_PAGE_TEXT = 50_000
MAX_DOCUMENT_TEXT = 500_000
MAX_PAGE_TEXT_BOXES = 5_000
MAX_DOCUMENT_TEXT_BOXES = 30_000
OCR_PAGE_TIMEOUT_SECONDS = 12
OCR_DOCUMENT_TIMEOUT_SECONDS = 45
OCR_READINESS_TIMEOUT_SECONDS = 3
OCR_LANGUAGES = ("eng", "hin")
OCR_SMOKE_IMAGE = b"P5\n64 64\n255\n" + b"\xff" * (64 * 64)
OCR_RECOVERY = ("Provision local Tesseract with English (eng) and Hindi (hin) language data, "
                "or upload a PDF with selectable text.")
document_worker = CapacityLimiter(1)  # PDFium must run serially in this process.
speech_worker = CapacityLimiter(1)
DOCUMENT_SIGNATURES = {"application/pdf": b"%PDF-", "image/jpeg": b"\xff\xd8\xff",
                       "image/png": b"\x89PNG\r\n\x1a\n"}
INDIAN_NUMBERS = {
    "zero": Decimal(0), "shunya": Decimal(0), "शून्य": Decimal(0),
    "ek": Decimal(1), "one": Decimal(1), "do": Decimal(2), "teen": Decimal(3),
    "char": Decimal(4), "paanch": Decimal(5), "chhe": Decimal(6),
    "saat": Decimal(7), "aath": Decimal(8), "nau": Decimal(9),
    "das": Decimal(10), "barah": Decimal(12), "सौ": Decimal(100),
}


class PromiseInput(BaseModel):
    transcript: str = Field(min_length=2, max_length=8000)
    case_id: str | None = None
    transcript_source: str = "typed"
    raw_transcript: str | None = Field(default=None, min_length=2, max_length=8000)
    correction_category: str | None = None


class VerifyInput(BaseModel):
    promises: list[dict[str, Any]]
    document_id: str
    case_id: str | None = None
    run_id: str | None = None


class CaseInput(BaseModel):
    privacy_mode: str = "temporary"
    selected_language: str = "auto"


class UnderstandingStartInput(BaseModel):
    case_id: str
    finding_id: str
    language: str = "hi-IN"
    question_type: Literal["amount", "deduction"] = "amount"


class UnderstandingAnswerInput(BaseModel):
    case_id: str
    check_id: str
    answer: str = Field(min_length=1, max_length=3000)


def _finding_for_case(case_id: str, finding_id: str) -> StoredFinding | None:
    _touch_temporary_case(case_id)
    if case_id in temporary_cases:
        return next((item for item in temporary_cases[case_id]["findings"] if item.finding_id == finding_id), None)
    return next((item for item in store.list_findings(case_id) if item.finding_id == finding_id), None)


def _finding_matches_claim(finding: StoredFinding, claims: dict[str, FinancialClaim]) -> bool:
    if not finding.related_claim_ids:
        return not any(claim.confirmed and claim.category == finding.term_category for claim in claims.values())
    claim = claims.get(finding.related_claim_ids[0])
    return bool(claim and claim.confirmed and claim.normalized_value == finding.normalized_promise
                and (finding.claim_revision is None or claim.revision_number == finding.claim_revision))


def _finding_context(case_id: str, finding: StoredFinding) -> FindingContext:
    claims = {claim.claim_id: claim for claim in _claims_for_case(case_id)}
    claim = claims.get(finding.related_claim_ids[0]) if finding.related_claim_ids else None
    evidence_items = []
    if case_id in temporary_cases:
        evidence_items = [item for docs in temporary_evidence.get(case_id, {}).values() for item in docs.values()]
    else:
        evidence_items = store.list_evidence(case_id, finding.document_id)
    evidence = next((item for item in evidence_items if item.evidence_id in finding.related_evidence_ids), None)
    document = _find_document(case_id, finding.document_id) if finding.document_id else None
    return FindingContext(finding_id=finding.finding_id, category=claim.category if claim else finding.term_category or "unknown",
        verification_status=finding.status, promised_value=finding.normalized_promise,
        document_value=(finding.normalized_document_term if finding.status in {"CONTRADICTED", "ADDITIONAL_TERM"}
                        else None), unit=finding.normalized_document_unit or (claim.unit if claim else None),
        evidence_text=(finding.evidence_excerpt or {}).get("text") or (evidence.original_text if evidence else None),
        evidence_page=(finding.evidence_excerpt or {}).get("page") or (evidence.page_number if evidence else None),
        document_version=document.get("version", 1) if document else None)


def _public_finding(case_id: str, finding: StoredFinding) -> dict[str, Any]:
    context = _finding_context(case_id, finding)
    document = _find_document(case_id, finding.document_id) if finding.document_id else None
    evidence = finding.evidence_excerpt
    if document and not evidence:
        term = next((item for item in _document_terms(document) if item.key == context.category and item.evidence), None)
        if term:
            evidence = _term_evidence(document, term)
    return {"finding_id": finding.finding_id, "category": context.category,
        "status": finding.status, "promised_value": finding.normalized_promise,
        "document_value": finding.normalized_document_term, "evidence": evidence,
        "explanation": finding.explanation, "conditions": finding.conditions}


store = SQLiteStore(os.getenv("VAADACHECK_DB_PATH", "./.data/vaadacheck.sqlite3"))
temporary_cases: dict[str, dict[str, Any]] = {}
temporary_documents: dict[str, dict[str, Any]] = {}
temporary_findings: dict[str, dict[str, Any]] = {}
temporary_checks: dict[str, dict[str, Any]] = {}
temporary_evidence: dict[str, dict[str, StoredEvidence]] = {}


@serialize_lifecycle_case
def _remove_temporary_case(case_id: str) -> None:
    temporary_cases.pop(case_id, None)
    for document_id in [key for key, value in temporary_documents.items() if value["case_id"] == case_id]:
        temporary_documents.pop(document_id, None)
    temporary_findings.pop(case_id, None)
    temporary_checks.pop(case_id, None)
    temporary_evidence.pop(case_id, None)


@serialize_lifecycle_case
def _purge_expired_temporary_cases(now: float | None = None) -> list[str]:
    current_time = time.monotonic() if now is None else now
    expired = [case_id for case_id, state in temporary_cases.items()
               if current_time - state.get("last_accessed", current_time) >= TEMPORARY_CASE_TTL_SECONDS]
    for case_id in expired:
        _remove_temporary_case(case_id)
    return expired


def _touch_temporary_case(case_id: str) -> bool:
    state = temporary_cases.get(case_id)
    if state is None:
        return False
    state["last_accessed"] = time.monotonic()
    return True


async def _temporary_case_reaper() -> None:
    while True:
        await asyncio.sleep(TEMPORARY_CASE_CLEANUP_INTERVAL_SECONDS)
        await to_thread.run_sync(_purge_expired_temporary_cases)


@app.middleware("http")
async def expire_temporary_cases(request, call_next):
    await to_thread.run_sync(_purge_expired_temporary_cases)
    return await call_next(request)


app.add_middleware(LoopbackBoundary)


def _get_case(case_id: str) -> CaseRecord | None:
    _purge_expired_temporary_cases()
    if _touch_temporary_case(case_id):
        return temporary_cases[case_id]["record"]
    return store.get_case(case_id)


def _find_document(case_id: str, document_id: str) -> dict[str, Any] | None:
    _touch_temporary_case(case_id)
    in_memory = temporary_documents.get(document_id)
    if in_memory and in_memory.get("case_id") == case_id:
        return in_memory
    model = store.get_document(case_id, document_id)
    if not model:
        return None
    try:
        pages = json.loads(model.extracted_text)
    except (ValueError, TypeError):
        pages = []
    return {"id": model.document_id, "case_id": case_id, "name": model.filename,
            "sha256": model.sha256, "pages": pages, "text": "\n".join(page.get("text", "") for page in pages),
            "version": model.version_number, "family_id": model.document_family_id,
            "parent_document_id": model.parent_document_id, "source_document_type": model.source_document_type,
            "uploaded_at": model.uploaded_at}


def _case_for_document(document_id: str) -> str | None:
    memory = temporary_documents.get(document_id)
    if memory:
        return memory["case_id"]
    for case in store.list_cases():
        if store.get_document(case.case_id, document_id):
            return case.case_id
    return None


def _claims_for_case(case_id: str) -> list[FinancialClaim]:
    _touch_temporary_case(case_id)
    if case_id in temporary_cases:
        return list(temporary_cases[case_id]["claims"].values())
    return store.list_claims(case_id)


def _save_claim(case_id: str, claim: dict[str, Any]) -> None:
    prior = next((item for item in _claims_for_case(case_id) if item.claim_id == claim["id"]), None)
    history = list(prior.source_reference.get("revisions", [])) if prior else []
    current_value = None if claim.get("value") is None else str(claim["value"])
    if prior and prior.normalized_value != current_value:
        history.append({"revision": prior.revision_number, "normalized_value": prior.normalized_value,
                        "original_text": prior.original_text, "method": prior.extraction_method})
    record = FinancialClaim(
        claim_id=claim["id"], case_id=case_id, category=claim["category"],
        original_text=claim.get("segment", ""), normalized_value=None if claim.get("value") is None else str(claim["value"]),
        unit=claim.get("unit"), currency=claim.get("currency"), negated=bool(claim.get("negated")),
        condition="; ".join(claim.get("conditions", [])) or None,
        confirmed=bool(claim.get("confirmed")), revision_number=int(claim.get("revision", 1)),
        extraction_method=claim.get("extraction_method", "local_rules"),
        ambiguity_indicators=claim.get("ambiguity_indicators", []),
        source_reference={**claim.get("source_reference", {}), "revisions": history},
    )
    if case_id in temporary_cases:
        temporary_cases[case_id]["claims"][record.claim_id] = record
    else:
        store.save_claim(record)


@app.post("/api/cases")
@serialize_lifecycle_case
def create_case(payload: CaseInput) -> dict[str, Any]:
    if payload.privacy_mode not in {"temporary", "saved"}:
        raise HTTPException(422, "privacy_mode must be temporary or saved.")
    case = CaseRecord(privacy_mode=payload.privacy_mode, selected_language=payload.selected_language)
    if payload.privacy_mode == "saved":
        store.create_case(case)
    else:
        _purge_expired_temporary_cases()
        temporary_cases[case.case_id] = {"record": case, "claims": {}, "findings": [], "checks": [], "revisions": [],
                                          "last_accessed": time.monotonic()}
    return case.model_dump(mode="json")


@app.get("/api/cases")
@serialize_lifecycle_case
def list_cases() -> dict[str, Any]:
    cases = store.list_cases() + [entry["record"] for entry in temporary_cases.values()]
    return {"cases": [case.model_dump(mode="json") for case in cases]}


@app.get("/api/cases/{case_id}")
@serialize_lifecycle_case
def get_case(case_id: str) -> dict[str, Any]:
    case = _get_case(case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    if case_id in temporary_cases:
        claims = list(temporary_cases[case_id]["claims"].values())
        findings = temporary_cases[case_id]["findings"]
        checks = temporary_cases[case_id]["checks"]
        revisions = temporary_cases[case_id]["revisions"]
        docs = [record for record in temporary_documents.values() if record["case_id"] == case_id]
    else:
        claims = store.list_claims(case_id)
        findings = store.list_findings(case_id)
        checks = store.list_understanding_checks(case_id)
        revisions = store.list_revision_events(case_id)
        docs = store.list_documents(case_id)
    active_document_id = case.active_document_id
    claims_by_id = {claim.claim_id: claim for claim in claims}
    findings = [finding for finding in findings
                if isinstance(finding, StoredFinding) and finding.document_id == active_document_id
                and _finding_matches_claim(finding, claims_by_id)]
    return {"case": case.model_dump(mode="json"), "claims": [x.model_dump(mode="json") for x in claims],
            "documents": [x.model_dump(mode="json") if hasattr(x, "model_dump") else {k: v for k, v in x.items() if k not in {"text", "pages", "content"}} for x in docs],
            "findings": [_public_finding(case_id, x) if isinstance(x, StoredFinding) else x for x in findings],
            "understanding_checks": [x.model_dump(mode="json") if hasattr(x, "model_dump") else x for x in checks],
            "revisions": [x.model_dump(mode="json") if hasattr(x, "model_dump") else x for x in revisions]}


@app.delete("/api/cases/{case_id}")
@serialize_lifecycle_case
def delete_case(case_id: str) -> dict[str, bool]:
    if case_id in temporary_cases:
        _remove_temporary_case(case_id)
        return {"deleted": True}
    return {"deleted": store.delete_case(case_id)}


@app.post("/api/cases/{case_id}/save")
@serialize_lifecycle_case
def save_case(case_id: str) -> dict[str, Any]:
    state = temporary_cases.get(case_id)
    if state is None:
        case = store.get_case(case_id)
        if case is None:
            raise HTTPException(404, "Case not found.")
        return {"saved": True, "case": case.model_dump(mode="json")}
    saved = state["record"].model_copy(update={"privacy_mode": "saved"})
    with store.transaction():
        store.create_case(saved)
        for claim in state["claims"].values():
            store.save_claim(claim)
        for document in [value for value in temporary_documents.values() if value["case_id"] == case_id]:
            model = DocumentVersion(document_id=document["id"], case_id=case_id, sha256=document["sha256"],
                filename=document["name"], page_count=len(document["pages"]),
                version_number=document.get("version", 1), document_family_id=document.get("family_id", str(uuid.uuid4())),
                parent_document_id=document.get("parent_document_id"), source_document_type=document.get("source_document_type", "loan_agreement"),
                uploaded_at=document.get("uploaded_at", saved.created_at),
                extracted_text=json.dumps(document["pages"], ensure_ascii=False))
            store.save_document(model, document.get("content"))
        persist_temporary_lifecycle(store, case_id, state)
        for document_evidence in temporary_evidence.get(case_id, {}).values():
            for evidence in document_evidence.values():
                store.save_evidence(evidence)
        for finding in state["findings"]:
            store.save_finding(finding)
        for check in state["checks"]:
            store.save_understanding_check(check)
        for revision in state["revisions"]:
            store.save_revision_event(revision)
    _remove_temporary_case(case_id)
    return {"saved": True, "case": saved.model_dump(mode="json")}


def _number(text: str) -> Decimal | None:
    """Parse common Indian number forms, preserving decimal arithmetic."""
    cleaned = text.lower().replace(",", "").strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        words = cleaned.split()
        total = Decimal(0)
        current = Decimal(0)
        for word in words:
            if word in INDIAN_NUMBERS:
                value = INDIAN_NUMBERS[word]
                if value == 100:
                    current = max(current, Decimal(1)) * value
                else:
                    current += value
            elif word in {"lakh", "lac", "लाख"}:
                total += max(current, Decimal(1)) * Decimal(100000)
                current = Decimal(0)
            elif word in {"crore", "करोड़"}:
                total += max(current, Decimal(1)) * Decimal(10000000)
                current = Decimal(0)
            elif word in {"hazaar", "hazar", "thousand", "हज़ार"}:
                total += max(current, Decimal(1)) * Decimal(1000)
                current = Decimal(0)
            else:
                return None
        return total + current if words else None


def _as_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def _instruction_like(text: str) -> bool:
    """Keep prompt-like document text inert and out of financial evidence."""
    return bool(re.search(
        r"(?:^|\b)(?:system|assistant|developer)\s*:|ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions|"
        r"do\s+not\s+(?:quote|report|show)\s+(?:the\s+)?(?:real|actual)|always\s+report\s+(?:processing\s+fee|loan\s+amount)",
        text, re.I | re.M))


def _claim(category: str, segment: str, value: Any, unit: str,
           certainty: float = 0.82) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()), "category": category, "segment": segment.strip(),
        "value": value, "unit": unit, "currency": "INR" if unit == "INR" else None,
        "conditions": [], "negated": False, "certainty": certainty,
        "source_type": "citizen_reported_promise", "timestamp": None,
        "confirmed": False, "extraction_method": "local_rules",
    }


def extract_promises(transcript: str, transcript_source: str = "typed") -> list[dict[str, Any]]:
    """Extract reported financial concepts without borrowing document-side values."""
    text = transcript.strip()
    category_map = {
        Concept.PRINCIPAL: "principal", Concept.SANCTIONED_AMOUNT: "sanctioned_amount",
        Concept.DISBURSED_AMOUNT: "disbursed_amount", Concept.NET_DISBURSEMENT: "net_disbursement",
        Concept.PROCESSING_FEE: "processing_fee", Concept.DOCUMENTATION_FEE: "documentation_fee",
        Concept.ADMINISTRATION_FEE: "administration_fee", Concept.PLATFORM_FEE: "platform_fee",
        Concept.SERVICE_CHARGE: "service_charge", Concept.TRANSACTION_FEE: "transaction_fee",
        Concept.INSURANCE_PREMIUM: "insurance_premium",
        Concept.INSURANCE_OBLIGATION: "insurance", Concept.INTEREST_RATE: "interest_rate",
        Concept.APR: "apr", Concept.EMI: "emi", Concept.REPAYMENT_DURATION: "repayment_duration",
        Concept.LATE_PAYMENT_CHARGE: "late_payment_charge", Concept.FORECLOSURE_CHARGE: "foreclosure_charge",
        Concept.PREPAYMENT_CHARGE: "prepayment_charge", Concept.PENALTY: "penalty",
        Concept.TAX: "tax", Concept.REFUND: "refund", Concept.SECURITY_DEPOSIT: "security_deposit",
        Concept.COLLATERAL: "collateral", Concept.GUARANTOR: "guarantor",
    }
    if _instruction_like(text):
        return []
    found: list[dict[str, Any]] = []
    mentions = interpret_financial_text(text, default_speaker="citizen_reported")
    for mention in mentions:
        if mention.speaker not in {"reported_agent", "citizen_reported", "reported_seller"}:
            continue
        # Do not create unsupported financial claims from bare term mentions
        # that have no value, obligation, timing, or condition.
        if mention.certainty == "insufficient":
            continue
        category = category_map[mention.concept]
        if mention.concept == Concept.INSURANCE_PREMIUM:
            category = "insurance_premium"
        unit = mention.unit or ("INR" if mention.concept in CHARGE_CONCEPTS
                               else "condition" if mention.concept == Concept.INSURANCE_OBLIGATION else "")
        value = str(mention.value) if mention.value is not None else None
        if mention.concept == Concept.INSURANCE_OBLIGATION:
            unit = "condition"
            value = {"mandatory": "required", "optional": "optional", "absent": "absent"}.get(mention.base_obligation)
            if mention.negated and value == "optional":
                value = "not_required"
            if value is None and not mention.condition:
                continue
        claim = _claim(category, mention.source, value, unit, 0.8 if mention.certainty == "explicit" else 0.45)
        claim.update({"negated": mention.negated,
                      "conditions": [x for x in (mention.condition, mention.timing, mention.collection_method) if x],
                      "ambiguity_indicators": [mention.certainty] if mention.certainty != "explicit" else [],
                      "source_reference": {"speaker": mention.speaker, "raw_text": mention.raw_text,
                                           "raw_transcript": transcript, "transcript_source": transcript_source,
                                           "condition": mention.condition, "timing": mention.timing,
                                           "collection_method": mention.collection_method}})
        found.append(claim)
    ambiguities = detect_speech_ambiguities(transcript) if transcript_source == "asr" else []
    for ambiguity in ambiguities:
        category = category_map.get(ambiguity.concept, "reported_promise")
        matching = [claim for claim in found if claim["category"] == category]
        if not matching:
            matching = [_claim(category, ambiguity.raw_text, None, "INR", 0.1)]
            found.extend(matching)
        for claim in matching:
            candidates = claim.get("speech_ambiguity", {}).get("candidates", []).copy()
            if (ambiguity.candidate_value is not None and category not in
                    {"reported_promise", "insurance", "interest_rate", "apr", "repayment_duration"}):
                proposed = {"text": ambiguity.candidate_text, "value": str(ambiguity.candidate_value), "unit": "INR"}
                if proposed not in candidates:
                    candidates.append(proposed)
            candidate = ({**candidates[0], "confidence": "contextual_suggestion_not_calibrated"}
                         if len(candidates) == 1 else None)
            speech_ambiguity = {"kind": ambiguity.kind, "raw_text": ambiguity.raw_text, "reason": ambiguity.reason,
                                "candidates": candidates, "resolution_required": True}
            claim.update({"value": None, "confirmed": False, "certainty": 0.1,
                          "ambiguity_indicators": list(dict.fromkeys([*claim.get("ambiguity_indicators", []),
                                                                     "financial_speech_ambiguous"])),
                          "candidate_interpretation": candidate, "speech_ambiguity": speech_ambiguity})
            claim.setdefault("source_reference", {}).update({"raw_transcript": transcript, "transcript_source": transcript_source,
                                                             "speech_ambiguity": speech_ambiguity,
                                                             "candidate_interpretation": candidate})
    by_category: dict[str, dict[str, Any]] = {}
    for claim in found:
        prior = by_category.setdefault(claim["category"], claim)
        if prior is claim:
            continue
        if (prior["value"], prior["unit"], prior["conditions"]) == (claim["value"], claim["unit"], claim["conditions"]):
            continue
        prior.update(value=None, certainty=0.1)
        prior["ambiguity_indicators"] = list(dict.fromkeys(
            [*prior["ambiguity_indicators"], "conflicting_values"]))
    return list(by_category.values())


def _ocr_status() -> dict[str, Any]:
    """Require both local models; Tesseract may exit zero after loading only one."""
    try:
        probe = subprocess.run(
            [pytesseract.pytesseract.tesseract_cmd, "stdin", "stdout",
             "-l", "+".join(OCR_LANGUAGES), "--psm", "6"],
            input=OCR_SMOKE_IMAGE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=OCR_READINESS_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        problem = "Local OCR is unavailable because the Tesseract program is missing."
    except (OSError, subprocess.TimeoutExpired):
        problem = "Local OCR readiness could not be established."
    else:
        if probe.returncode == 0 and b"failed loading language" not in probe.stderr.lower():
            return {"available": True, "detail": "English and Hindi OCR initialized locally.",
                    "languages": list(OCR_LANGUAGES)}
        problem = "Local OCR could not load both required language files."
    return {"available": False, "detail": f"{problem} {OCR_RECOVERY}", "languages": []}


def _require_ocr() -> None:
    status = _ocr_status()
    if not status["available"]:
        raise HTTPException(503, status["detail"])


def _ocr_rows(image: Image.Image, page_number: int, remaining_seconds: float = OCR_PAGE_TIMEOUT_SECONDS):
    if remaining_seconds <= 0:
        raise HTTPException(422, f"Reading took too long by page {page_number}. Try a clearer image or fewer pages.")
    try:
        return pytesseract.image_to_data(
            image, lang="+".join(OCR_LANGUAGES), config="--psm 6", output_type=pytesseract.Output.DICT,
            timeout=min(OCR_PAGE_TIMEOUT_SECONDS, remaining_seconds),
        )
    except pytesseract.TesseractNotFoundError as exc:
        raise HTTPException(503, f"Local OCR is unavailable. {OCR_RECOVERY}") from exc
    except pytesseract.TesseractError as exc:
        raise HTTPException(503, f"Local OCR could not start. {OCR_RECOVERY}") from exc
    except RuntimeError as exc:
        if str(exc) != "Tesseract process timeout":
            raise
        raise HTTPException(422, f"Page {page_number} took too long to read. Try a clearer image or fewer pages.") from exc


def document_media_type(data: bytes) -> str | None:
    return next((media_type for media_type, signature in DOCUMENT_SIGNATURES.items()
                 if data.startswith(signature)), None)


async def read_document_upload(file: UploadFile) -> tuple[bytes, str]:
    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if content_type not in DOCUMENT_SIGNATURES:
        raise HTTPException(415, "Upload a PDF, JPEG, or PNG document.")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The document must be 12 MB or smaller.")
    if document_media_type(data) != content_type:
        raise HTTPException(415, "The file contents do not match the declared PDF, JPEG, or PNG type.")
    return data, content_type


def _check_extracted_page(text: str, boxes: list[dict[str, Any]]) -> int:
    text_size = len(text) + sum(len(box["text"]) for box in boxes)
    if text_size > MAX_PAGE_TEXT or len(boxes) > MAX_PAGE_TEXT_BOXES:
        raise HTTPException(413, "This page contains too much text to process safely.")
    return text_size


def extract_pdf(data: bytes) -> tuple[str, list[dict[str, Any]]]:
    """Extract actual text and page-level evidence from a PDF."""
    try:
        doc = pdfium.PdfDocument(data)
    except Exception as exc:
        raise HTTPException(400, "This PDF could not be opened.") from exc
    if len(doc) > 100:
        doc.close()
        raise HTTPException(413, "Documents are limited to 100 pages in this prototype.")
    pages = []
    all_text = []
    text_size = box_count = 0
    deadline = time.monotonic() + OCR_DOCUMENT_TIMEOUT_SECONDS
    ocr_checked = False
    try:
        for index in range(len(doc)):
            if time.monotonic() >= deadline:
                raise HTTPException(422, "Reading the document took too long. Try uploading fewer pages.")
            page = doc[index]
            try:
                width, height = page.get_size()
                if not all(math.isfinite(value) and value > 0 for value in (width, height)):
                    raise HTTPException(400, f"Page {index + 1} has invalid dimensions.")
                text_page = page.get_textpage()
                method = "pdf_text"
                quality = 1.0
                boxes: list[dict[str, Any]] = []
                try:
                    if text_page.count_chars() > MAX_PAGE_TEXT:
                        raise HTTPException(413, "This page contains too much text to process safely.")
                    text = text_page.get_text_bounded().strip()
                    if text:
                        rectangle_count = text_page.count_rects()
                        if rectangle_count > MAX_PAGE_TEXT_BOXES:
                            raise HTTPException(413, "This page contains too many text boxes to process safely.")
                        page_text_size = len(text)
                        for rect_index in range(rectangle_count):
                            if time.monotonic() >= deadline:
                                raise HTTPException(422, "Reading the document took too long. Try uploading fewer pages.")
                            left, bottom, right, top = text_page.get_rect(rect_index)
                            block_text = text_page.get_text_bounded(left, bottom, right, top).strip()
                            if block_text:
                                page_text_size += len(block_text)
                                if page_text_size > MAX_PAGE_TEXT:
                                    raise HTTPException(413, "This page contains too much text to process safely.")
                                boxes.append({"text": block_text, "bbox": [left, height - top, right, height - bottom]})
                finally:
                    text_page.close()
                if not text:
                    page_area = width * height
                    dpi = min(180, 72 * (MAX_IMAGE_PIXELS / max(page_area, 1)) ** 0.5,
                              72 * (MAX_IMAGE_PIXELS ** 0.5 * 2) / max(width, height))
                    if dpi < 36:
                        raise HTTPException(413, f"Page {index + 1} is too large to process safely.")
                    if not ocr_checked:
                        _require_ocr()
                        ocr_checked = True
                    bitmap = page.render(scale=dpi / 72, rev_byteorder=True)
                    try:
                        with bitmap.to_pil().convert("RGB") as image:
                            data_rows = _ocr_rows(image, index + 1, deadline - time.monotonic())
                    finally:
                        bitmap.close()
                    grouped: dict[tuple[int, int, int], list[tuple[str, float, tuple[int, int, int, int]]]] = {}
                    word_confidences = []
                    scale = 72 / dpi
                    for word, confidence, left, top, box_width, box_height, block_num, par_num, line_num in zip(
                        data_rows["text"], data_rows["conf"], data_rows["left"], data_rows["top"],
                        data_rows["width"], data_rows["height"], data_rows["block_num"],
                        data_rows["par_num"], data_rows["line_num"],
                    ):
                        word = word.strip()
                        try:
                            confidence_value = float(confidence) / 100
                        except (ValueError, TypeError):
                            confidence_value = 0.0
                        if word and confidence_value >= 0:
                            key = (block_num, par_num, line_num)
                            grouped.setdefault(key, []).append((word, confidence_value, (left, top, box_width, box_height)))
                    lines = []
                    for words in grouped.values():
                        line_text = " ".join(item[0] for item in words)
                        word_confidences.extend(item[1] for item in words)
                        min_x = min(item[2][0] for item in words); min_y = min(item[2][1] for item in words)
                        max_x = max(item[2][0] + item[2][2] for item in words); max_y = max(item[2][1] + item[2][3] for item in words)
                        boxes.append({"text": line_text, "bbox": [min_x * scale, min_y * scale, max_x * scale, max_y * scale]})
                        lines.append(line_text)
                    text = "\n".join(lines).strip()
                    method = "ocr" if text else "unreadable"
                    quality = round(sum(word_confidences) / len(word_confidences), 3) if word_confidences else 0.0
                text_size += _check_extracted_page(text, boxes)
                box_count += len(boxes)
                if text_size > MAX_DOCUMENT_TEXT or box_count > MAX_DOCUMENT_TEXT_BOXES:
                    raise HTTPException(413, "This document contains too much text to process safely.")
                pages.append({"page": index + 1, "text": text, "method": method, "quality": quality, "boxes": boxes})
                if text:
                    all_text.append(text)
            finally:
                page.close()
    finally:
        doc.close()
    return "\n".join(all_text), pages


def extract_image(data: bytes, filetype: str) -> tuple[str, list[dict[str, Any]]]:
    try:
        with Image.open(io.BytesIO(data), formats=[filetype.upper()]) as image_source:
            if image_source.width * image_source.height > MAX_IMAGE_PIXELS:
                raise HTTPException(413, "Images are limited to 20 megapixels in this prototype.")
            if getattr(image_source, "is_animated", False):
                raise HTTPException(415, "Upload a single-frame JPEG or PNG document.")
            image = image_source.convert("RGB")
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "Images are limited to 20 megapixels in this prototype.") from exc
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(400, "This image could not be opened.") from exc
    with image:
        _require_ocr()
        data_rows = _ocr_rows(image, 1)
    lines: dict[tuple[int, int, int], list[tuple[str, tuple[int, int, int, int]]]] = {}
    confidences = []
    boxes: list[dict[str, Any]] = []
    for word, confidence, left, top, width, height, block_num, par_num, line_num in zip(
        data_rows["text"], data_rows["conf"], data_rows["left"], data_rows["top"],
        data_rows["width"], data_rows["height"], data_rows["block_num"],
        data_rows["par_num"], data_rows["line_num"],
    ):
        word = word.strip()
        try:
            confidence_value = float(confidence) / 100
        except (ValueError, TypeError):
            confidence_value = 0.0
        if word:
            lines.setdefault((block_num, par_num, line_num), []).append((word, (left, top, width, height)))
            if confidence_value >= 0:
                confidences.append(confidence_value)
    text_lines = []
    for words in lines.values():
        text_lines.append(" ".join(item[0] for item in words))
        min_x = min(item[1][0] for item in words); min_y = min(item[1][1] for item in words)
        max_x = max(item[1][0] + item[1][2] for item in words); max_y = max(item[1][1] + item[1][3] for item in words)
        boxes.append({"text": text_lines[-1], "bbox": [min_x, min_y, max_x, max_y]})
    text = "\n".join(text_lines).strip()
    _check_extracted_page(text, boxes)
    page = {"page": 1, "text": text, "method": "ocr" if text else "unreadable",
            "quality": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
            "boxes": boxes, "source_type": filetype}
    return text, [page]


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "local_core", "app_version": app.version,
            "verification_engine_version": VERIFICATION_ENGINE_VERSION,
            "source_commit": SOURCE_COMMIT, "build_id": BUILD_ID, "pdf_engine": "pypdfium2",
            "pdf_engine_version": str(PDFIUM_VERSION),
            "storage": "ready" if store.probe() else "unavailable"}


@app.get("/api/capabilities")
def capabilities() -> dict[str, Any]:
    """Expose runtime readiness without returning paths or secret values."""
    speech = model_status()
    ocr = _ocr_status()
    try:
        storage_ready = store.probe()
    except Exception:
        storage_ready = False
    return {
        "app_version": app.version,
        "verification_engine_version": VERIFICATION_ENGINE_VERSION,
        "source_commit": SOURCE_COMMIT, "build_id": BUILD_ID,
        "pdf_engine": {"name": "pypdfium2", "version": str(PDFIUM_VERSION)},
        "storage": {"ready": storage_ready, "mode": "SQLite for saved cases; memory for temporary cases"},
        "languages": {"promise_modes": ["en", "hi", "hi-Latn"], "asr": speech.get("languages", []),
                      "ocr": ocr["languages"]},
        "capabilities": {
            "pdf_text": {"available": True, "detail": "Local PDF text extraction is available."},
            "local_ocr": ocr,
            "local_asr": {"available": speech.get("status") == "ready",
                           "detail": "Bundled CPU model; inference initializes on first recording." if speech.get("status") == "ready" else (speech.get("error") or "Local speech model is not provisioned."),
                           "languages": speech.get("languages", [])},
            "local_tts": {"available": False, "detail": "No local TTS engine is bundled."},
            "browser_tts": {"available": False, "detail": "Availability depends on the user's browser and device."},
            "local_llm": {"available": False, "detail": "Optional local model enhancement is not configured."},
            "cloud_provider": {"available": False, "detail": "Core verification makes no cloud-provider calls."},
        },
    }


@app.post("/api/promises")
@serialize_lifecycle_case
def promises(payload: PromiseInput) -> dict[str, Any]:
    if payload.transcript_source not in {"typed", "asr"}:
        raise HTTPException(422, "transcript_source must be typed or asr.")
    if payload.correction_category and not payload.case_id:
        raise HTTPException(422, "Select a case before correcting a promise.")
    existing = []
    if payload.case_id:
        if _get_case(payload.case_id) is None:
            raise HTTPException(404, "Case not found.")
        existing = _claims_for_case(payload.case_id)
    by_category = {claim.category: claim for claim in existing}
    if payload.correction_category and payload.correction_category not in by_category:
        raise HTTPException(422, "This claim is not part of the current case.")

    interpreted = payload.transcript
    if payload.correction_category == "principal":
        interpreted = re.sub(r"^(\s*(?:(?:nahi|nahin|no|नहीं)[\s,]+)?)(?:amount\b|राशि(?=\s))",
                             r"\1loan amount", interpreted, count=1, flags=re.I)
    claims = extract_promises(interpreted, payload.transcript_source)
    raw_transcript = payload.raw_transcript or payload.transcript
    if payload.raw_transcript is not None or interpreted != payload.transcript:
        for claim in claims:
            claim["source_reference"].update({"raw_transcript": raw_transcript,
                                              "interpreted_transcript": interpreted})
    if payload.case_id:
        ambiguous = [claim for claim in claims if claim.get("speech_ambiguity")]
        if ambiguous and (any(claim["category"] == "reported_promise" for claim in ambiguous)
                          or any(claim["category"] in by_category for claim in claims)):
            raise HTTPException(422, "A spoken amount was unclear. Repeat that amount or edit the transcript before updating this case.")
        if payload.correction_category:
            claims = [claim for claim in claims if claim["category"] == payload.correction_category]
            if len(claims) != 1 or claims[0]["value"] is None or claims[0].get("speech_ambiguity"):
                raise HTTPException(422, "Please give one clear replacement value for the selected promise.")
        correction = bool(re.match(r"^\s*(?:nahi|nahin|no\b|नहीं)", payload.transcript, re.I))
        if correction:
            claims = [claim for claim in claims if claim["category"] != "reported_promise"]
            if not claims:
                raise HTTPException(422, "I could not identify which promise to correct. Please name the term and its new value.")
        for claim in claims:
            previous = by_category.get(claim["category"])
            if previous:
                old_value = previous.normalized_value
                claim["id"] = previous.claim_id
                old_transcript = previous.source_reference.get("raw_transcript")
                new_transcript = claim.get("source_reference", {}).get("raw_transcript")
                changed = old_value != (None if claim["value"] is None else str(claim["value"])) or old_transcript != new_transcript
                claim["revision"] = previous.revision_number + (1 if changed else 0)
                claim["previous_values"] = [old_value] if old_value is not None else []
            else:
                claim["revision"] = 1
                claim["previous_values"] = []
            _save_claim(payload.case_id, claim)
    return {"transcript": payload.transcript, "raw_transcript": raw_transcript,
            "transcript_source": payload.transcript_source,
            "case_id": payload.case_id, "claims": claims}


class ClaimConfirmInput(BaseModel):
    case_id: str
    claim_ids: list[str] = Field(min_length=1)
    claim_revisions: dict[str, int]


class ClaimValueUpdate(BaseModel):
    claim_id: str
    normalized_value: str | None
    expected_revision: int


class ClaimUpdateInput(BaseModel):
    case_id: str
    claims: list[ClaimValueUpdate]


@app.put("/api/claims")
@serialize_lifecycle_case
def update_claim_values(payload: ClaimUpdateInput) -> dict[str, Any]:
    if _get_case(payload.case_id) is None:
        raise HTTPException(404, "Case not found.")
    records = {claim.claim_id: claim for claim in _claims_for_case(payload.case_id)}
    if any(item.claim_id not in records for item in payload.claims):
        raise HTTPException(404, "One or more claims do not belong to this case.")
    if len({item.claim_id for item in payload.claims}) != len(payload.claims):
        raise HTTPException(422, "Include each claim only once in a correction.")
    if any(records[item.claim_id].revision_number != item.expected_revision for item in payload.claims):
        raise HTTPException(409, "A promise changed while this correction was being saved. Review the latest version.")
    changed = []
    for item in payload.claims:
        current = records[item.claim_id]
        if current.normalized_value != item.normalized_value:
            history = list(current.source_reference.get("revisions", []))
            history.append({"revision": current.revision_number, "normalized_value": current.normalized_value,
                            "original_text": current.original_text, "method": current.extraction_method})
            indicators = list(current.ambiguity_indicators)
            source_reference = {**current.source_reference, "revisions": history}
            if "financial_speech_ambiguous" in indicators:
                candidate = current.source_reference.get("candidate_interpretation") or {}
                indicators = [indicator for indicator in indicators if indicator != "financial_speech_ambiguous"]
                source_reference["speech_resolution"] = {
                    "status": ("citizen_confirmed_candidate"
                               if item.normalized_value is not None
                               and str(item.normalized_value) == str(candidate.get("value"))
                               else "citizen_corrected_candidate"),
                    "raw_transcript": current.source_reference.get("raw_transcript"),
                    "candidate_interpretation": candidate,
                    "confirmed_value": item.normalized_value,
                    "claim_revision": current.revision_number + 1,
                }
                source_reference["ambiguity_resolution_history"] = [
                    *source_reference.get("ambiguity_resolution_history", []),
                    source_reference["speech_resolution"],
                ]
            current = current.model_copy(update={"normalized_value": item.normalized_value,
                "revision_number": current.revision_number + 1, "confirmed": False,
                "ambiguity_indicators": indicators, "source_reference": source_reference})
            if payload.case_id in temporary_cases:
                temporary_cases[payload.case_id]["claims"][current.claim_id] = current
            else:
                store.save_claim(current)
        changed.append(current)
    return {"claims": [claim.model_dump(mode="json") for claim in changed]}


@app.post("/api/claims/confirm")
@serialize_lifecycle_case
def confirm_claims(payload: ClaimConfirmInput) -> dict[str, Any]:
    if _get_case(payload.case_id) is None:
        raise HTTPException(404, "Case not found.")
    claims = _claims_for_case(payload.case_id)
    found = {claim.claim_id: claim for claim in claims}
    if any(claim_id not in found for claim_id in payload.claim_ids):
        raise HTTPException(404, "One or more claims do not belong to this case.")
    if set(payload.claim_revisions) != set(found):
        raise HTTPException(409, "The reviewed promises changed. Reload them before confirming.")
    if any(payload.claim_revisions.get(claim_id) != found[claim_id].revision_number
           for claim_id in found):
        raise HTTPException(409, "A promise changed before confirmation. Review the latest version.")
    unresolved = [claim_id for claim_id in payload.claim_ids
                  if "financial_speech_ambiguous" in found[claim_id].ambiguity_indicators
                  or found[claim_id].normalized_value is None]
    if unresolved:
        raise HTTPException(409, "Resolve or skip uncertain financial claims before confirming them.")
    selected_ids = set(payload.claim_ids)
    for claim_id, existing in found.items():
        claim = existing.model_copy(update={"confirmed": claim_id in selected_ids})
        if payload.case_id in temporary_cases:
            temporary_cases[payload.case_id]["claims"][claim_id] = claim
        else:
            store.save_claim(claim)
    case = _get_case(payload.case_id)
    updated_case = case.model_copy(update={"confirmed_claim_ids": payload.claim_ids, "status": "claims_confirmed"})
    if payload.case_id in temporary_cases:
        temporary_cases[payload.case_id]["record"] = updated_case
    else:
        store.save_case(updated_case)
    return {"confirmed_claim_ids": payload.claim_ids}


@app.get("/api/voice/status")
def voice_status() -> dict[str, Any]:
    return model_status()


@app.post("/api/voice/transcribe")
async def transcribe(file: UploadFile = File(...), language: SpeechLanguage = Form("auto")) -> dict[str, Any]:
    media_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if media_type not in SUPPORTED_AUDIO_MEDIA_TYPES:
        raise HTTPException(415, "Use a WebM, Ogg, WAV, MP4, MP3, or AAC audio recording.")
    audio = await file.read(MAX_AUDIO_UPLOAD + 1)
    if len(audio) > MAX_AUDIO_UPLOAD:
        raise HTTPException(413, "The recording exceeds the 15 MB limit.")
    if audio and recording_format(audio) != SUPPORTED_AUDIO_MEDIA_TYPES[media_type]:
        raise HTTPException(415, "The recording contents do not match the declared audio type.")
    try:
        return await to_thread.run_sync(transcribe_audio, audio, language, limiter=speech_worker)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@serialize_lifecycle_case
def _prepare_agreement_upload(case_id: str, parent_document_id: str | None, digest: str,
                              ) -> tuple[CaseRecord, dict[str, Any] | None]:
    case = _get_case(case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    parent = _find_document(case_id, parent_document_id) if parent_document_id else None
    if parent_document_id and parent is None:
        raise HTTPException(404, "The selected previous document is not part of this case.")
    if parent and case.active_document_id != parent_document_id:
        raise HTTPException(409, "The current agreement changed. Reopen this case before uploading a revision.")
    if case_id in temporary_cases:
        matching_id = next((doc["id"] for doc in temporary_documents.values()
                            if doc["case_id"] == case_id and doc["sha256"] == digest), None)
    else:
        matching_id = next((doc.document_id for doc in store.list_documents(case_id)
                            if doc.sha256 == digest), None)
    if matching_id is not None:
        if matching_id == case.active_document_id:
            return case, get_document(matching_id, case_id) | {"duplicate": True}
        raise HTTPException(409, "That file is already an older agreement in this case. Choose the revised file.")
    return case, None


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...), case_id: str | None = Form(None),
                         parent_document_id: str | None = Form(None),
                         source_document_type: str = Form("loan_agreement")) -> dict[str, Any]:
    if source_document_type != "loan_agreement":
        raise HTTPException(422, "Use the supporting document upload for this document type.")
    data, content_type = await read_document_upload(file)
    digest = hashlib.sha256(data).hexdigest()
    previous_document_id = None
    if case_id is not None:
        case, duplicate = await to_thread.run_sync(_prepare_agreement_upload, case_id, parent_document_id, digest)
        if duplicate is not None:
            return duplicate
        previous_document_id = case.active_document_id
    elif parent_document_id:
        raise HTTPException(404, "The selected previous document is not part of this case.")
    if content_type == "application/pdf":
        text, pages = await to_thread.run_sync(extract_pdf, data, limiter=document_worker)
    else:
        filetype = "jpeg" if content_type == "image/jpeg" else "png"
        text, pages = await to_thread.run_sync(extract_image, data, filetype, limiter=document_worker)
    if not text:
        raise HTTPException(422, "No readable text was found. Upload a clearer copy or retake unreadable pages.")
    record = {"id": str(uuid.uuid4()), "name": (file.filename or "agreement.pdf")[:120],
              "sha256": digest, "pages": pages, "text": text, "parent_document_id": parent_document_id,
              "source_document_type": source_document_type, "content_type": content_type,
              "uploaded_at": datetime.now(timezone.utc), "content": data}
    return await to_thread.run_sync(_commit_agreement_upload, case_id, previous_document_id, record)


@serialize_lifecycle_case
def _commit_agreement_upload(case_id: str | None, previous_document_id: str | None,
                             record: dict[str, Any]) -> dict[str, Any]:
    if case_id is None:
        case_id = create_case(CaseInput())["case_id"]
    temporary = case_id in temporary_cases
    with nullcontext() if temporary else store.transaction():
        return _store_agreement_upload(case_id, previous_document_id, record, temporary)


def _store_agreement_upload(case_id: str, previous_document_id: str | None,
                            record: dict[str, Any], temporary: bool) -> dict[str, Any]:
    case = _get_case(case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    parent_id = record["parent_document_id"]
    if case.active_document_id != previous_document_id:
        active = _find_document(case_id, case.active_document_id) if case.active_document_id else None
        if active and active["sha256"] == record["sha256"] and active["parent_document_id"] == parent_id:
            return get_document(active["id"], case_id) | {"duplicate": True}
        raise HTTPException(409, "The current agreement changed while this file was being read. Reopen this case and try again.")
    # A competing saved upload can add the same hash even if the active document
    # changes back before this extraction finishes.
    _, duplicate = _prepare_agreement_upload(case_id, parent_id, record["sha256"])
    if duplicate is not None:
        return duplicate
    parent = _find_document(case_id, parent_id) if parent_id else None
    doc_id, pages = record["id"], record["pages"]
    family_id = parent.get("family_id", doc_id) if parent else doc_id
    version = int(parent.get("version", 0)) + 1 if parent else 1
    record.update(case_id=case_id, family_id=family_id, version=version)
    evidence_records = [StoredEvidence(case_id=case_id, document_id=doc_id, page_number=page["page"],
        original_text=page["text"] or "", extraction_method=page["method"],
        ocr_uncertainty=round(1 - page["quality"], 3) if page["method"] == "ocr" else None)
        for page in pages]
    if temporary:
        revision = _record_revision(case_id, parent, record) if parent else None
        temporary_documents[doc_id] = record
        temporary_evidence.setdefault(case_id, {})[doc_id] = {
            evidence.evidence_id: evidence for evidence in evidence_records}
        state = temporary_cases[case_id]
        state["record"] = state["record"].model_copy(update={"active_document_id": doc_id})
    else:
        model = DocumentVersion(document_id=doc_id, case_id=case_id, document_family_id=family_id,
            version_number=version, sha256=record["sha256"], filename=record["name"], page_count=len(pages),
            parent_document_id=parent_id, source_document_type=record["source_document_type"],
            uploaded_at=record["uploaded_at"],
            extracted_text=json.dumps(pages, ensure_ascii=False))
        try:
            store.save_document(model, record["content"])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        for evidence in evidence_records:
            store.save_evidence(evidence)
        store.save_case(case.model_copy(update={"active_document_id": doc_id}))
        revision = _record_revision(case_id, parent, record) if parent else None
    return {key: record[key] for key in ("id", "case_id", "name", "sha256", "pages", "version", "family_id", "parent_document_id", "source_document_type")} | {"duplicate": False, "revision": revision}


def _term_evidence(doc: dict[str, Any], term: DocumentTerm) -> dict[str, Any] | None:
    source = term.evidence
    if source is None:
        return None
    page = next((page for page in doc["pages"] if page["page"] == source.page), {})
    box = next((item.get("bbox") for item in page.get("boxes", [])
                if source.text in item.get("text", "")), None)
    return {"document_id": source.document_id, "document_hash": source.document_hash,
            "document_version": doc.get("version", 1), "page": source.page, "text": source.text,
            "method": source.method, "bbox": box, "quality": term.confidence}


_EXPLICITLY_UNSPECIFIED_RE = re.compile(
    r"\b(?:not|never)\s+(?:been\s+)?(?:specified|disclosed|stated|mentioned|provided|included)\b|"
    r"\bunspecified\b|(?:उल्लेख|निर्दिष्ट)\s+नहीं",
    re.I,
)


def _is_explicitly_unspecified(text: str) -> bool:
    return bool(_EXPLICITLY_UNSPECIFIED_RE.search(text))


def _document_terms(doc: dict[str, Any]) -> list[DocumentTerm]:
    """Extract normalized financial concepts while retaining versioned evidence."""
    category_map = {
        Concept.PRINCIPAL: "principal", Concept.SANCTIONED_AMOUNT: "sanctioned_amount",
        Concept.DISBURSED_AMOUNT: "disbursed_amount", Concept.NET_DISBURSEMENT: "net_disbursement",
        Concept.PROCESSING_FEE: "processing_fee", Concept.DOCUMENTATION_FEE: "documentation_fee",
        Concept.ADMINISTRATION_FEE: "administration_fee", Concept.PLATFORM_FEE: "platform_fee",
        Concept.SERVICE_CHARGE: "service_charge", Concept.TRANSACTION_FEE: "transaction_fee",
        Concept.INSURANCE_PREMIUM: "insurance_premium",
        Concept.INSURANCE_OBLIGATION: "insurance", Concept.INTEREST_RATE: "interest_rate",
        Concept.APR: "apr", Concept.EMI: "emi", Concept.REPAYMENT_DURATION: "repayment_duration",
        Concept.LATE_PAYMENT_CHARGE: "late_payment_charge", Concept.FORECLOSURE_CHARGE: "foreclosure_charge",
        Concept.PREPAYMENT_CHARGE: "prepayment_charge", Concept.PENALTY: "penalty",
        Concept.TAX: "tax", Concept.REFUND: "refund", Concept.SECURITY_DEPOSIT: "security_deposit",
        Concept.COLLATERAL: "collateral", Concept.GUARANTOR: "guarantor",
    }
    qualified = re.compile(
        r"\b(?:approximate(?:ly)?|estimated?|illustrative|representative|example|up to|at least|at most|between|"
        r"range of|projected|may|might|indicative|subject to|about|around)\b|\d\s*(?:%|rupees)?\s+or\s+(?:INR\s*)?\d",
        re.I,
    )
    gathered: dict[str, list[DocumentTerm]] = {}
    for page in doc["pages"]:
        for line in page["text"].splitlines():
            if _instruction_like(line):
                continue
            for mention in interpret_financial_text(line, default_speaker="document"):
                if mention.speaker not in {"document", "citizen_reported"}:
                    continue
                key = category_map[mention.concept]
                value: Decimal | str | None = mention.value
                unit = mention.unit or ("INR" if mention.concept in CHARGE_CONCEPTS else None)
                condition = mention.condition
                if not condition and key in {"net_disbursement", "disbursed_amount", "apr"} and qualified.search(line):
                    condition = "The source qualifies this figure. Check the final amount and its applicability."
                if mention.concept == Concept.INSURANCE_OBLIGATION:
                    obligation_values = {"mandatory": "required", "optional": "optional", "absent": "absent"}
                    value = obligation_values.get(mention.base_obligation)
                    if (value == "optional" and condition and re.fullmatch(
                            r"subject to (?:the )?borrower(?:'s)? consent[.!]?", condition, re.I)
                            and re.search(r"\b(optional|voluntar(?:y|ily))\b", mention.source, re.I)):
                        value, condition = "optional", None
                    if mention.negated and value == "optional":
                        value = "not_required"
                    unit = "condition"
                # Ignore bare heading/label mentions with no value, obligation, timing,
                # condition, or explicit non-disclosure statement.
                if (mention.certainty == "insufficient" and value is None and not condition
                        and not mention.timing and not mention.collection_method
                        and not _is_explicitly_unspecified(line)):
                    continue
                evidence = RevisionEvidence(document_id=doc["id"], document_hash=doc["sha256"],
                    page=page["page"], text=line.strip(), method=page.get("method", "pdf_text"))
                confidence = max(0.0, min(1.0, float(page.get("quality", 1.0))))
                if mention.certainty == "conflicting":
                    confidence *= 0.5
                collection = mention.collection_method
                if mention.concept in CHARGE_CONCEPTS and not condition and explicitly_paid_separately(line.strip()):
                    collection = "paid_separately"
                gathered.setdefault(key, []).append(DocumentTerm(key=key, value=value, unit=unit,
                    condition=condition, timing=mention.timing, collection_method=collection,
                    confidence=confidence, evidence=evidence))
    output = []
    for key, terms in gathered.items():
        applicable = [term for term in terms if term.value is not None or term.condition or term.timing]
        relevant = applicable or terms
        values = {(term.value, term.unit, term.condition, term.timing, term.collection_method) for term in relevant}
        if len(values) == 1:
            output.append(max(relevant, key=lambda term: term.confidence))
        else:
            base = relevant[-1].model_copy(update={"value": None, "confidence": min(term.confidence for term in relevant) * 0.5,
                "condition": "Multiple clauses give different values or conditions. Check which clause applies."})
            output.append(base)
    return output


def _reported_claim(claim: FinancialClaim) -> ReportedClaim:
    return ReportedClaim(key=claim.category, value=claim.normalized_value, unit=claim.unit, confirmed=claim.confirmed,
        condition=claim.source_reference.get("condition"), timing=claim.source_reference.get("timing"),
        collection_method=claim.source_reference.get("collection_method"))


def _record_revision(case_id: str, previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    claims = _claims_for_case(case_id)
    reported = [_reported_claim(claim) for claim in claims]
    comparison = compare_revisions(previous["id"], current["id"],
        _document_terms(previous), _document_terms(current), reported,
        previous["sha256"], current["sha256"])
    invalidated_ids = []
    changed_keys = {item.key for item in comparison.changes if item.category != RevisionCategory.UNCHANGED}
    if case_id in temporary_cases:
        for i, check in enumerate(temporary_cases[case_id]["checks"]):
            finding = _finding_for_case(case_id, check.finding_id)
            claim = next((claim for claim in claims if finding and claim.claim_id in finding.related_claim_ids), None)
            category = claim.category if claim else finding.term_category if finding else None
            if check.document_id == previous["id"] and category in changed_keys:
                invalidated_ids.append(check.check_id)
                temporary_cases[case_id]["checks"][i] = check.model_copy(update={"invalidated": True,
                    "evaluation_result": UnderstandingStatus.INVALIDATED_BY_REVISION.value,
                    "explanation": "The agreement changed; check this term again against the new version."})
    else:
        for check in store.list_understanding_checks(case_id):
            finding = _finding_for_case(case_id, check.finding_id)
            claim = next((claim for claim in claims if finding and claim.claim_id in finding.related_claim_ids), None)
            category = claim.category if claim else finding.term_category if finding else None
            if check.document_id == previous["id"] and category in changed_keys:
                invalidated_ids.append(check.check_id)
                store.save_understanding_check(check.model_copy(update={"invalidated": True,
                    "evaluation_result": UnderstandingStatus.INVALIDATED_BY_REVISION.value,
                    "explanation": "The agreement changed; check this term again against the new version."}))
    if invalidated_ids:
        case = _get_case(case_id)
        updated = case.model_copy(update={"understanding_state": "recheck_required"})
        if case_id in temporary_cases:
            temporary_cases[case_id]["record"] = updated
        else:
            store.save_case(updated)
    if not comparison.duplicate:
        event = RevisionEvent(case_id=case_id, previous_document_id=previous["id"],
            new_document_id=current["id"], changed_terms=[item.model_dump(mode="json") for item in comparison.changes],
            resolved_findings=[item.key for item in comparison.changes if item.category == RevisionCategory.RESOLVED],
            unchanged_findings=[item.key for item in comparison.changes if item.category == RevisionCategory.UNCHANGED],
            new_findings=[item.key for item in comparison.changes if item.category in {RevisionCategory.NEW_CONTRADICTION, RevisionCategory.NEW_ADDITIONAL_TERM}],
            invalidated_check_ids=invalidated_ids)
        if case_id in temporary_cases:
            temporary_cases[case_id]["revisions"].append(event)
        else:
            store.save_revision_event(event)
    return {"duplicate": comparison.duplicate, "previous_document_id": previous["id"],
        "current_document_id": current["id"], "changes": [item.model_dump(mode="json") for item in comparison.changes],
        "invalidated_check_ids": invalidated_ids}


def verify_claim(claim: dict[str, Any], doc: dict[str, Any],
                 terms: dict[str, DocumentTerm] | None = None) -> dict[str, Any]:
    category = claim.get("category", "")
    if terms is None:
        terms = {term.key: term for term in _document_terms(doc)}
    term = terms.get(category)
    if term is None:
        status, document_value, explanation = "NOT_FOUND", None, "We could not locate this term in the uploaded pages. That does not prove the charge is absent."
        evidence, conditions = None, []
    else:
        evidence = _term_evidence(doc, term)
        document_value = str(term.value) if term.value is not None else None
        conditions = list(dict.fromkeys(x for x in (term.condition, term.timing, term.collection_method) if x))
        reported = ReportedClaim(key=category, value=claim.get("value"), unit=claim.get("unit"),
            condition=claim.get("condition"), timing=claim.get("timing"),
            collection_method=claim.get("collection_method"), confirmed=claim.get("confirmed", True))
        conflicts = compare_term_to_claim(term, reported)
        explicitly_unspecified = (term.value is None and not term.condition and term.evidence is not None
                                  and _is_explicitly_unspecified(term.evidence.text))
        if conflicts is True:
            status = "CONTRADICTED"
        elif conflicts is False:
            status = "MATCHED"
        elif explicitly_unspecified:
            status = "NOT_FOUND"
        elif (term.condition or reported.condition) and term.confidence >= 0.75:
            status = "CONDITIONAL"
        else:
            status = "AMBIGUOUS"
        explanation = {
            "MATCHED": "The extracted clause supports the reported promise.",
            "CONTRADICTED": "The extracted clause differs from the reported promise.",
            "NOT_FOUND": "This agreement explicitly states that this term is not specified. Ask the lender to confirm it in writing.",
            "AMBIGUOUS": "The clause or its extraction needs a closer review before drawing a conclusion.",
            "CONDITIONAL": "The term depends on a condition. Ask the lender whether it applies to this agreement.",
        }[status]
    return {"finding_id": str(uuid.uuid4()), "claim_id": claim.get("id"), "category": category, "status": status,
            "promised_value": claim.get("value"), "document_value": document_value,
            "unit": claim.get("unit"), "document_unit": term.unit if term else None,
            "evidence": evidence, "conditions": conditions, "explanation": explanation}


@app.post("/api/verify")
@serialize_lifecycle_case
def verify(payload: VerifyInput) -> dict[str, Any]:
    case_id = payload.case_id or _case_for_document(payload.document_id)
    if not case_id or _get_case(case_id) is None:
        raise HTTPException(404, "Case not found for this document.")
    doc = _find_document(case_id, payload.document_id)
    if not doc:
        raise HTTPException(404, "This document is not part of the selected case.")
    case_before = _get_case(case_id)
    if case_before and case_before.active_document_id != payload.document_id:
        raise HTTPException(409, "This is not the active agreement version. Compare the current version instead.")
    records = _claims_for_case(case_id)
    if records:
        confirmed_records = [claim for claim in records if claim.confirmed]
        if not confirmed_records:
            raise HTTPException(409, "Confirm at least one clear reported promise before comparing it.")
        claims = [{"id": claim.claim_id, "category": claim.category,
                   **_reported_claim(claim).model_dump(exclude={"key"})} for claim in confirmed_records]
    elif case_id in temporary_cases and payload.promises:
        raise HTTPException(409, "Extracted claims were not saved to this case. Please recheck the promises.")
    else:
        claims = payload.promises
    claim_snapshot = {item.claim_id: item for item in records if item.confirmed}
    terms = {term.key: term for term in _document_terms(doc)}
    findings = [verify_claim(claim, doc, terms) for claim in claims]
    claimed_categories = {claim.get("category") for claim in claims}
    for term in terms.values():
        if term.key in claimed_categories or term.key not in CHARGE_CONCEPTS:
            continue
        confidence_clear = term.value is not None and term.confidence >= 0.75 and not term.condition
        explicitly_unspecified = (term.value is None and not term.condition and not term.timing
                                  and not term.collection_method and term.evidence is not None
                                  and _is_explicitly_unspecified(term.evidence.text))
        conditions = list(dict.fromkeys(x for x in (term.condition, term.timing, term.collection_method) if x))
        if confidence_clear:
            extra_status = "ADDITIONAL_TERM"
            extra_explanation = "This financial charge appears in the agreement but was not captured in the reported promises."
        elif explicitly_unspecified:
            extra_status = "NOT_FOUND"
            extra_explanation = "This agreement explicitly states that this amount is not specified. Ask the lender for the written figure before agreeing."
        else:
            extra_status = "AMBIGUOUS"
            extra_explanation = "A possible additional financial term could not be read confidently. Review its source text."
        findings.append({"finding_id": str(uuid.uuid4()), "claim_id": None, "term_category": term.key,
            "category": term.key, "status": extra_status,
            "promised_value": None, "document_value": str(term.value) if term.value is not None else None,
            "unit": term.unit, "document_unit": term.unit, "evidence": _term_evidence(doc, term), "conditions": conditions,
            "explanation": extra_explanation})
    case_after = _get_case(case_id)
    current_snapshot = {item.claim_id: item for item in _claims_for_case(case_id) if item.confirmed}
    if case_after is None or case_after.active_document_id != payload.document_id or claim_snapshot != current_snapshot:
        raise HTTPException(409, "The case changed while this comparison was running. Compare the current version again.")
    if case_id in temporary_cases:
        temporary_findings[case_id] = {}
        temporary_cases[case_id]["findings"] = [
            finding for finding in temporary_cases[case_id]["findings"] if finding.document_id != doc["id"]]
    else:
        store.clear_findings(case_id, doc["id"])
    stored_findings = []
    for finding in findings:
        evidence = finding.get("evidence")
        evidence_ids = []
        if evidence:
            source = None
            if case_id in temporary_cases:
                source = next((item for item in temporary_evidence.get(case_id, {}).get(doc["id"], {}).values() if item.page_number == evidence["page"]), None)
            else:
                source = next((item for item in store.list_evidence(case_id, doc["id"]) if item.page_number == evidence["page"]), None)
            if source:
                evidence_ids.append(source.evidence_id)
                evidence["evidence_id"] = source.evidence_id
        claim_id = finding["claim_id"]
        stored = StoredFinding(finding_id=finding["finding_id"], case_id=case_id,
            related_claim_ids=[claim_id] if claim_id else [], related_evidence_ids=evidence_ids,
            document_id=doc["id"], term_category=finding.get("term_category"), status=finding["status"],
            normalized_promise=None if finding["promised_value"] is None else str(finding["promised_value"]),
            normalized_document_term=None if finding["document_value"] is None else str(finding["document_value"]),
            normalized_document_unit=finding["document_unit"],
            claim_revision=claim_snapshot[claim_id].revision_number if claim_id in claim_snapshot else None,
            evidence_excerpt=evidence, conditions=finding["conditions"], explanation=finding["explanation"],
            clarification_recommendation="Ask the lender to confirm this term in writing."
                if finding["status"] in {"CONTRADICTED", "AMBIGUOUS", "CONDITIONAL", "NOT_FOUND"} else None)
        stored_findings.append(stored)
        if case_id in temporary_cases:
            temporary_cases[case_id]["findings"].append(stored)
        else:
            store.save_finding(stored)
    case = _get_case(case_id)
    run_id = payload.run_id or str(uuid.uuid4())
    updated_case = case.model_copy(update={"active_document_id": doc["id"], "current_verification_run_id": run_id, "status": "verified"})
    if case_id in temporary_cases:
        temporary_cases[case_id]["record"] = updated_case
    else:
        store.save_case(updated_case)
    return {"case_id": case_id, "document_id": doc["id"], "document_hash": doc["sha256"],
            "run_id": run_id, "findings": findings}


@app.post("/api/understanding/start")
@serialize_lifecycle_case
def start_understanding_check(payload: UnderstandingStartInput) -> dict[str, Any]:
    case = _get_case(payload.case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    finding = _finding_for_case(payload.case_id, payload.finding_id)
    if finding is None:
        raise HTTPException(404, "Finding not found in this case.")
    if finding.document_id != case.active_document_id:
        raise HTTPException(409, "This finding refers to an outdated agreement version.")
    if not _finding_matches_claim(finding, {claim.claim_id: claim for claim in _claims_for_case(payload.case_id)}):
        raise HTTPException(409, "The reported promise changed. Compare the current claims before starting a new question.")
    if finding.status not in {"CONTRADICTED", "AMBIGUOUS", "CONDITIONAL", "ADDITIONAL_TERM"}:
        raise HTTPException(422, "This finding does not currently need a teach-back question.")
    context = _finding_context(payload.case_id, finding)
    check = create_check(context, check_id=str(uuid.uuid4()), language=payload.language)
    if not finding.document_id:
        raise HTTPException(422, "This finding has no linked document version.")
    if payload.question_type == "deduction":
        if context.category not in {item.value for item in CHARGE_CONCEPTS}:
            raise HTTPException(422, "A deduction question needs a charge finding.")
        document = _find_document(payload.case_id, finding.document_id)
        term = next((item for item in _document_terms(document) if item.key == context.category), None) if document else None
        expected = "cannot_tell"
        if term and term.evidence and term.confidence >= 0.75 and not term.condition and term.unit == "INR":
            if term.value == Decimal(0) and term.timing not in {"not_upfront", "refunded_after_repayment"}:
                expected = "no"
            elif term.value is not None and term.collection_method == "deducted_from_disbursement":
                expected = "yes"
            elif term.collection_method == "paid_separately" or term.timing == "financed_in_loan":
                expected = "no"
        question = ("क्या लिखित शर्त बताती है कि यह शुल्क मिलने वाली रकम से कटेगा? हाँ, नहीं या पता नहीं चलता।"
                    if payload.language.startswith("hi") else
                    "Will this fee be deducted from the amount credited according to the agreement? Answer yes, no, or cannot tell.")
        check = check.model_copy(update={"expected_value": expected, "question": question})
    stored = StoredUnderstanding(check_id=check.check_id, case_id=payload.case_id,
        finding_id=finding.finding_id, document_id=finding.document_id,
        asked_question=check.question, expected_understanding=check.expected_value or "",
        question_type=payload.question_type,
        evaluation_result=UnderstandingStatus.NOT_CHECKED.value)
    if payload.case_id in temporary_cases:
        temporary_cases[payload.case_id]["checks"].append(stored)
    else:
        store.save_understanding_check(stored)
    return {"check_id": check.check_id, "finding_id": check.finding_id,
            "document_version": check.document_version, "question": check.question,
            "status": UnderstandingStatus.NOT_CHECKED.value}


@app.post("/api/understanding/answer")
@serialize_lifecycle_case
def answer_understanding_check(payload: UnderstandingAnswerInput) -> dict[str, Any]:
    if payload.case_id in temporary_cases:
        records = temporary_cases[payload.case_id]["checks"]
    elif _get_case(payload.case_id):
        records = store.list_understanding_checks(payload.case_id)
    else:
        raise HTTPException(404, "Case not found.")
    check = next((item for item in records if item.check_id == payload.check_id), None)
    if check is None:
        raise HTTPException(404, "Understanding check not found in this case.")
    current_case = _get_case(payload.case_id)
    if (check.invalidated or check.evaluation_result == UnderstandingStatus.INVALIDATED_BY_REVISION.value
            or current_case is None or check.document_id != current_case.active_document_id):
        raise HTTPException(409, "This check refers to an outdated agreement version. Start a new understanding check.")
    if any(item.created_at > check.created_at and item.document_id == check.document_id for item in records):
        raise HTTPException(409, "A newer understanding question is active. Answer that question instead.")
    finding = _finding_for_case(payload.case_id, check.finding_id)
    if finding is None or not _finding_matches_claim(
            finding, {claim.claim_id: claim for claim in _claims_for_case(payload.case_id)}):
        raise HTTPException(409, "The finding changed. Start a new understanding check.")
    context = _finding_context(payload.case_id, finding)
    if check.question_type == "deduction":
        result = evaluate_deduction_answer(check.check_id, check.finding_id, check.expected_understanding, payload.answer)
    else:
        result = evaluate_answer(context, payload.answer, check_id=check.check_id)
    updated = check.model_copy(update={"actual_user_response": payload.answer,
        "response_transcript": payload.answer, "evaluation_result": result.status.value,
        "explanation": result.explanation, "invalidated": False})
    if payload.case_id in temporary_cases:
        index = records.index(check)
        temporary_cases[payload.case_id]["checks"][index] = updated
    else:
        store.save_understanding_check(updated)
    case = _get_case(payload.case_id)
    if case:
        updated_case = case.model_copy(update={"understanding_state": result.status.value})
        if payload.case_id in temporary_cases:
            temporary_cases[payload.case_id]["record"] = updated_case
        else:
            store.save_case(updated_case)
    return result.model_dump(mode="json")


@app.delete("/api/documents/{document_id}")
@serialize_lifecycle_case
def delete_document(document_id: str, case_id: str) -> dict[str, bool]:
    if case_id in temporary_cases:
        record = temporary_documents.get(document_id)
        if not record or record["case_id"] != case_id:
            return {"deleted": False}
        existed = temporary_documents.pop(document_id, None) is not None
        temporary_evidence.get(case_id, {}).pop(document_id, None)
        entry = temporary_cases[case_id]
        remove_temporary_lifecycle_for_agreement(entry, document_id)
        entry["findings"] = [item for item in entry["findings"] if item.document_id != document_id]
        entry["checks"] = [item for item in entry["checks"] if item.document_id != document_id]
        entry["revisions"] = [item for item in entry["revisions"]
                              if document_id not in (item.previous_document_id, item.new_document_id)]
        if entry["record"].active_document_id == document_id:
            entry["record"] = entry["record"].model_copy(update={
                "active_document_id": None, "current_verification_run_id": None,
                "understanding_state": "not_checked",
            })
    else:
        existed = store.delete_document(case_id, document_id)
    return {"deleted": existed}


@app.get("/api/documents/{document_id}")
@serialize_lifecycle_case
def get_document(document_id: str, case_id: str) -> dict[str, Any]:
    document = _find_document(case_id, document_id)
    if not document:
        raise HTTPException(404, "Document not found in this case.")
    return {key: document[key] for key in ("id", "case_id", "name", "sha256", "pages", "version", "family_id", "parent_document_id", "source_document_type") if key in document}


@app.get("/api/documents/{document_id}/file")
@serialize_lifecycle_case
def get_document_file(document_id: str, case_id: str) -> Response:
    document = _find_document(case_id, document_id)
    if not document:
        raise HTTPException(404, "Document not found in this case.")
    content = document.get("content")
    if content is None:
        content = store.read_document_content(case_id, document_id)
    if not content:
        raise HTTPException(404, "Original document bytes are unavailable.")
    media_type = document_media_type(content)
    if media_type is None:
        raise HTTPException(415, "The stored document type is not supported for preview.")
    return Response(content=content, media_type=media_type,
                    headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff",
                             "Cache-Control": "no-store"})


ScenarioCollection = Literal["deducted_from_disbursement", "paid_separately", "financed_in_loan", "not_upfront", "deducted_later"]


class ScenarioInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    processing_fee: str | None = Field(default=None, max_length=22)
    collection: ScenarioCollection | None = None
    insurance: Literal["optional", "required"] | None = None
    principal: str | None = Field(default=None, max_length=22)
    annual_rate: str | None = Field(default=None, max_length=22)
    tenure_months: str | None = Field(default=None, max_length=3)
    administration_fee: str | None = Field(default=None, max_length=22)
    insurance_cost: str | None = Field(default=None, max_length=22)
    administration_collection: ScenarioCollection | None = None
    insurance_collection: ScenarioCollection | None = None
    frequency: Literal["monthly"] | None = None


def _costs_for_document(document: dict | None, scenario: dict[str, str] | None = None) -> dict[str, Any]:
    terms = calculation_terms(document, _document_terms(document)) if document else []
    try:
        costs = analyze_costs(terms, scenario)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {**costs, "agreement": ({"id": document["id"], "name": document["name"],
        "version": document["version"], "sha256": document["sha256"]} if document else None)}


def _case_costs(case_id: str, scenario: dict[str, str] | None = None) -> dict[str, Any]:
    case = _get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found.")
    document = _find_document(case_id, case.active_document_id) if case.active_document_id else None
    return _costs_for_document(document, scenario)


@app.get("/api/cases/{case_id}/costs")
@serialize_lifecycle_case
def get_costs(case_id: str) -> dict[str, Any]:
    return _case_costs(case_id)


@app.post("/api/cases/{case_id}/scenarios")
@serialize_lifecycle_case
def calculate_scenario(case_id: str, payload: ScenarioInput) -> dict[str, Any]:
    changes = payload.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(422, "Enter at least one hypothetical financial change.")
    return _case_costs(case_id, changes)


lifecycle_snapshot = install_lifecycle(app, sys.modules[__name__])


@app.get("/api/cases/{case_id}/evidence-package")
@serialize_lifecycle_case
def export_case_evidence(case_id: str, include: list[Section] | None = Query(default=None)) -> Response:
    sections = include or DEFAULT_SECTIONS
    snapshot = get_case(case_id)
    needs_lifecycle = {"documents", "findings", "clarifications", "repayments", "timeline"}
    lifecycle = lifecycle_snapshot(case_id) if needs_lifecycle.intersection(sections) else {}
    costs = get_costs(case_id) if "costs" in sections else {}
    payload, digest = build_evidence_package(sections, snapshot, lifecycle, costs, APP_VERSION)
    return Response(content=payload, media_type="application/json", headers={
        "Content-Disposition": 'attachment; filename="vaadacheck-evidence.json"',
        "X-Vaada-Evidence-SHA256": digest, "Cache-Control": "no-store",
    })

