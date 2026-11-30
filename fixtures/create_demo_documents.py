"""Generate fictional, text-based agreements for local product demos."""
from pathlib import Path
import zlib


def pdf_string(value: str) -> bytes:
    """Encode text for a PDF string using the standard WinAnsi font encoding."""
    encoded = value.encode("cp1252")
    escaped = encoded.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b"(" + escaped + b")"


def make_pdf(lines: list[str]) -> bytes:
    """Build a one-page, selectable-text PDF without a PDF framework dependency."""
    content = bytearray()
    y = 720  # 72 pt from the top of a US Letter page.
    for index, line in enumerate(lines):
        size = 15 if index == 0 else 12 if index == 1 else 11
        content.extend(f"BT /F1 {size} Tf 1 0 0 1 60 {y} Tm ".encode("ascii"))
        content.extend(pdf_string(line))
        content.extend(b" Tj ET\n")
        y -= 31 if index < 2 else 25

    compressed_content = zlib.compress(bytes(content))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(compressed_content)).encode("ascii")
        + b" /Filter /FlateDecode >>\nstream\n"
        + compressed_content
        + b"endstream",
    ]

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f\n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n\n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def make_multi_page_pdf(pages: list[list[str]]) -> bytes:
    """Build a selectable-text PDF with simple, separately capturable pages."""
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",  # Replaced with the page tree after page objects are allocated.
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>",
    ]
    page_refs = []
    for page_index, lines in enumerate(pages):
        page_number = 4 + page_index * 2
        content_number = page_number + 1
        page_refs.append(f"{page_number} 0 R".encode("ascii"))
        content = bytearray()
        y = 720
        for index, line in enumerate(lines):
            size = 15 if index == 0 else 12 if index == 1 else 11
            content.extend(f"BT /F1 {size} Tf 1 0 0 1 60 {y} Tm ".encode("ascii"))
            content.extend(pdf_string(line))
            content.extend(b" Tj ET\n")
            y -= 31 if index < 2 else 25
        compressed = zlib.compress(bytes(content))
        objects.extend([
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents "
            + f"{content_number} 0 R >>".encode("ascii"),
            b"<< /Length " + str(len(compressed)).encode("ascii")
            + b" /Filter /FlateDecode >>\nstream\n"
            + compressed + b"\nendstream",
        ])
    kids = b" ".join(page_refs)
    objects[1] = b"<< /Type /Pages /Kids [" + kids + b"] /Count " + str(len(pages)).encode("ascii") + b" >>"

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f\n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n\n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)

ROOT = Path(__file__).parent

VERSIONS = {
    "fictional-loan-agreement-v1.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT — NOT A REAL OFFER",
        "SAMPLE PERSONAL LOAN AGREEMENT | Version 1",
        "Borrower: Demo Citizen | Loan principal: INR 100000",
        "Annual interest rate: 12% per annum. The rate is fixed for this sample.",
        "A processing fee of INR 3000 will be deducted from the disbursement.",
        "Credit life insurance is mandatory for this sample loan.",
        "These terms are fictional and intended only to demonstrate VaadaCheck X.",
    ],
    "fictional-loan-agreement-v2.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT — NOT A REAL OFFER",
        "SAMPLE PERSONAL LOAN AGREEMENT | Version 2 (revised)",
        "Borrower: Demo Citizen | Loan principal: INR 100000",
        "Annual interest rate: 12% per annum. The rate is fixed for this sample.",
        "The processing fee is waived. Processing fee: INR 0.",
        "A one-time administration fee of INR 500 will be deducted at disbursement.",
        "Credit life insurance is mandatory for this sample loan.",
        "These terms are fictional and intended only to demonstrate VaadaCheck X.",
    ],
}

CAMERA_PAGES = [
    [
        "FICTIONAL CAMERA ACCEPTANCE — NOT A REAL OFFER",
        "SAMPLE PERSONAL LOAN AGREEMENT | Page 1 of 2",
        "Borrower: Demo Citizen | Loan principal: INR 100000",
        "Annual interest rate: 12% per annum. Fixed for this fictional sample.",
        "A processing fee of INR 3000 will be deducted from disbursement.",
        "Refer to page 2 for insurance and additional terms.",
    ],
    [
        "FICTIONAL CAMERA ACCEPTANCE — NOT A REAL OFFER",
        "SAMPLE PERSONAL LOAN AGREEMENT | Page 2 of 2",
        "Credit life insurance is mandatory for this fictional sample loan.",
        "The processing fee and insurance terms are part of this sample.",
        "These fictional terms exist only to test camera capture and OCR.",
        "No real lender, borrower, or financial offer is represented.",
    ],
]

LIFECYCLE_DOCUMENTS = {
    "fictional-lifecycle-agreement-v1.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE LOAN AGREEMENT | Version 1",
        "Loan principal: INR 100000.",
        "Processing fee: INR 3000.",
        "Credit life insurance is mandatory.",
    ],
    "fictional-lifecycle-agreement-v2.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE LOAN AGREEMENT | Version 2",
        "Loan principal: INR 100000.",
        "Processing fee: INR 0.",
        "Administration fee: INR 500, paid separately upfront.",
        "Credit life insurance is mandatory.",
        "Net disbursement: INR 100000.",
    ],
    "fictional-lifecycle-disclosure.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE KEY FACTS STATEMENT",
        "Loan principal: INR 100000.",
        "Processing fee: INR 0.",
        "Credit life insurance is optional.",
    ],
    "fictional-lifecycle-disbursement.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE DISBURSEMENT RECEIPT",
        "Net disbursement: INR 97000.",
    ],
    "fictional-lifecycle-amortization.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE FINANCIAL SCHEDULE",
        "Gross disbursement before deductions: INR 100000.",
        "Total of all disbursement deductions: INR 3000.",
        "Principal used to calculate installments: INR 100000.",
        "Nominal annual interest rate: 12%.",
        "Repayment duration: 12 months.",
        "Repayment schedule: fixed-rate, equal monthly reducing balance; starts month 1; no grace or balloon.",
    ],
}

REPAYMENT_DOCUMENTS = {
    "fictional-repayment-agreement.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE LOAN AGREEMENT | Repayment addendum",
        "Loan principal: INR 100000.",
        "Processing fee: INR 0.",
        "Administration fee: INR 500, paid separately upfront.",
        "Credit life insurance is mandatory.",
        "Net disbursement: INR 100000.",
        "Principal used to calculate installments: INR 100000.",
        "Nominal annual interest rate: 12%.",
        "Repayment duration: 12 months.",
        "Repayment schedule: fixed-rate, equal monthly reducing balance; starts month 1; no grace or balloon.",
        "Installment 1 due date: 2027-01-15.",
        "Installment 2 due date: 2027-02-15.",
    ],
    "fictional-repayment-match.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE PAYMENT RECEIPT",
        "Payment status: completed.",
        "Payment amount: INR 8884.88.",
        "Installment number: 1.",
        "Payment date: 2027-01-15.",
    ],
    "fictional-repayment-partial.pdf": [
        "FICTIONAL DEMONSTRATION DOCUMENT",
        "SAMPLE PAYMENT RECEIPT",
        "Payment status: completed.",
        "Payment amount: INR 8500.",
        "Installment number: 2.",
        "Payment date: 2027-02-15.",
    ],
}


if __name__ == "__main__":
    for filename, lines in (VERSIONS | LIFECYCLE_DOCUMENTS | REPAYMENT_DOCUMENTS).items():
        (ROOT / filename).write_bytes(make_pdf(lines))
    (ROOT / "fictional-camera-agreement-v1.pdf").write_bytes(make_multi_page_pdf(CAMERA_PAGES))
