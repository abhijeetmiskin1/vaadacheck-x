"""Local-first spoken promise and loan document verification API."""
from __future__ import annotations

import hashlib
import io
import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

import fitz
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

app = FastAPI(title="VaadaCheck X", version="0.1.0")

MAX_UPLOAD = 12 * 1024 * 1024
ALLOWED_TYPES = {"application/pdf", "image/jpeg", "image/png"}
INDIAN_NUMBERS = {
    "zero": Decimal(0), "shunya": Decimal(0), "शून्य": Decimal(0),
    "ek": Decimal(1), "one": Decimal(1), "do": Decimal(2), "teen": Decimal(3),
    "char": Decimal(4), "paanch": Decimal(5), "chhe": Decimal(6),
    "saat": Decimal(7), "aath": Decimal(8), "nau": Decimal(9),
    "das": Decimal(10), "barah": Decimal(12), "सौ": Decimal(100),
}


class PromiseInput(BaseModel):
    transcript: str = Field(min_length=2, max_length=8000)


class VerifyInput(BaseModel):
    promises: list[dict[str, Any]]
    document_id: str


documents: dict[str, dict[str, Any]] = {}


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


def _claim(category: str, segment: str, value: Any, unit: str,
           certainty: float = 0.82) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()), "category": category, "segment": segment.strip(),
        "value": value, "unit": unit, "currency": "INR" if unit == "INR" else None,
        "conditions": [], "negated": False, "certainty": certainty,
        "source_type": "citizen_reported_promise", "timestamp": None,
        "confirmed": False, "extraction_method": "local_rules",
    }


def extract_promises(transcript: str) -> list[dict[str, Any]]:
    """Extract a useful first set of loan terms from English/Hinglish speech."""
    text = transcript.strip()
    found: list[dict[str, Any]] = []
    patterns = [
        ("processing_fee", r"(?:processing\s+fee|processing charges?|प्रोसेसिंग फी)\D{0,18}(zero|shunya|शून्य|\d[\d,]*(?:\.\d+)?|[a-z]+)", "INR"),
        ("interest_rate", r"(?:interest|rate|ब्याज)\D{0,18}(\d+(?:\.\d+)?|zero|barah|बारह)\s*(?:percent|per cent|प्रतिशत|%)", "percent"),
    ]
    for category, pattern, unit in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if not match:
            continue
        raw = next((group for group in match.groups() if group and re.search(r"\d|ek|one|do|teen|char|paanch|hazaar|lakh|crore", group, re.I)), None)
        if raw is None:
            continue
        amount = _number(raw)
        if category == "interest_rate" and raw.lower() == "barah":
            amount = Decimal(12)
        if amount is not None:
            found.append(_claim(category, match.group(0), str(amount), unit))

    principal = re.search(r"\b(ek|one|do|two|teen|\d[\d,]*(?:\.\d+)?)\s*(lakh|lac|crore|hazaar|hazar|thousand)?\s+(?:ka\s+)?loan\b", text, re.I)
    if principal:
        amount = _number(principal.group(1))
        scale = (principal.group(2) or "").lower()
        if amount is not None:
            amount *= Decimal(10000000) if scale == "crore" else Decimal(100000) if scale in {"lakh", "lac"} else Decimal(1000) if scale in {"hazaar", "hazar", "thousand"} else Decimal(1)
            found.append(_claim("principal", principal.group(0), str(amount), "INR"))
    else:
        principal_after = re.search(r"\b(?:loan(?:\s+amount)?|principal|sanctioned amount|amount)\D{0,20}(\d[\d,]*(?:\.\d+)?|ek|one|do|two|teen)\s*(lakh|lac|crore|hazaar|hazar|thousand)?", text, re.I)
        if principal_after:
            amount = _number(principal_after.group(1))
            scale = (principal_after.group(2) or "").lower()
            if amount is not None:
                amount *= Decimal(10000000) if scale == "crore" else Decimal(100000) if scale in {"lakh", "lac"} else Decimal(1000) if scale in {"hazaar", "hazar", "thousand"} else Decimal(1)
                found.append(_claim("principal", principal_after.group(0), str(amount), "INR"))

    fee_text = text.lower()
    if re.search(r"(?:no|zero|free|nahi|nahin|optional)\s+(?:upfront\s+)?processing\s+fee|processing\s+fee\s+(?:zero|free)|processing fee nahi", fee_text):
        found = [c for c in found if c["category"] != "processing_fee"]
        found.append(_claim("processing_fee", text, "0", "INR"))
    if re.search(r"insurance.{0,30}(?:optional|marzi|choice)|(?:optional|marzi).{0,20}insurance", fee_text):
        found.append(_claim("insurance", text, "optional", "condition"))
    elif re.search(r"insurance.{0,30}(?:mandatory|required|compulsory|zaroori|लाज़मी)", fee_text):
        found.append(_claim("insurance", text, "required", "condition"))
    if not found:
        found.append(_claim("reported_promise", text, None, "unclassified", 0.35))
    return found


def extract_pdf(data: bytes) -> tuple[str, list[dict[str, Any]]]:
    """Extract actual text and page-level evidence from a PDF."""
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise HTTPException(400, "This PDF could not be opened.") from exc
    pages = []
    all_text = []
    for index, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        pages.append({"page": index, "text": text, "method": "pdf_text" if text else "unreadable", "quality": 1.0 if text else 0.0})
        if text:
            all_text.append(text)
    return "\n".join(all_text), pages


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "local_core"}


@app.post("/api/promises")
def promises(payload: PromiseInput) -> dict[str, Any]:
    return {"transcript": payload.transcript, "claims": extract_promises(payload.transcript)}


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...)) -> dict[str, Any]:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, "Upload a PDF, JPEG, or PNG document.")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The document must be 12 MB or smaller.")
    if file.content_type != "application/pdf":
        raise HTTPException(415, "Image OCR is not enabled in this build. Upload a text PDF.")
    text, pages = extract_pdf(data)
    if not text:
        raise HTTPException(422, "No readable text was found. Scanned-page OCR is not enabled yet.")
    doc_id = str(uuid.uuid4())
    record = {"id": doc_id, "name": (file.filename or "agreement.pdf")[:120],
              "sha256": hashlib.sha256(data).hexdigest(), "pages": pages, "text": text}
    documents[doc_id] = record
    return {key: record[key] for key in ("id", "name", "sha256", "pages")}


def _evidence(doc: dict[str, Any], terms: tuple[str, ...]) -> dict[str, Any] | None:
    for page in doc["pages"]:
        for line in page["text"].splitlines():
            if any(term in line.lower() for term in terms):
                return {"document_id": doc["id"], "document_hash": doc["sha256"],
                        "document_version": 1, "page": page["page"], "text": line.strip(),
                        "method": page["method"]}
    return None


def verify_claim(claim: dict[str, Any], doc: dict[str, Any]) -> dict[str, Any]:
    category = claim.get("category", "")
    terms = {
        "principal": ("principal", "loan amount", "sanctioned amount"),
        "processing_fee": ("processing fee", "processing charge"),
        "interest_rate": ("interest rate", "annual rate", "roi"),
        "insurance": ("insurance", "credit protect"),
    }.get(category, tuple())
    evidence = _evidence(doc, terms) if terms else None
    if not evidence:
        status, document_value, explanation = "NOT_FOUND", None, "No matching clause was found in the extracted document text."
    else:
        line = evidence["text"].lower()
        value = str(claim.get("value", "")).lower()
        status, document_value = "AMBIGUOUS", None
        if category == "processing_fee":
            amount = re.search(r"(?:inr|rs\.?|₹)\s*([\d,]+(?:\.\d+)?)", line)
            document_value = amount.group(1).replace(",", "") if amount else None
            if document_value is not None and value in {"0", "zero"}:
                status = "CONTRADICTED" if Decimal(document_value) > 0 else "MATCHED"
            elif re.search(r"waiv|nil|no processing fee", line):
                status, document_value = "MATCHED", "0"
        elif category == "interest_rate":
            amount = re.search(r"(\d+(?:\.\d+)?)\s*%", line)
            document_value = amount.group(1) if amount else None
            if amount and Decimal(amount.group(1)) == Decimal(value):
                status = "MATCHED"
            elif amount:
                status = "CONTRADICTED"
        elif category == "insurance":
            mandatory = bool(re.search(r"mandatory|required|compulsory", line))
            optional = bool(re.search(r"optional|may be availed|borrower consent", line))
            document_value = "required" if mandatory else "optional" if optional else None
            if value == "optional" and mandatory:
                status = "CONTRADICTED"
            elif value == document_value:
                status = "MATCHED"
        elif category == "principal":
            amount = re.search(r"(?:inr|rs\.?|₹)\s*([\d,]+)", line)
            document_value = amount.group(1).replace(",", "") if amount else None
            if amount and Decimal(document_value) == Decimal(value):
                status = "MATCHED"
            elif amount:
                status = "CONTRADICTED"
        explanation = {
            "MATCHED": "The extracted clause supports the reported promise.",
            "CONTRADICTED": "The extracted clause differs from the reported promise.",
            "AMBIGUOUS": "The clause needs a closer review before drawing a conclusion.",
        }[status]
    return {"claim_id": claim.get("id"), "category": category, "status": status,
            "promised_value": claim.get("value"), "document_value": document_value,
            "unit": claim.get("unit"), "evidence": evidence, "explanation": explanation}


@app.post("/api/verify")
def verify(payload: VerifyInput) -> dict[str, Any]:
    doc = documents.get(payload.document_id)
    if not doc:
        raise HTTPException(404, "This document is no longer available in this session.")
    findings = [verify_claim(claim, doc) for claim in payload.promises]
    return {"document_id": doc["id"], "document_hash": doc["sha256"], "findings": findings}


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str) -> dict[str, bool]:
    existed = documents.pop(document_id, None) is not None
    return {"deleted": existed}

