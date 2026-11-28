from decimal import Decimal

import pytest

from revision import (
    ClauseEvidence,
    DocumentTerm,
    ReportedClaim,
    RevisionCategory,
    compare_revisions,
)


def evidence(document_id: str, page: int, text: str) -> ClauseEvidence:
    return ClauseEvidence(document_id=document_id, page=page, text=text)


def term(key: str, value, document_id: str, page: int, text: str, confidence=1.0, unit=None):
    return DocumentTerm(
        key=key, value=value, unit=unit, confidence=confidence,
        evidence=evidence(document_id, page, text),
    )


def test_v2_resolves_fee_and_keeps_insurance_conflict_and_new_charge():
    old = [
        term("processing_fee", Decimal("3000"), "v1", 1, "Processing fee: INR 3000", unit="INR"),
        term("insurance", "required", "v1", 2, "Insurance is mandatory", unit="condition"),
    ]
    new = [
        term("processing_fee", Decimal("0"), "v2", 2, "Processing fee waived: INR 0", unit="INR"),
        term("insurance", "required", "v2", 3, "Insurance is mandatory", unit="condition"),
        term("administration_fee", Decimal("500"), "v2", 4, "Administration fee: INR 500", unit="INR"),
    ]
    claims = [
        ReportedClaim(key="processing_fee", value=Decimal("0"), unit="INR", confirmed=True),
        ReportedClaim(key="insurance", value="optional", unit="condition", confirmed=True),
    ]

    result = compare_revisions("v1", "v2", old, new, claims, "hash-1", "hash-2")
    by_key = {item.key: item for item in result.changes}

    assert by_key["processing_fee"].category == RevisionCategory.RESOLVED
    assert by_key["processing_fee"].previous_conflicted_with_promise is True
    assert by_key["processing_fee"].current_conflicted_with_promise is False
    assert [item.document_id for item in by_key["processing_fee"].evidence] == ["v1", "v2"]
    assert by_key["insurance"].category == RevisionCategory.UNCHANGED
    assert by_key["insurance"].current_conflicted_with_promise is True
    assert by_key["administration_fee"].category == RevisionCategory.NEW_ADDITIONAL_TERM


def test_duplicate_digest_produces_no_change_events():
    result = compare_revisions(
        "v1", "copy", [term("processing_fee", Decimal("3000"), "v1", 1, "Fee 3000")],
        [], previous_document_hash="same", current_document_hash="same",
    )
    assert result.duplicate is True
    assert result.changes == []


def test_page_movement_and_wording_change_do_not_mean_financial_change():
    result = compare_revisions(
        "v1", "v2",
        [term("interest_rate", Decimal("12.5"), "v1", 1, "Annual interest rate: 12.5%", unit="percent")],
        [term("interest_rate", Decimal("12.50"), "v2", 4, "Rate of interest is 12.50% per annum", unit="percent")],
        [ReportedClaim(key="interest_rate", value=Decimal("12.5"), unit="percent", confirmed=True)],
    )
    assert len(result.changes) == 1
    assert result.changes[0].category == RevisionCategory.UNCHANGED
    assert [item.page for item in result.changes[0].evidence] == [1, 4]


def test_low_confidence_changed_value_requires_recheck():
    result = compare_revisions(
        "v1", "v2",
        [term("processing_fee", Decimal("3000"), "v1", 1, "INR 3000")],
        [term("processing_fee", Decimal("8000"), "v2", 1, "INR 8000?", confidence=0.4)],
        [ReportedClaim(key="processing_fee", value=Decimal("0"), unit="INR", confirmed=True)],
    )
    assert result.changes[0].category == RevisionCategory.NEEDS_RECHECK


def test_removed_and_new_contradictory_terms_are_classified():
    result = compare_revisions(
        "v1", "v2",
        [term("prepayment_fee", Decimal("0"), "v1", 2, "No prepayment fee")],
        [term("insurance", "required", "v2", 1, "Insurance is mandatory", unit="condition")],
        [ReportedClaim(key="insurance", value="optional", unit="condition", confirmed=True)],
    )
    by_key = {item.key: item.category for item in result.changes}
    assert by_key["prepayment_fee"] == RevisionCategory.REMOVED_TERM
    assert by_key["insurance"] == RevisionCategory.NEW_CONTRADICTION


def test_duplicate_keys_and_invalid_evidence_are_rejected():
    with pytest.raises(ValueError, match="Duplicate normalized term key"):
        compare_revisions(
            "v1", "v2",
            [term("processing_fee", Decimal("1"), "v1", 1, "INR 1")] * 2,
            [],
        )
    with pytest.raises(ValueError):
        ClauseEvidence(document_id="bad", page=0, text="fee")
