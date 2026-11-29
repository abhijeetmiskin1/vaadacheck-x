"""Build exact portable bytes with an independently retainable SHA-256 digest."""
from hashlib import sha256
import json
from typing import Literal


Section = Literal["claims", "documents", "findings", "understanding", "revisions", "clarifications", "costs", "quotes"]
DEFAULT_SECTIONS: tuple[Section, ...] = ("claims", "documents", "findings")


def _pick(item, *fields):
    return {field: item[field] for field in fields if field in item}


def _citation(item, include_text):
    if not item:
        return None
    return _pick(item, "document_id", "document_hash", "document_version", "page", "method", "quality",
                 *(('text',) if include_text else ()))


def _cost_fields(value, include_text):
    if isinstance(value, list):
        return [_cost_fields(item, include_text) for item in value]
    if isinstance(value, dict):
        return {key: _citation(item, include_text) if key == "evidence" else _cost_fields(item, include_text)
                for key, item in value.items() if key not in {"name", "scenario"}
                and (include_text or key != "condition")}
    return value


def build_evidence_package(sections, snapshot, lifecycle, costs, app_version):
    quotes = "quotes" in sections
    case = snapshot["case"]
    package = {"schema_version": 1, "app_version": app_version, "sections": sorted(set(sections)),
               "case": _pick(case, "case_id", "active_document_id")}
    if "claims" in sections:
        package["claims"] = [_pick(item, "claim_id", "category", "normalized_value", "unit", "revision_number")
                             for item in snapshot["claims"] if item["confirmed"]]
    if "documents" in sections:
        package["documents"] = [
            _pick(item, "id", "document_id", "sha256", "version", "version_number", "parent_document_id", "source_document_type")
            for item in snapshot["documents"]
        ] + [_pick(item, "id", "sha256", "source_type", "relationship", "related_document_id")
             for item in lifecycle.get("documents", [])]
    if "findings" in sections:
        package["findings"] = [
            _pick(item, "finding_id", "category", "status", "promised_value", "document_value", "unit", "document_unit")
            | {"evidence": _citation(item.get("evidence"), quotes)} for item in snapshot["findings"]
        ]
        package["cross_document_findings"] = [
            _pick(item, "category", "status", "agreement_value", "supporting_value", "difference", "comparison_category")
            | {source: _citation(item.get(source), quotes) for source in ("evidence", "agreement_evidence")}
            for item in lifecycle.get("comparisons", [])
        ]
    if "understanding" in sections:
        package["understanding"] = [_pick(item, "check_id", "finding_id", "document_id", "question_type",
            "evaluation_result", "invalidated", *(('asked_question', 'actual_user_response') if quotes else ()))
            for item in snapshot["understanding_checks"]]
    if "revisions" in sections:
        package["revisions"] = [
            _pick(item, "new_document_id", "previous_document_id", "invalidated_check_ids")
            | {"changes": [_pick(change, "key", "category", "current_conflicted_with_promise")
                           for change in item.get("changed_terms", [])]} for item in snapshot["revisions"]
        ]
    if "clarifications" in sections:
        package["clarifications"] = [
            _pick(item, "id", "issue_id", "state", "issue_state", "related_document_id") |
            {"events": [_pick(event, "id", "kind", "created_at", "document_id", *(('text',) if quotes else ()))
                        for event in item.get("events", [])]}
            for item in lifecycle.get("clarifications", [])
        ]
    if "costs" in sections:
        package["costs"] = _cost_fields(costs, quotes)
    payload = (json.dumps(package, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    return payload, sha256(payload).hexdigest()
