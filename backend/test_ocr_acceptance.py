"""A real image-only PDF exercises the deployed local OCR path."""
import io

from PIL import Image, ImageDraw, ImageFont
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from main import app, extract_pdf, pytesseract


def make_image_only_pdf(fee: int = 3000) -> bytes:
    image = Image.new("RGB", (1224, 1584), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=34)
    for index, line in enumerate((
        "LOAN AGREEMENT",
        "Loan amount: INR 100000",
        f"Processing fee: INR {fee}",
        "Insurance is optional.",
        "Interest rate: 12 percent per annum.",
    )):
        draw.text((128, 200 + index * 90), line, fill="black", font=font)
    output = io.BytesIO()
    image.save(output, format="PDF", resolution=144)
    return output.getvalue()


def test_scanned_pdf_uses_ocr_and_retains_financial_clause_evidence():
    text, pages = extract_pdf(make_image_only_pdf())

    assert "Processing fee: INR 3000" in text
    assert len(pages) == 1
    page = pages[0]
    assert page["method"] == "ocr"
    assert page["quality"] >= 0.8
    fee_line = next(line for line in page["text"].splitlines() if "Processing fee" in line)
    assert fee_line == "Processing fee: INR 3000"
    evidence_box = next(box for box in page["boxes"] if box["text"] == fee_line)
    assert len(evidence_box["bbox"]) == 4


def test_scan_timeout_names_the_page_and_offers_recovery(monkeypatch):
    def timed_out(*args, timeout, **kwargs):
        assert 0 < timeout <= 12
        raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(pytesseract, "image_to_data", timed_out)
    with pytest.raises(HTTPException) as error:
        extract_pdf(make_image_only_pdf())
    assert error.value.status_code == 422
    assert "Page 1" in error.value.detail
    assert "clearer image" in error.value.detail


def test_upload_rejects_a_stale_or_replayed_agreement_revision():
    with TestClient(app) as client:
        case_id = client.post("/api/cases", json={}).json()["case_id"]
        original = make_image_only_pdf()
        revised = make_image_only_pdf(fee=0)

        def upload(contents, **form):
            return client.post("/api/documents", data={"case_id": case_id, **form},
                               files={"file": ("agreement.pdf", contents, "application/pdf")})

        try:
            first = upload(original)
            assert first.status_code == 200, first.text
            original_id = first.json()["id"]
            repeat = upload(original, parent_document_id=original_id)
            assert repeat.status_code == 200 and repeat.json()["duplicate"]
            second = upload(revised, parent_document_id=original_id)
            assert second.status_code == 200, second.text
            revised_id = second.json()["id"]
            assert second.json()["parent_document_id"] == original_id
            assert upload(original, parent_document_id=original_id).status_code == 409
            assert upload(original, parent_document_id=revised_id).status_code == 409
            assert upload(revised, parent_document_id="unknown").status_code == 404
            assert client.get(f"/api/cases/{case_id}").json()["case"]["active_document_id"] == revised_id
            assert client.delete(f"/api/documents/{revised_id}", params={"case_id": case_id}).json()["deleted"]
            assert client.get(f"/api/cases/{case_id}").json()["case"]["active_document_id"] is None
        finally:
            client.delete(f"/api/cases/{case_id}")
