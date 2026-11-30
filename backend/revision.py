"""Evidence-preserving, deterministic document revision comparison.

This module compares already-extracted financial terms. It does not extract
terms from PDFs and deliberately treats uncertain extraction as a reason to
request review instead of inferring a financial change.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Sequence

from pydantic import BaseModel, ConfigDict, Field


class RevisionCategory(str, Enum):
    RESOLVED = "RESOLVED"
    UNCHANGED = "UNCHANGED"
    MODIFIED = "MODIFIED"
    NEW_CONTRADICTION = "NEW_CONTRADICTION"
    NEW_ADDITIONAL_TERM = "NEW_ADDITIONAL_TERM"
    REMOVED_TERM = "REMOVED_TERM"
    NEEDS_RECHECK = "NEEDS_RECHECK"


class ClauseEvidence(BaseModel):
    """Verbatim source for a normalized term in one document version."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    document_hash: str = ""
    page: int = Field(ge=1)
    text: str = Field(min_length=1)
    method: str = "pdf_text"
    start_offset: int | None = Field(default=None, ge=0)
    end_offset: int | None = Field(default=None, ge=0)


class DocumentTerm(BaseModel):
    """One normalized financial term extracted from an agreement version."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, description="Stable key such as processing_fee")
    value: Decimal | str | None
    unit: str | None = None
    condition: str | None = None
    timing: str | None = None
    collection_method: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    evidence: ClauseEvidence | None = None


class ReportedClaim(BaseModel):
    """A user-reported promise used as a comparison reference."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1)
    value: Decimal | str | None
    unit: str | None = None
    condition: str | None = None
    timing: str | None = None
    collection_method: str | None = None
    confirmed: bool = False


class RevisionChange(BaseModel):
    """A semantic change for one term, with both source versions retained."""

    model_config = ConfigDict(extra="forbid")

    key: str
    category: RevisionCategory
    previous: DocumentTerm | None = None
    current: DocumentTerm | None = None
    reported_promise: ReportedClaim | None = None
    previous_conflicted_with_promise: bool | None = None
    current_conflicted_with_promise: bool | None = None
    possible_replacement_for: str | None = None
    evidence: list[ClauseEvidence] = Field(default_factory=list)
    explanation: str


class RevisionComparison(BaseModel):
    """Comparison result; a duplicate digest produces no change events."""

    model_config = ConfigDict(extra="forbid")

    previous_document_id: str
    current_document_id: str
    previous_document_hash: str = ""
    current_document_hash: str = ""
    duplicate: bool = False
    changes: list[RevisionChange] = Field(default_factory=list)


def _canonical(value: Decimal | str | None) -> Decimal | str | None:
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, str):
        value = " ".join(value.casefold().split())
        try:
            number = Decimal(value.replace(",", ""))
        except InvalidOperation:
            return value
        return number if number.is_finite() else None
    return value


def _same_term(left: DocumentTerm, right: DocumentTerm) -> bool:
    return (
        _canonical(left.value) == _canonical(right.value)
        and (left.unit or "").casefold() == (right.unit or "").casefold()
        and (left.condition or "").casefold().strip() == (right.condition or "").casefold().strip()
        and left.timing == right.timing
        and left.collection_method == right.collection_method
    )


def compare_term_to_claim(term: DocumentTerm, claim: ReportedClaim | None) -> bool | None:
    """Return None when there is not enough confirmed data to compare."""
    if claim is None or not claim.confirmed:
        return None
    if term.value is None or claim.value is None or term.confidence < 0.75:
        return None
    if term.unit and claim.unit and term.unit.casefold() != claim.unit.casefold():
        return None
    if term.condition or claim.condition:
        return None
    if term.value == "not_required" or claim.value == "not_required":
        return None
    if ((claim.timing and term.timing != claim.timing)
            or (claim.collection_method and term.collection_method != claim.collection_method)):
        return None
    if term.timing in {"not_upfront", "refunded_after_repayment"} and term.value == Decimal(0):
        return None
    written, reported = _canonical(term.value), _canonical(claim.value)
    if written is None or reported is None or isinstance(written, Decimal) != isinstance(reported, Decimal):
        return None
    return written != reported


def _evidence(*terms: DocumentTerm | None) -> list[ClauseEvidence]:
    result: list[ClauseEvidence] = []
    seen: set[tuple[str, int, str]] = set()
    for term in terms:
        if term is None or term.evidence is None:
            continue
        evidence = term.evidence
        identity = (evidence.document_id, evidence.page, evidence.text)
        if identity not in seen:
            result.append(evidence)
            seen.add(identity)
    return result


def _term_map(terms: Sequence[DocumentTerm]) -> dict[str, DocumentTerm]:
    mapped: dict[str, DocumentTerm] = {}
    for term in terms:
        if term.key in mapped:
            raise ValueError(f"Duplicate normalized term key: {term.key}")
        mapped[term.key] = term
    return mapped


def compare_revisions(
    previous_document_id: str,
    current_document_id: str,
    previous_terms: Sequence[DocumentTerm],
    current_terms: Sequence[DocumentTerm],
    reported_claims: Sequence[ReportedClaim] = (),
    previous_document_hash: str = "",
    current_document_hash: str = "",
) -> RevisionComparison:
    """Compare term maps, preserving evidence and reported-promise outcomes.

    Equality is based on normalized value, unit, and condition. Page number,
    clause placement, and wording changes alone never create a financial
    modification. A matching non-empty digest short-circuits to a duplicate.
    """
    base = {
        "previous_document_id": previous_document_id,
        "current_document_id": current_document_id,
        "previous_document_hash": previous_document_hash,
        "current_document_hash": current_document_hash,
    }
    for expected_id, expected_hash, terms in (
        (previous_document_id, previous_document_hash, previous_terms),
        (current_document_id, current_document_hash, current_terms),
    ):
        for term in terms:
            evidence = term.evidence
            if evidence is None:
                continue
            if evidence.document_id != expected_id:
                raise ValueError(f"Term evidence belongs to a different document than {expected_id}.")
            if expected_hash and evidence.document_hash and evidence.document_hash != expected_hash:
                raise ValueError(f"Term evidence hash does not match document {expected_id}.")
    if previous_document_hash and previous_document_hash == current_document_hash:
        return RevisionComparison(**base, duplicate=True)

    old = _term_map(previous_terms)
    new = _term_map(current_terms)
    claims = {claim.key: claim for claim in reported_claims if claim.confirmed}
    changes: list[RevisionChange] = []

    for key in sorted(old.keys() | new.keys()):
        before = old.get(key)
        after = new.get(key)
        claim = claims.get(key)

        if (before is not None and after is not None and _same_term(before, after)
                and after.value is not None and min(before.confidence, after.confidence) >= 0.75):
            status = compare_term_to_claim(after, claim)
            changes.append(RevisionChange(
                key=key,
                category=RevisionCategory.UNCHANGED,
                previous=before,
                current=after,
                reported_promise=claim,
                previous_conflicted_with_promise=compare_term_to_claim(before, claim),
                current_conflicted_with_promise=status,
                evidence=_evidence(before, after),
                explanation=("The written term is unchanged; its previous finding remains applicable."
                             if status is True else "The normalized written term is unchanged across versions."),
            ))
            continue

        if before is None and after is not None:
            conflict = compare_term_to_claim(after, claim)
            if after.value is None or after.confidence < 0.75 or after.condition:
                category = RevisionCategory.NEEDS_RECHECK
                explanation = "The new term could not be read with enough confidence to classify."
            elif claim is None:
                category = RevisionCategory.NEW_ADDITIONAL_TERM
                explanation = "A financial term appears in this version without a confirmed reported promise."
            elif conflict is True:
                category = RevisionCategory.NEW_CONTRADICTION
                explanation = "The new written term differs from the confirmed reported promise."
            elif conflict is False:
                category = RevisionCategory.MODIFIED
                explanation = "A previously absent written term now supports the confirmed reported promise."
            else:
                category = RevisionCategory.NEEDS_RECHECK
                explanation = "The new written term and reported promise are not directly comparable yet."
            changes.append(RevisionChange(
                key=key, category=category, current=after, reported_promise=claim,
                previous_conflicted_with_promise=None,
                current_conflicted_with_promise=conflict,
                evidence=_evidence(after), explanation=explanation,
            ))
            continue

        if before is not None and after is None:
            if before.value is None or before.confidence < 0.75:
                category = RevisionCategory.NEEDS_RECHECK
                explanation = "The earlier term was uncertain and is absent from the new extraction."
            else:
                category = RevisionCategory.REMOVED_TERM
                explanation = "This term was not recovered from the new version. Its absence from the supplied evidence does not show that the obligation ended."
            changes.append(RevisionChange(
                key=key, category=category, previous=before, reported_promise=claim,
                previous_conflicted_with_promise=compare_term_to_claim(before, claim),
                current_conflicted_with_promise=None,
                evidence=_evidence(before), explanation=explanation,
            ))
            continue

        assert before is not None and after is not None
        old_conflict = compare_term_to_claim(before, claim)
        new_conflict = compare_term_to_claim(after, claim)
        if (before.value is None or after.value is None or min(before.confidence, after.confidence) < 0.75
                or (claim and (old_conflict is None or new_conflict is None))
                or before.condition or after.condition):
            category = RevisionCategory.NEEDS_RECHECK
            explanation = "At least one version has uncertain evidence; confirm the term before relying on this comparison."
        elif old_conflict is True and new_conflict is False:
            category = RevisionCategory.RESOLVED
            explanation = "The new written term now matches the confirmed reported promise."
        elif old_conflict is False and new_conflict is True:
            category = RevisionCategory.NEW_CONTRADICTION
            explanation = "The revised written term now differs from the confirmed reported promise."
        else:
            category = RevisionCategory.MODIFIED
            explanation = "The normalized financial term changed between document versions."
        changes.append(RevisionChange(
            key=key, category=category, previous=before, current=after,
            reported_promise=claim,
            previous_conflicted_with_promise=old_conflict,
            current_conflicted_with_promise=new_conflict,
            evidence=_evidence(before, after), explanation=explanation,
        ))

    # Detect same-amount charge substitution as a possible relationship only.
    # The change remains a newly introduced term; the model does not infer intent.
    additions = [change for change in changes if change.category == RevisionCategory.NEW_ADDITIONAL_TERM
                 and isinstance(change.current.value if change.current else None, Decimal)]
    for addition in additions:
        for other in changes:
            if other is addition or other.previous is None or other.current is None:
                continue
            if other.category not in {RevisionCategory.RESOLVED, RevisionCategory.MODIFIED}:
                continue
            old_amount, new_amount = _canonical(other.previous.value), _canonical(other.current.value)
            added_amount = _canonical(addition.current.value)
            same_unit = (other.previous.unit or "").casefold() == (addition.current.unit or "").casefold()
            if isinstance(old_amount, Decimal) and old_amount == added_amount and old_amount != new_amount and same_unit:
                addition.possible_replacement_for = other.key
                addition.explanation = (
                    f"The {other.key.replace('_', ' ')} changed to {other.current.value}, while a new "
                    f"{addition.key.replace('_', ' ')} of the same amount appears. The documents do not establish whether these charges are related."
                )
                break

    return RevisionComparison(**base, changes=changes)
