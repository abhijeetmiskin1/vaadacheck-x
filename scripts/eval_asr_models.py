"""Offline local ASR benchmark helper for owner-authorized fictional recordings.

Compares local CTranslate2 Whisper models (e.g. tiny vs base or small) on the
same owner-provided WAV/WebM/M4A clips without uploading or retaining raw audio.

Usage:
    python3 scripts/eval_asr_models.py --manifest /path/to/manifest.json \\
        --models tiny:/models/whisper-tiny small:/models/whisper-small
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import financial_intelligence as fi  # noqa: E402
import voice  # noqa: E402


def _word_error_rate(reference: str, hypothesis: str) -> float:
    ref = reference.lower().split()
    hyp = hypothesis.lower().split()
    if not ref:
        return 0.0 if not hyp else 1.0
    dp = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev = dp[0]
        dp[0] = i
        for j, h in enumerate(hyp, 1):
            cur = dp[j]
            dp[j] = prev if r == h else 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    return round(dp[-1] / len(ref), 3)


def evaluate_model(label: str, model_dir: Path, items: list[dict]) -> dict:
    from faster_whisper import WhisperModel

    t_load = time.perf_counter()
    model = WhisperModel(str(model_dir), local_files_only=True, device="cpu", compute_type="int8", cpu_threads=4)
    load_ms = round((time.perf_counter() - t_load) * 1000, 1)

    rows = []
    for item in items:
        audio = Path(item["audio"]).read_bytes()
        samples = voice._decode_recording(audio)
        t0 = time.perf_counter()
        segments, info = model.transcribe(
            samples,
            language=None if item.get("language", "auto") == "auto" else item["language"],
            task="transcribe",
            beam_size=voice.TRANSCRIPTION_BEAM_SIZE,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=voice.DOMAIN_INITIAL_PROMPT,
        )
        transcript = " ".join(s.text.strip() for s in segments).strip()
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        mentions = fi.interpret_financial_text(transcript)
        extracted = {(m.concept.value, str(m.value), m.negated) for m in mentions if m.certainty == "explicit"}
        expected = {(e["category"], str(e["value"]), bool(e.get("negated", False))) for e in item.get("expected_claims", [])}
        rows.append({
            "id": item["id"],
            "reference": item["reference"],
            "transcript": transcript,
            "wer": _word_error_rate(item["reference"], transcript),
            "exact_financial_match": extracted == expected,
            "latency_ms": latency_ms,
            "language": info.language,
        })

    peak_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024), 1)
    avg_wer = round(sum(r["wer"] for r in rows) / max(1, len(rows)), 3)
    fin_acc = round(sum(1 for r in rows if r["exact_financial_match"]) / max(1, len(rows)), 3)
    med_ms = sorted(r["latency_ms"] for r in rows)[len(rows) // 2] if rows else 0.0
    return {
        "model": label,
        "load_ms": load_ms,
        "samples": len(rows),
        "avg_wer": avg_wer,
        "exact_financial_accuracy": fin_acc,
        "median_latency_ms": med_ms,
        "peak_rss_mb": peak_mb,
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="JSON list of {id, audio, reference, language, expected_claims}")
    parser.add_argument("--models", nargs="+", required=True, help="label:/path/to/ct2-model pairs")
    args = parser.parse_args()
    items = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    report = []
    for spec in args.models:
        label, path = spec.split(":", 1)
        report.append(evaluate_model(label, Path(path), items))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
