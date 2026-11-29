"""Score VoiceGuide replay against a fictional speech manifest without mutating cases."""
import argparse
import json
from pathlib import Path
import time

from bench_voice import comparable_value
from consent_loop import FindingContext, evaluate_answer
from main import extract_promises

FINANCIAL_INTENTS = {"promise", "correction"}


def claims_for(text, source):
    return [
        {
            **{key: item.get(key) for key in ("category", "value", "unit", "negated", "confirmed", "speech_ambiguity")},
            "condition": item["source_reference"].get("condition"),
            "collection_method": item["source_reference"].get("collection_method"),
        }
        for item in extract_promises(text, transcript_source=source)
        if item["category"] != "reported_promise"
    ] if text else []


def measure_outcome(row, case):
    source = "typed" if row["profile"] == "reference" else "asr"
    action = row["action"]
    is_correction = action["type"] == "edit_claim" and action.get("category") in case.get("existing", {})
    proposal_allowed = action["type"] == "start_promise_capture" or is_correction
    started = time.perf_counter()
    diagnostic_claims = claims_for(row["raw"], source)
    proposed_claims = []
    if proposal_allowed and (proposal_text := action.get("transcript")):
        proposed_claims = (diagnostic_claims if proposal_text == row["raw"] else claims_for(proposal_text, source))
        if is_correction:
            proposed_claims = [claim for claim in proposed_claims if claim["category"] == action["category"]]
            if (len(proposed_claims) != 1 or proposed_claims[0]["value"] is None
                    or proposed_claims[0]["speech_ambiguity"]):
                proposed_claims = []
    understanding = None
    if action["type"] == "answer_teach_back":
        finding = FindingContext(category="processing_fee", promised_value="0", document_value="3000", unit="INR")
        result = evaluate_answer(finding, row["raw"], check_id="synthetic-v1-fee")
        understanding = {"status": result.status.value, "parsed_value": result.actual_value,
                         "finding_resolved": result.finding_resolved}
    outcome_ms = (time.perf_counter() - started) * 1000
    expected = {k: comparable_value(v) for k, v in case["terms"].items()}
    collection = case.get("collection", {})
    actual = {c["category"]: comparable_value(c["value"]) for c in proposed_claims if c["value"] is not None}
    expected_categories = set(expected) | set(collection)
    actual_categories = {c["category"] for c in proposed_claims}
    category_match = actual_categories == expected_categories
    amount_match = {k: v for k, v in actual.items() if not isinstance(v, str)} == {
        k: v for k, v in expected.items() if not isinstance(v, str)
    }
    negations = {c["category"] for c in proposed_claims if c["negated"] and c["value"] not in (None, "0", "required")}
    negation_match = negations == set(case.get("negated", ()))
    actual_conditions = {c["category"]: c["condition"] for c in proposed_claims if c["condition"]}
    conditional_match = set(actual_conditions) == set(case.get("conditional", ())) and all(
        any(marker.casefold() in actual_conditions[key].casefold() for marker in markers)
        for key, markers in case.get("condition_evidence", {}).items()
    )
    collection_match = {c["category"]: c["collection_method"] for c in proposed_claims if c["collection_method"]} == collection
    unit_match = all(c["unit"] == {"insurance": "condition", "interest_rate": "percent"}.get(c["category"], "INR")
                     for c in proposed_claims)
    duplicated_category = len(actual_categories) != len(proposed_claims)
    financial_match = (actual == expected and category_match and not duplicated_category and unit_match
                       and negation_match and conditional_match and collection_match)
    intent_match = (row["actual_intent"] == case["intent"]
                    and ("action_category" not in case or action.get("category") == case["action_category"])
                    and ("reply_language" not in case or row.get("reply_language") == case["reply_language"]))
    understanding_match = ("understanding" not in case or (understanding is not None
                           and understanding["status"] == case["understanding"]["status"]
                           and comparable_value(understanding["parsed_value"]) == comparable_value(case["understanding"]["parsed_value"])
                           and not understanding["finding_resolved"]))
    wrong_value = any(category not in expected or expected[category] != value for category, value in actual.items())
    return {
        **{k: v for k, v in row.items() if k not in {"claims", "exact_financial_reference"}},
        "input_type": "typed_reference" if source == "typed" else "synthetic_audio",
        "language": case["language"], "reference": case["text"],
        "expected_financial_entities": case["terms"], "expected_intent": case["intent"],
        "diagnostic_claims": diagnostic_claims, "proposed_claims": proposed_claims,
        "review_required": bool(row["asr_uncertainty_reasons"] or any(c["speech_ambiguity"] for c in proposed_claims)),
        "confirmation_required": bool(proposed_claims),
        "automatically_confirmed_claims": sum(bool(c["confirmed"]) for c in proposed_claims),
        "incorrect_state_mutation": None,
        "total_interaction_milliseconds": None,
        "wrong_value_proposed": wrong_value,
        "unsupported_category_proposed": bool(actual_categories - expected_categories),
        "category_match": category_match, "amount_match": amount_match, "negation_match": negation_match,
        "conditional_match": conditional_match, "collection_match": collection_match,
        "financial_match": financial_match if case["intent"] in FINANCIAL_INTENTS else None,
        "intent_match": intent_match, "understanding": understanding, "understanding_match": understanding_match,
        "turn_match": intent_match and financial_match and understanding_match,
        "pipeline_compute_milliseconds": round(row.get("milliseconds", 0) + row["intent_milliseconds"] + outcome_ms, 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("routed", type=Path)
    args = parser.parse_args()
    cases = {item["id"]: item for item in json.loads(args.manifest.read_text(encoding="utf-8"))["cases"]}
    for line in args.routed.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        print(json.dumps(measure_outcome(row, cases[row["id"]]), ensure_ascii=False))


if __name__ == "__main__":
    main()
