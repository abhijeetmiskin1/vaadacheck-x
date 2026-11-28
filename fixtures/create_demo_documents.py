"""Generate fictional, text-based agreements for local product demos."""
from pathlib import Path
import fitz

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
    document = fitz.open()
    page = document.new_page()
    y = 72
    for index, line in enumerate(lines):
        size = 15 if index == 0 else 12 if index == 1 else 11
        page.insert_text((60, y), line, fontsize=size)
        y += 31 if index < 2 else 25
    document.save(ROOT / filename)
