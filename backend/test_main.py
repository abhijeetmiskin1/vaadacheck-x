from main import extract_promises, verify_claim


def test_mixed_language_promises_extract_fee_and_insurance():
    claims = extract_promises("Agent ne bola mujhe ek lakh ka loan milega, processing fee zero hai, insurance optional hai aur interest rate 12 percent rahega.")
    values = {(claim["category"], claim["value"]) for claim in claims}
    assert ("principal", "100000") in values
    assert ("processing_fee", "0") in values
    assert ("insurance", "optional") in values
    insurance = next(claim for claim in claims if claim["category"] == "insurance")
    assert insurance["unit"] == "condition"
    assert ("interest_rate", "12") in values


def test_fee_contradiction_uses_document_evidence():
    doc = {"id": "doc1", "sha256": "abc", "pages": [{"page": 1, "text": "Processing fee of INR 3000 will be deducted from disbursement.", "method": "pdf_text"}]}
    claim = {"id": "c1", "category": "processing_fee", "value": "0", "unit": "INR"}
    result = verify_claim(claim, doc)
    assert result["status"] == "CONTRADICTED"
    assert result["document_value"] == "3000"
    assert result["evidence"]["page"] == 1


def test_principal_after_loan_label_is_supported():
    claims = extract_promises("Loan amount INR 100000, processing fee zero.")
    assert ("principal", "100000") in {(claim["category"], claim["value"]) for claim in claims}


def test_optional_insurance_matches_consent_language():
    doc = {"id": "doc1", "sha256": "abc", "pages": [{"page": 2, "text": "Insurance cover is optional and subject to borrower consent.", "method": "pdf_text"}]}
    result = verify_claim({"id": "c2", "category": "insurance", "value": "optional"}, doc)
    assert result["status"] == "MATCHED"


def test_missing_clause_is_not_invented():
    doc = {"id": "doc1", "sha256": "abc", "pages": [{"page": 1, "text": "Loan principal INR 100000.", "method": "pdf_text"}]}
    result = verify_claim({"id": "c3", "category": "processing_fee", "value": "0"}, doc)
    assert result["status"] == "NOT_FOUND"
    assert result["evidence"] is None

