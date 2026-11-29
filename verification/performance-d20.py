#!/usr/bin/env python3
"""Profile fictional fixtures from inside the existing offline API image.

Mount this script, fixtures/ and an English speech WAV read-only. Use a private
temporary VAADACHECK_DB_PATH and run Docker with --network none. The script
binds only to loopback inside the container. Supply fixture paths on the CLI.
"""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import socket
from statistics import median
import subprocess
import sys
import time
import wave


CGROUP = Path("/sys/fs/cgroup")


def clock_ms():
    return time.perf_counter() * 1000


def collect_stats(samples):
    return {
        name: {
            "n": len(times),
            "median_ms": round(median(times), 2),
            "max_ms": round(max(times), 2),
            "samples_ms": [round(duration, 2) for duration in times],
        }
        for name, times in samples.items()
    }


def http(port, method, path, payload=None, *, files=None, expect=200):
    headers = {}
    if files is not None:
        boundary = "VaadaCheckFictionalPerformance"
        fields = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
            for key, value in payload.items()
        )
        file_name, media, data = files
        file_headers = f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file_name}"\r\nContent-Type: {media}\r\n\r\n'
        body = b"".join(fields) + file_headers.encode() + data + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    else:
        body = None
    connection = HTTPConnection("127.0.0.1", port, timeout=50)
    try:
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        result = json.load(response)
        assert response.status == expect, (method, path, response.status, result)
        return result
    finally:
        connection.close()


@contextmanager
def api_server(samples, startup_name):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    started = clock_ms()
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port",
         str(port), "--no-access-log", "--log-level", "warning"],
        cwd="/app",
        stdout=sys.stderr,
    )
    try:
        while process.poll() is None:
            try:
                health = http(port, "GET", "/api/health")
                assert health["storage"] == "ready"
                samples[startup_name].append(clock_ms() - started)
                break
            except (ConnectionError, OSError):
                if clock_ms() - started >= 25_000:
                    raise RuntimeError("The isolated API did not start in 25 seconds")
                time.sleep(0.01)
        else:
            raise RuntimeError(f"The isolated API exited with status {process.returncode}")
        yield port, health
    finally:
        process.terminate()
        process.wait(timeout=15)


def cpu_usec():
    return int(dict(line.split() for line in (CGROUP / "cpu.stat").read_text().splitlines())["usage_usec"])


def benchmark_http(samples, native, one_page, two_pages, revised, audio, speech_samples, samples_per_route):
    with api_server(samples, "startup_first_process_cold") as (_, health):
        pass
    for _ in range(2):
        with api_server(samples, "startup_warm_filesystem_new_process"):
            pass

    with api_server(samples, "startup_warm_filesystem_new_process") as (port, _):
        duration = clock_ms()
        cpu_start = cpu_usec()
        time.sleep(2)
        idle_logical_cpu_percent = (cpu_usec() - cpu_start) / (10 * (clock_ms() - duration))

        def measure(name, operation):
            start = clock_ms()
            result = operation()
            samples[name].append(clock_ms() - start)
            return result

        def new_case():
            return http(port, "POST", "/api/cases", {})["case_id"]

        def upload(case, document, *, parent=None, expect=200):
            fields = {"case_id": case}
            if parent:
                fields["parent_document_id"] = parent
            return http(port, "POST", "/api/documents", fields,
                        files=("fictional.pdf", "application/pdf", document), expect=expect)

        def promises(case, transcript, source):
            result = http(port, "POST", "/api/promises", {
                "case_id": case,
                "transcript": transcript,
                "transcript_source": source,
            })
            assert result["claims"], result
            return result["claims"]

        def speech_turn(case):
            asr = http(port, "POST", "/api/voice/transcribe", {}, files=("fictional.wav", "audio/wav", audio))
            promises(case, asr["transcript"], "asr")
            assert asr["offline"] and asr["language"] == "en" and not asr["uncertain"], asr
            return asr["transcript"]

        transcripts = []
        for index in range(speech_samples + 1):
            case = new_case()
            name = "speech_turn_post_capture_cold" if index == 0 else "speech_turn_post_capture_warm"
            transcripts.append(measure(name, lambda: speech_turn(case)))
            http(port, "DELETE", f"/api/cases/{case}")

        # Evidence is hashed without random IDs so extractors can be checked for parity.
        semantic = {}
        native_text = "The processing fee is zero rupees."
        for _ in range(samples_per_route):
            case = new_case()
            for name, fixture, expected_method, expected_pages in (
                ("native_pdf_upload", native, "pdf_text", 1),
                ("single_page_ocr_upload", one_page, "ocr", 1),
                ("two_page_ocr_upload", two_pages, "ocr", 2),
            ):
                result = measure(name, lambda: upload(case, fixture))
                pages = result["pages"]
                assert len(pages) == expected_pages and all(page["method"] == expected_method for page in pages)
                semantic[name] = hashlib.sha256(json.dumps(pages, sort_keys=True).encode()).hexdigest()

            duplicate = measure("active_ocr_duplicate_no_parent", lambda: upload(case, two_pages))
            assert duplicate["duplicate"] and duplicate["id"] == result["id"]
            assert duplicate["pages"] == result["pages"]
            old_replay = measure("older_ocr_replay", lambda: upload(case, one_page, parent=result["id"], expect=409))
            assert "older agreement" in old_replay["detail"]
            http(port, "DELETE", f"/api/cases/{case}")

            case = new_case()
            original = upload(case, native)
            claims = promises(case, native_text, "typed")
            http(port, "POST", "/api/claims/confirm", {
                "case_id": case,
                "claim_ids": [claim["id"] for claim in claims],
                "claim_revisions": {claim["id"]: claim["revision"] for claim in claims},
            })
            verification = measure("financial_verification", lambda: http(port, "POST", "/api/verify", {
                "case_id": case, "document_id": original["id"], "promises": [],
            }))
            assert verification["findings"], verification
            semantic["verification_statuses"] = {
                item["category"]: item["status"] for item in verification["findings"]
            }
            revision = measure("native_revision_upload_and_comparison", lambda: upload(case, revised, parent=original["id"]))
            assert revision["parent_document_id"] == original["id"] and revision["revision"]
            semantic["revision_categories"] = {item["key"]: item["category"] for item in revision["revision"]["changes"]}
            http(port, "DELETE", f"/api/cases/{case}")
    return {
        "health_build_id": health["build_id"],
        "health_source_commit": health["source_commit"],
        "idle_percent_of_one_logical_cpu_2s": round(idle_logical_cpu_percent, 4),
        "transcripts_match": len(set(transcripts)) == 1,
        "english_fictional_transcript": transcripts[0],
        "semantic_evidence": semantic,
    }


def benchmark_asr(samples, audio, speech_samples):
    sys.path.insert(0, "/app")
    from voice import _decode_recording, _get_model, TRANSCRIPTION_BEAM_SIZE

    decoded_audio = _decode_recording(audio)
    start = clock_ms()
    model = _get_model()
    samples["asr_model_initialization_cold"].append(clock_ms() - start)
    for index in range(speech_samples + 1):
        start = clock_ms()
        segments, info = model.transcribe(decoded_audio, beam_size=TRANSCRIPTION_BEAM_SIZE,
                                           vad_filter=True, condition_on_previous_text=False)
        text = " ".join(segment.text.strip() for segment in segments)
        name = "asr_inference_first_after_model_load" if index == 0 else "asr_inference_warm"
        samples[name].append(clock_ms() - start)
        assert text and info.language == "en"


def benchmark_revision(samples, native, revised, count):
    from main import _document_terms, extract_pdf
    from revision import compare_revisions

    documents = []
    for version, data in enumerate((native, revised), 1):
        _, pages = extract_pdf(data)
        documents.append({
            "id": f"fictional-{version}", "sha256": hashlib.sha256(data).hexdigest(),
            "version": version, "pages": pages,
        })
    previous, current = documents
    for _ in range(count):
        start = clock_ms()
        result = compare_revisions(previous["id"], current["id"], _document_terms(previous),
                                   _document_terms(current), [], previous["sha256"], current["sha256"])
        samples["revision_terms_and_comparison_only"].append(clock_ms() - start)
        assert result.changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("native", "one-page", "two-pages", "revised", "audio"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--speech-samples", type=int, default=5)
    args = parser.parse_args()
    db_path = Path(os.environ.get("VAADACHECK_DB_PATH", "")).resolve()
    if not db_path.is_relative_to("/tmp") or db_path.exists():
        parser.error("VAADACHECK_DB_PATH must be a new private database path under /tmp")
    fixtures = {
        name: getattr(args, name).read_bytes()
        for name in ("native", "one_page", "two_pages", "revised", "audio")
    }
    samples = defaultdict(list)
    observation = benchmark_http(samples, **fixtures, speech_samples=args.speech_samples,
                                 samples_per_route=args.samples)
    benchmark_asr(samples, fixtures["audio"], args.speech_samples)
    benchmark_revision(samples, fixtures["native"], fixtures["revised"], args.samples)
    with wave.open(io.BytesIO(fixtures["audio"])) as audio_file:
        observation["audio_duration_seconds"] = audio_file.getnframes() / audio_file.getframerate()
    print(json.dumps(observation | {
        "fixture_sha256": {key: hashlib.sha256(data).hexdigest() for key, data in fixtures.items()},
        "peak_cgroup_memory_bytes": int((CGROUP / "memory.peak").read_text()),
        "latency": collect_stats(samples),
    }, indent=2))


if __name__ == "__main__":
    main()
