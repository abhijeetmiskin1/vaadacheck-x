"""Regression checks for text extraction and positional evidence on loan PDFs."""
from pathlib import Path

from main import extract_pdf


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_loan_pdf_text_and_bounding_boxes_are_preserved():
    data = (FIXTURES / "fictional-loan-agreement-v1.pdf").read_bytes()

    text, pages = extract_pdf(data)

    assert "INR 100000" in text
    assert pages[0]["method"] == "pdf_text"
    assert pages[0]["text"] == text
    assert pages[0]["boxes"]
    assert all(len(box["bbox"]) == 4 for box in pages[0]["boxes"])
    assert all(box["bbox"][2] >= box["bbox"][0] for box in pages[0]["boxes"])


def test_second_loan_revision_remains_extractable():
    data = (FIXTURES / "fictional-loan-agreement-v2.pdf").read_bytes()

    text, pages = extract_pdf(data)

    assert "INR 100000" in text
    assert "INR 500" in text
    assert len(pages) == 1
    assert pages[0]["method"] == "pdf_text"
