"""A real image-only PDF exercises the deployed local OCR path."""
import io
from pathlib import Path
import re
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageFont
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from main import app, extract_pdf, pytesseract

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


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


def test_incomplete_ocr_reports_not_ready_and_preserves_selectable_pdf_and_case(monkeypatch, tmp_path):
    command = pytesseract.pytesseract.tesseract_cmd
    listing = subprocess.check_output([command, "--list-langs"], text=True, timeout=3)
    directory = re.search(r'"([^"]+)"', listing)
    assert directory, listing
    shutil.copyfile(Path(directory.group(1)) / "eng.traineddata", tmp_path / "eng.traineddata")
    native_pdf = (FIXTURES / "fictional-loan-agreement-v1.pdf").read_bytes()
    scan = make_image_only_pdf(fee=0)
    image = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(image, format="PNG")

    with TestClient(app, base_url="http://localhost") as client:
        case_id = client.post("/api/cases", json={}).json()["case_id"]

        def upload(data, file_type, **fields):
            media_type = "application/pdf" if file_type == "pdf" else "image/png"
            return client.post(
                "/api/documents", data={"case_id": case_id, **fields},
                files={"file": (f"agreement.{file_type}", data, media_type)},
            )

        try:
            with monkeypatch.context() as missing:
                missing.setenv("TESSDATA_PREFIX", str(tmp_path))
                capabilities = client.get("/api/capabilities").json()["capabilities"]
                ocr = capabilities["local_ocr"]
                assert capabilities["pdf_text"]["available"]
                assert not ocr["available"] and not ocr["languages"]
                assert "English (eng) and Hindi (hin)" in ocr["detail"]

                first = upload(native_pdf, "pdf")
                assert first.status_code == 200, first.text
                original = first.json()
                assert original["pages"][0]["method"] == "pdf_text"

                for data, file_type in ((scan, "pdf"), (image.getvalue(), "png")):
                    failed = upload(data, file_type, parent_document_id=original["id"])
                    assert failed.status_code == 503, failed.text
                    assert failed.json()["detail"] == ocr["detail"]

                (tmp_path / "hin.traineddata").write_bytes(b"invalid traineddata")
                assert not client.get("/api/capabilities").json()["capabilities"]["local_ocr"]["available"]
                assert client.get(f"/api/cases/{case_id}").json()["case"]["active_document_id"] == original["id"]

            recovered = client.get("/api/capabilities").json()["capabilities"]["local_ocr"]
            assert recovered["available"] and recovered["languages"] == ["eng", "hin"]
            retried = upload(scan, "pdf", parent_document_id=original["id"])
            assert retried.status_code == 200, retried.text
            assert retried.json()["pages"][0]["method"] == "ocr"
        finally:
            client.delete(f"/api/cases/{case_id}")


@pytest.mark.parametrize("privacy_mode", ["temporary", "saved"])
def test_upload_rejects_a_stale_or_replayed_agreement_revision(monkeypatch, privacy_mode):
    with TestClient(app, base_url="http://localhost") as client:
        case_id = client.post("/api/cases", json={"privacy_mode": privacy_mode}).json()["case_id"]
        other_case = client.post("/api/cases", json={"privacy_mode": privacy_mode}).json()["case_id"]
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

            def unavailable_ocr(_data):
                raise HTTPException(503, "Fictional OCR outage")

            monkeypatch.setattr("main.extract_pdf", unavailable_ocr)
            active_retry = upload(revised)
            assert active_retry.status_code == 200 and active_retry.json()["duplicate"]
            assert active_retry.json()["id"] == revised_id
            assert active_retry.json()["pages"] == second.json()["pages"]
            stale_parent = upload(original, parent_document_id=original_id)
            assert stale_parent.status_code == 409 and "current agreement changed" in stale_parent.json()["detail"]
            old_replay = upload(original, parent_document_id=revised_id)
            assert old_replay.status_code == 409 and "older agreement" in old_replay.json()["detail"]
            assert upload(revised, parent_document_id="unknown").status_code == 404
            cross_case_upload = client.post("/api/documents", data={"case_id": other_case},
                                            files={"file": ("agreement.pdf", revised, "application/pdf")})
            assert cross_case_upload.status_code == 503
            assert client.get(f"/api/cases/{case_id}").json()["case"]["active_document_id"] == revised_id
            assert client.delete(f"/api/documents/{revised_id}", params={"case_id": case_id}).json()["deleted"]
            assert client.get(f"/api/cases/{case_id}").json()["case"]["active_document_id"] is None
        finally:
            client.delete(f"/api/cases/{case_id}")
            client.delete(f"/api/cases/{other_case}")
