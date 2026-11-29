from decimal import Decimal

import pytest
from fastapi import HTTPException

import main
from financial_intelligence import detect_speech_ambiguities, interpret_financial_text
from persistence import CaseRecord


def _temporary_case(monkeypatch):
    case = CaseRecord(privacy_mode="temporary")
    state = {"record": case, "claims": {}, "findings": [], "checks": [], "revisions": []}
    monkeypatch.setitem(main.temporary_cases, case.case_id, state)
    return case.case_id, state


def test_currency_context_lock_suggests_lakh_without_rewriting_raw_asr():
    raw = "Agent promised one lock rupees and no processing fee."
    ambiguity = detect_speech_ambiguities(raw)
    assert len(ambiguity) == 1
    assert ambiguity[0].raw_text == "one lock rupees"
    assert ambiguity[0].candidate_text == "one lakh rupees"
    assert ambiguity[0].candidate_value == Decimal("100000")

    claims = main.extract_promises(raw, transcript_source="asr")
    principal = next(claim for claim in claims if claim["category"] == "principal")
    assert principal["value"] is None
    assert principal["candidate_interpretation"]["value"] == "100000"
    assert principal["source_reference"]["raw_transcript"] == raw
    assert principal["source_reference"]["transcript_source"] == "asr"
    assert principal["confirmed"] is False


def test_legitimate_lock_in_does_not_create_a_principal_or_lakh_candidate():
    text = "This loan has a 6 month lock-in period."
    assert detect_speech_ambiguities(text) == []
    assert not any(item.concept.value == "principal" for item in interpret_financial_text(text))
    claims = main.extract_promises(text, transcript_source="asr")
    assert not any(claim["category"] == "principal" for claim in claims)


def test_unclear_fee_amount_never_revises_confirmed_values_or_invents_principal(monkeypatch):
    utterance = "The processing fee is one lock rupees."
    parsed = main.extract_promises(utterance, transcript_source="asr")
    assert [(c["category"], c["value"]) for c in parsed] == [("processing_fee", None)]
    assert [c["value"] for c in parsed[0]["speech_ambiguity"]["candidates"]] == ["100000"]
    case_id, state = _temporary_case(monkeypatch)
    saved = main.promises(main.PromiseInput(
        case_id=case_id, transcript="Loan amount INR 150000 and processing fee INR 3000."
    ))["claims"]
    revisions = {c["id"]: c["revision"] for c in saved}
    main.confirm_claims(main.ClaimConfirmInput(case_id=case_id, claim_ids=list(revisions), claim_revisions=revisions))
    before = state["claims"].copy()
    with pytest.raises(HTTPException) as error:
        main.promises(main.PromiseInput(case_id=case_id, transcript=utterance, transcript_source="asr"))
    assert error.value.status_code == 422
    assert state["claims"] == before


def test_amount_shorthand_requires_the_existing_principal_target(monkeypatch):
    case_id, state = _temporary_case(monkeypatch)
    main.promises(main.PromiseInput(case_id=case_id, transcript="Loan amount INR 100000 and processing fee INR 3000."))
    raw = "Nahi, amount ek lakh nahi, dedh lakh hai."
    result = main.promises(main.PromiseInput(case_id=case_id, transcript=raw, correction_category="principal"))
    corrected, = result["claims"]
    assert corrected["category"] == "principal" and Decimal(corrected["value"]) == Decimal("150000")
    assert not corrected["confirmed"] and corrected["revision"] == 2
    assert corrected["source_reference"]["raw_transcript"] == raw
    assert next(c for c in state["claims"].values() if c.category == "processing_fee").revision_number == 1


def test_decimal_interest_rate_is_not_truncated_to_its_fractional_digit():
    rate = next(item for item in interpret_financial_text("Interest rate is 12.5% per year")
                if item.concept.value == "interest_rate")
    assert rate.value == Decimal("12.5")


def test_optional_not_mandatory_is_consistent_obligation_wording():
    insurance = next(item for item in interpret_financial_text("Insurance is optional, not mandatory")
                     if item.concept.value == "insurance_obligation")
    assert insurance.obligation == "optional"
    assert insurance.negated is False


def test_later_fee_amount_is_not_mistaken_for_zero_upfront_total_fee():
    fee = next(item for item in interpret_financial_text(
        "No upfront processing fee but 2,000 rupees is deducted later")
        if item.concept.value == "processing_fee")
    assert fee.value == Decimal("2000")
    assert fee.timing == "not_upfront"
    assert fee.collection_method == "deducted_later"


def test_ambiguous_claim_requires_revision_bound_user_resolution(monkeypatch):
    case_id, state = _temporary_case(monkeypatch)
    result = main.promises(main.PromiseInput(
        case_id=case_id, transcript_source="asr",
        transcript="Agent promised one lock rupees.",
    ))
    principal = next(claim for claim in result["claims"] if claim["category"] == "principal")
    claim_id = principal["id"]
    with pytest.raises(HTTPException) as error:
        main.confirm_claims(main.ClaimConfirmInput(
            case_id=case_id, claim_ids=[claim_id], claim_revisions={claim_id: 1},
        ))
    assert error.value.status_code == 409

    changed = main.update_claim_values(main.ClaimUpdateInput(
        case_id=case_id,
        claims=[main.ClaimValueUpdate(claim_id=claim_id, normalized_value="100000", expected_revision=1)],
    ))["claims"][0]
    assert changed["revision_number"] == 2
    resolution = changed["source_reference"]["speech_resolution"]
    assert resolution["status"] == "citizen_confirmed_candidate"
    assert resolution["raw_transcript"] == "Agent promised one lock rupees."

    with pytest.raises(HTTPException) as stale_update:
        main.update_claim_values(main.ClaimUpdateInput(
            case_id=case_id,
            claims=[main.ClaimValueUpdate(claim_id=claim_id, normalized_value="150000", expected_revision=1)],
        ))
    assert stale_update.value.status_code == 409
    with pytest.raises(HTTPException) as stale_confirm:
        main.confirm_claims(main.ClaimConfirmInput(
            case_id=case_id, claim_ids=[claim_id], claim_revisions={claim_id: 1},
        ))
    assert stale_confirm.value.status_code == 409

    confirmed = main.confirm_claims(main.ClaimConfirmInput(
        case_id=case_id, claim_ids=[claim_id], claim_revisions={claim_id: 2},
    ))
    assert confirmed["confirmed_claim_ids"] == [claim_id]
    assert state["claims"][claim_id].confirmed is True


def test_skipped_ambiguous_claim_stays_unconfirmed(monkeypatch):
    case_id, state = _temporary_case(monkeypatch)
    result = main.promises(main.PromiseInput(
        case_id=case_id, transcript_source="asr",
        transcript="Agent said one lock rupees and processing fee zero.",
    ))
    claims = {claim["category"]: claim for claim in result["claims"]}
    fee_id = claims["processing_fee"]["id"]
    principal_id = claims["principal"]["id"]
    main.update_claim_values(main.ClaimUpdateInput(
        case_id=case_id,
        claims=[main.ClaimValueUpdate(claim_id=principal_id, normalized_value="100000", expected_revision=1)],
    ))
    main.confirm_claims(main.ClaimConfirmInput(
        case_id=case_id, claim_ids=[fee_id, principal_id], claim_revisions={fee_id: 1, principal_id: 2},
    ))
    main.confirm_claims(main.ClaimConfirmInput(
        case_id=case_id, claim_ids=[fee_id], claim_revisions={fee_id: 1, principal_id: 2},
    ))
    assert state["claims"][fee_id].confirmed is True
    assert state["claims"][principal_id].confirmed is False


def test_verification_omits_skipped_ambiguous_principal(monkeypatch):
    case_id, state = _temporary_case(monkeypatch)
    result = main.promises(main.PromiseInput(
        case_id=case_id, transcript_source="asr",
        transcript="Agent said one lock rupees and processing fee zero.",
    ))
    claims = {claim["category"]: claim for claim in result["claims"]}
    fee_id = claims["processing_fee"]["id"]
    principal_id = claims["principal"]["id"]
    main.update_claim_values(main.ClaimUpdateInput(
        case_id=case_id,
        claims=[main.ClaimValueUpdate(claim_id=principal_id, normalized_value="100000", expected_revision=1)],
    ))
    main.confirm_claims(main.ClaimConfirmInput(
        case_id=case_id, claim_ids=[fee_id, principal_id], claim_revisions={fee_id: 1, principal_id: 2},
    ))
    # Explicitly omitting a previously confirmed claim makes it unconfirmed.
    main.confirm_claims(main.ClaimConfirmInput(
        case_id=case_id, claim_ids=[fee_id], claim_revisions={fee_id: 1, principal_id: 2},
    ))
    document_id = "speech-skip-doc"
    document = {"id": document_id, "case_id": case_id, "name": "synthetic.pdf", "sha256": "hash",
        "pages": [{"page": 1, "text": "Loan amount INR 100000. Processing fee INR 0.",
                   "method": "pdf_text", "quality": 1.0}], "version": 1}
    monkeypatch.setitem(main.temporary_documents, document_id, document)
    state["record"] = state["record"].model_copy(update={"active_document_id": document_id})
    monkeypatch.setitem(main.temporary_evidence, case_id, {document_id: {}})
    verification = main.verify(main.VerifyInput(case_id=case_id, document_id=document_id, promises=[]))
    assert all(finding.get("category") != "principal" for finding in verification["findings"])
    assert state["claims"][principal_id].confirmed is False
