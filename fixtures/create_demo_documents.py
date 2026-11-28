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

for filename, lines in VERSIONS.items():
    (ROOT / filename).write_bytes(make_pdf(lines))
