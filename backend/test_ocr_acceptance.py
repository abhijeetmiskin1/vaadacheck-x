"""A real image-only PDF exercises the deployed local OCR path."""
import io

from PIL import Image, ImageDraw, ImageFont

from main import extract_pdf


def make_image_only_pdf() -> bytes:
    image = Image.new("RGB", (1224, 1584), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=34)
    for index, line in enumerate((
        "LOAN AGREEMENT",
        "Loan amount: INR 100000",
        "Processing fee: INR 3000",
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
