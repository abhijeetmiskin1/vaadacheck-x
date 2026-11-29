"""Measure actual local transcription on a manifest of synthetic WAV files."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
import resource
import time
import unicodedata

from main import extract_promises
from voice import (
    MAX_SEGMENT_COMPRESSION_RATIO,
    MIN_SEGMENT_LOG_PROBABILITY,
    MODEL_ASSETS,
    SUPPORTED_SPEECH_LANGUAGES,
    _decode_recording,
    _get_model,
)

BASELINE_HOTWORDS = (
    "lakh, ek lakh, एक लाख, rupees, rupaye, रुपये, hazaar, हजार, "
    "crore, करोड़, thousand, loan amount, interest rate, APR, EMI, "
    "processing fee, insurance, disbursement, administration fee, ब्याज, किस्त"
)
PROFILES = {
    "baseline": {"beam_size": 1, "vad_filter": True, "hotwords": BASELINE_HOTWORDS},
    "plain": {"beam_size": 3, "vad_filter": True},
    "hindi": {"beam_size": 3, "vad_filter": True, "language": "hi"},
    "reference-language": {"beam_size": 3, "vad_filter": True},
}


def comparable_value(value):
    text = str(value)
    return Decimal(text) if re.fullmatch(r"-?\d+(?:\.\d+)?", text) else text


def normalize_transcript(value):
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\u0900-\u097f.%-]", " ", normalized)).strip()


def word_errors(reference, hypothesis):
    wanted = normalize_transcript(reference).split()
    actual = normalize_transcript(hypothesis).split()
    prior = list(range(len(actual) + 1))
    for i, expected in enumerate(wanted, 1):
        current = [i]
        for j, observed in enumerate(actual, 1):
            current.append(min(current[-1] + 1, prior[j] + 1, prior[j - 1] + (expected != observed)))
        prior = current
    return {"edits": prior[-1], "reference_words": len(wanted)}


def measure(model, audio_path, case, profile):
    start = time.perf_counter()
    samples = _decode_recording(audio_path.read_bytes())
    decoded_at = time.perf_counter()
    options = dict(PROFILES[profile])
    if profile == "reference-language" and case["language"] in ("en", "hi"):
        options["language"] = case["language"]
    segments, info = model.transcribe(samples, condition_on_previous_text=False, **options)
    segments = list(segments)
    text = " ".join(segment.text.strip() for segment in segments).strip()
    inferred_at = time.perf_counter()
    reasons = []
    if not text:
        reasons.append("no_clear_speech")
    if info.language not in SUPPORTED_SPEECH_LANGUAGES:
        reasons.append("unsupported_language")
    if info.language_probability < 0.55:
        reasons.append("language_unclear")
    if any(segment.avg_logprob < MIN_SEGMENT_LOG_PROBABILITY for segment in segments):
        reasons.append("low_segment_score")
    if any(segment.compression_ratio > MAX_SEGMENT_COMPRESSION_RATIO for segment in segments):
        reasons.append("repetitive_segment")
    claims = [
        {
            **{key: item.get(key) for key in ("category", "value", "unit", "negated", "conditions",
                                            "ambiguity_indicators", "confirmed", "speech_ambiguity")},
            "condition": item["source_reference"].get("condition"),
            "collection_method": item["source_reference"].get("collection_method"),
        }
        for item in extract_promises(text, transcript_source="asr")
        if item["category"] != "reported_promise"
    ] if text else []
    terms = {item["category"]: comparable_value(item["value"]) for item in claims if item["value"] is not None}
    expected_terms = {category: comparable_value(value) for category, value in case["terms"].items()}
    condition_terms = {item["category"] for item in claims if item["conditions"]}
    negated_terms = {item["category"] for item in claims if item["value"] not in (None, "0") and item["negated"]}
    matches = (terms == expected_terms and condition_terms == set(case.get("conditional", ()))
               and negated_terms == set(case.get("negated", ())))
    return {
        "id": case["id"], "profile": profile,
        "requested_language": options.get("language", "auto"), "detected_language": info.language,
        "language_source": "configured" if "language" in options else "detected",
        "language_probability": round(info.language_probability, 3),
        "seconds": round(len(samples) / 16000, 3),
        "decode_milliseconds": round((decoded_at - start) * 1000, 1),
        "inference_milliseconds": round((inferred_at - decoded_at) * 1000, 1),
        "milliseconds": round((inferred_at - start) * 1000, 1),
        "raw": text, "normalized": normalize_transcript(text),
        "word_error_counts": word_errors(case["text"], text),
        "claims": claims, "exact_financial_reference": matches, "asr_uncertainty_reasons": reasons,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("audio_dir", type=Path)
    parser.add_argument("--model", type=Path, help="Directory of an already provisioned alternative model")
    parser.add_argument("--profile", choices=PROFILES, action="append", default=[])
    args = parser.parse_args()
    cases = json.loads(args.manifest.read_text(encoding="utf-8"))["cases"]
    start = time.perf_counter()
    if args.model:
        from faster_whisper import WhisperModel
        files = {name: (args.model / name).read_bytes() for name in MODEL_ASSETS}
        model = WhisperModel(str(args.model), files=files, device="cpu", compute_type="int8",
                             cpu_threads=4, local_files_only=True)
    else:
        model = _get_model()
    print(json.dumps({"model_initialization_ms": round((time.perf_counter()-start)*1000,1),
                      "requested_compute_type":"int8","effective_compute_type":model.model.compute_type}), flush=True)
    for profile in args.profile or ["baseline"]:
        for case in cases:
            path = args.audio_dir / (case["id"] + ".wav")
            print(json.dumps(measure(model, path, case, profile), ensure_ascii=False), flush=True)
    print(json.dumps({"peak_process_rss_kib_linux":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}), flush=True)


if __name__ == "__main__":
    main()
