"""A real image-only PDF exercises the deployed local OCR path."""
import fitz

from main import extract_pdf


def make_image_only_pdf() -> bytes:
    source = fitz.open()
    page = source.new_page(width=612, height=792)
    for index, line in enumerate((
        "LOAN AGREEMENT",
        "Loan amount: INR 100000",
        "Processing fee: INR 3000",
        "Insurance is optional.",
        "Interest rate: 12 percent per annum.",
    )):
        page.insert_text((64, 100 + index * 45), line, fontsize=20 if index == 0 else 16, fontname="helv")
    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)

    scanned = fitz.open()
    image_page = scanned.new_page(width=612, height=792)
    image_page.insert_image(image_page.rect, pixmap=pixmap)
    assert image_page.get_text().strip() == ""
    return scanned.tobytes()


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
