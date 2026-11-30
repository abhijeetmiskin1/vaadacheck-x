"""CPU-only, offline speech recognition backed by a locally provisioned Whisper model."""
from __future__ import annotations

import io
import math
import os
import re
import stat
import threading
import time
from functools import lru_cache
from hashlib import sha256, file_digest
from pathlib import Path
from typing import Any, Literal

MODEL_PATH = Path(os.getenv("VAADACHECK_WHISPER_MODEL", "/models/whisper-tiny"))
FALLBACK_MODEL_PATH = Path(os.getenv("VAADACHECK_WHISPER_FALLBACK_MODEL", "")) if os.getenv("VAADACHECK_WHISPER_FALLBACK_MODEL") else None
MODEL_NAME = os.getenv("VAADACHECK_WHISPER_MODEL_NAME", "tiny multilingual")
MODEL_REPO = "Systran/faster-whisper-tiny"
MODEL_REVISION = "d90ca5fe260221311c53c58e660288d3deb8d356"
# The weights digest matches the upstream LFS object. The three smaller files
# were matched to the same revision's Git blobs before recording their digests.
MODEL_ASSETS = {
    "config.json": (2_249, "a73a28cdfe1c43ccc7202fa333d1f89c202477271407ae9a7f19afa52039cac8"),
    "model.bin": (75_538_270, "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1"),
    "tokenizer.json": (2_203_239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    "vocabulary.txt": (459_861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
}
MODEL_VARIANTS = {
    "tiny": "Systran/faster-whisper-tiny",
    "base": "Systran/faster-whisper-base",
    "small": "Systran/faster-whisper-small",
}
DOMAIN_VOCABULARY = (
    "loan agreement",
    "processing fee",
    "insurance",
    "interest rate",
    "loan principal",
    "loan amount",
    "installment",
    "disbursement",
    "repayment",
    "administration fee",
    "administration charge",
)
DOMAIN_INITIAL_PROMPT = (
    "Loan agreement, processing fee, insurance, interest rate, loan amount, "
    "loan principal, installment, disbursement, repayment, administration fee."
)
PROVISION_MODEL = "Rebuild the API image with internet access to provision the pinned Faster-Whisper model."
MAX_AUDIO_SECONDS = 60
MAX_AUDIO_UPLOAD = 15 * 1024 * 1024
SUPPORTED_AUDIO_MEDIA_TYPES = {
    "audio/webm": "webm", "video/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/vnd.wave": "wav",
    "audio/mp4": "mov", "video/mp4": "mov", "audio/x-m4a": "mov", "audio/m4a": "mov",
    "audio/mpeg": "mp3", "audio/aac": "aac",
}
WHISPER_SAMPLE_RATE = 16_000
SUPPORTED_SPEECH_LANGUAGES = ("hi", "en")
SpeechLanguage = Literal["auto", "hi", "en"]
MIN_SEGMENT_LOG_PROBABILITY = -1.0
MAX_SEGMENT_COMPRESSION_RATIO = 2.4
TRANSCRIPTION_BEAM_SIZE = 3
_model: Any | None = None
_fallback_model: Any | None = None
AssetStamp = tuple[tuple[int, int, int, int, int], ...]
_ModelKey = tuple[Path, AssetStamp]
_model_key: _ModelKey | None = None
_model_error: tuple[_ModelKey, str] | None = None
_model_lock = threading.Lock()

# General non-destructive phonetic/edit-distance recovery targets (non-numeric
# domain noun phrases only). Never hardcodes specific owner transcripts.
_RECOVERY_TARGETS: tuple[str, ...] = (
    "loan agreement",
    "processing fee",
    "administration fee",
    "interest rate",
    "loan principal",
)

_PROTECTED_FINANCIAL_TOKEN = re.compile(
    r"\d|₹|\b(?:inr|rupees?|rupaye|lakh|crore|thousand|hundred|percent|zero|no|not|free|waived|optional|mandatory|compulsory|nahi|nahin)\b",
    re.IGNORECASE,
)


def _phonetic_skeleton(text: str) -> str:
    cleaned = re.sub(r"[^a-z]", "", text.casefold())
    if not cleaned:
        return ""
    collapsed = re.sub(r"(.)\1+", r"\1", cleaned)
    return collapsed[0] + re.sub(r"[aeiouhwy]", "", collapsed[1:])


def _normalized_similarity(a: str, b: str) -> float:
    a_norm = re.sub(r"[^a-z]", "", a.casefold())
    b_norm = re.sub(r"[^a-z]", "", b.casefold())
    if not a_norm or not b_norm:
        return 0.0
    dp = list(range(len(b_norm) + 1))
    for i, ca in enumerate(a_norm, 1):
        prev = dp[0]
        dp[0] = i
        for j, cb in enumerate(b_norm, 1):
            cur = dp[j]
            dp[j] = prev if ca == cb else 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    char_sim = 1.0 - dp[-1] / max(len(a_norm), len(b_norm))
    sk_a, sk_b = _phonetic_skeleton(a_norm), _phonetic_skeleton(b_norm)
    if not sk_a or not sk_b:
        return char_sim
    dp2 = list(range(len(sk_b) + 1))
    for i, ca in enumerate(sk_a, 1):
        prev = dp2[0]
        dp2[0] = i
        for j, cb in enumerate(sk_b, 1):
            cur = dp2[j]
            dp2[j] = prev if ca == cb else 1 + min(prev, dp2[j], dp2[j - 1])
            prev = cur
    phon_sim = 1.0 - dp2[-1] / max(len(sk_a), len(sk_b))
    return 0.55 * char_sim + 0.45 * phon_sim


class ModelAssetError(RuntimeError):
    """A local speech asset is missing or differs from the pinned revision."""


def _is_pinned_tiny(directory: Path) -> bool:
    return directory.name == "whisper-tiny" or directory == Path("/models/whisper-tiny")


def _asset_stamp(directory: Path) -> AssetStamp:
    stamps = []
    if _is_pinned_tiny(directory):
        for name, (expected_size, _) in MODEL_ASSETS.items():
            try:
                info = (directory / name).stat()
            except FileNotFoundError:
                raise ModelAssetError(f"Local speech model file {name} is missing. {PROVISION_MODEL}") from None
            except OSError:
                raise ModelAssetError(f"Local speech model file {name} cannot be read. {PROVISION_MODEL}") from None
            if not stat.S_ISREG(info.st_mode) or info.st_size != expected_size:
                raise ModelAssetError(f"Local speech model file {name} is incomplete or invalid. {PROVISION_MODEL}")
            stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        return tuple(stamps)

    # Support locally provisioned stronger offline CTranslate2 Whisper directories
    # (e.g. whisper-base / whisper-small) without weakening default tiny pinning.
    for name in ("config.json", "model.bin", "tokenizer.json"):
        try:
            info = (directory / name).stat()
        except FileNotFoundError:
            raise ModelAssetError(f"Local speech model file {name} is missing in {directory.name}.") from None
        except OSError:
            raise ModelAssetError(f"Local speech model file {name} cannot be read in {directory.name}.") from None
        if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
            raise ModelAssetError(f"Local speech model file {name} is incomplete or invalid in {directory.name}.")
        stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    return tuple(stamps)


@lru_cache(maxsize=4)
def _verify_asset_hashes(directory: Path, stamp: AssetStamp) -> None:
    # The file identities are part of the cache key so replacing an asset
    # invalidates the readiness check without repeatedly hashing the weights.
    del stamp
    if not _is_pinned_tiny(directory):
        return
    for name, (_, expected_digest) in MODEL_ASSETS.items():
        try:
            with (directory / name).open("rb") as asset:
                digest = file_digest(asset, "sha256").hexdigest()
        except OSError:
            raise ModelAssetError(f"Local speech model file {name} cannot be read. {PROVISION_MODEL}") from None
        if digest != expected_digest:
            raise ModelAssetError(f"Local speech model file {name} failed integrity verification. {PROVISION_MODEL}")


def verify_model_assets(directory: Path) -> None:
    """Verify the exact local files after provisioning."""
    _verify_asset_hashes(directory, _asset_stamp(directory))


def _load_model_files(directory: Path) -> dict[str, bytes] | None:
    if not _is_pinned_tiny(directory):
        return None
    files = {}
    for name, (expected_size, expected_digest) in MODEL_ASSETS.items():
        try:
            with (directory / name).open("rb") as asset:
                contents = asset.read(expected_size + 1)
        except OSError:
            raise ModelAssetError(f"Local speech model file {name} cannot be read. {PROVISION_MODEL}") from None
        if len(contents) != expected_size or sha256(contents).hexdigest() != expected_digest:
            raise ModelAssetError(f"Local speech model file {name} failed integrity verification. {PROVISION_MODEL}")
        files[name] = contents
    return files


def _fallback_ready() -> bool:
    if FALLBACK_MODEL_PATH is None or not FALLBACK_MODEL_PATH.exists():
        return False
    try:
        _asset_stamp(FALLBACK_MODEL_PATH)
        return True
    except ModelAssetError:
        return False


def model_status() -> dict[str, Any]:
    key = None
    error = None
    status = "ready"
    try:
        key = (MODEL_PATH, _asset_stamp(MODEL_PATH))
        _verify_asset_hashes(*key)
    except ModelAssetError as exc:
        status, error = "not_provisioned", str(exc)
    if status == "ready":
        try:
            from faster_whisper import WhisperModel as _WhisperModel  # noqa: F401
        except Exception:
            status, error = "unavailable", "The local speech engine dependencies are unavailable. Rebuild the API image."
        failure = _model_error
        if failure and failure[0] == key:
            status, error = "unavailable", failure[1]
    return {
        "engine": "faster-whisper",
        "model": MODEL_NAME if not _is_pinned_tiny(MODEL_PATH) else "tiny multilingual",
        "model_repo": MODEL_REPO,
        "model_revision": MODEL_REVISION,
        "expected_model_bytes": sum(size for size, _ in MODEL_ASSETS.values()),
        "device": "cpu",
        "compute_type": "int8",
        "status": status,
        "offline": True,
        "model_loaded": status == "ready" and _model is not None and _model_key == key,
        "fallback_available": _fallback_ready(),
        "domain_prompt_enabled": True,
        "languages": list(SUPPORTED_SPEECH_LANGUAGES),
        "error": error,
    }


def _get_model():
    global _model, _model_key, _model_error
    with _model_lock:
        key = (MODEL_PATH, _asset_stamp(MODEL_PATH))
        if _model is not None and _model_key == key:
            return _model
        files = _load_model_files(MODEL_PATH)
        try:
            from faster_whisper import WhisperModel
            # Supplying both model and tokenizer bytes prevents either of the
            # SDK's path-based download fallbacks, even if files disappear.
            kwargs: dict[str, Any] = {
                "local_files_only": True,
                "device": "cpu",
                "compute_type": "int8",
                "cpu_threads": 4,
            }
            if files is not None:
                kwargs["files"] = files
            model = WhisperModel(str(MODEL_PATH), **kwargs)
            _model = model
            _model_key = key
            _model_error = None
            return model
        except Exception as exc:
            message = f"The local speech model could not load ({type(exc).__name__}). {PROVISION_MODEL}"
            _model_error = (key, message)
            raise RuntimeError(message) from exc


def _get_fallback_model():
    global _fallback_model
    if not _fallback_ready() or FALLBACK_MODEL_PATH is None:
        return None
    with _model_lock:
        if _fallback_model is not None:
            return _fallback_model
        try:
            from faster_whisper import WhisperModel
            _fallback_model = WhisperModel(
                str(FALLBACK_MODEL_PATH),
                local_files_only=True,
                device="cpu",
                compute_type="int8",
                cpu_threads=4,
            )
            return _fallback_model
        except Exception:
            return None


def recording_format(audio: bytes) -> str | None:
    """Identify supported audio containers before opening them in FFmpeg."""
    if audio.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if audio.startswith(b"OggS"):
        return "ogg"
    if audio[:4] in (b"RIFF", b"RF64") and audio[8:12] == b"WAVE":
        return "wav"
    if len(audio) >= 8 and audio[4:8] in (b"ftyp", b"styp", b"moov", b"mdat", b"free", b"wide"):
        box_size = int.from_bytes(audio[:4], "big")
        if box_size >= 8 or box_size == 1:
            return "mov"
    if audio.startswith(b"ID3"):
        return "mp3"
    if len(audio) >= 2 and audio[0] == 0xff:
        if audio[1] & 0xf6 == 0xf0:
            return "aac"
        if audio[1] & 0xe0 == 0xe0 and audio[1] & 0x06:
            return "mp3"
    return None


def _deny_auxiliary_audio_io(_url, _flags, _options):
    raise OSError("The recording must contain all audio data.")


def analyze_audio_signal(
    samples: Any,
    *,
    container_format: str | None = None,
    source_sample_rate: int | None = None,
    source_channels: int | None = None,
) -> dict[str, Any]:
    """Compute lightweight capture diagnostics to separate mic issues from ASR errors."""
    if samples is None or len(samples) == 0:
        return {
            "container_format": container_format,
            "source_sample_rate": source_sample_rate,
            "source_channels": source_channels,
            "resampled_rate": WHISPER_SAMPLE_RATE,
            "duration_seconds": 0.0,
            "peak_amplitude": 0.0,
            "rms_dbfs": None,
            "clipped": False,
            "mostly_silent": True,
            "leading_clipped": False,
            "trailing_clipped": False,
            "warnings": ["no_signal"],
        }

    n = len(samples)
    duration_seconds = round(n / WHISPER_SAMPLE_RATE, 2)
    peak = float(max(abs(float(x)) for x in (samples.min(), samples.max()))) if hasattr(samples, "min") else float(max(abs(x) for x in samples))
    if hasattr(samples, "dtype"):
        rms = float(math.sqrt(float((samples * samples).mean())))
    else:
        rms = math.sqrt(sum(float(x) * float(x) for x in samples) / n)
    rms_dbfs = round(20.0 * math.log10(rms), 1) if rms > 1e-9 else -96.0
    clipped = peak >= 0.98
    mostly_silent = rms < 0.005

    edge_samples = min(int(WHISPER_SAMPLE_RATE * 0.04), max(1, n // 4))
    head = samples[:edge_samples]
    tail = samples[-edge_samples:]
    head_rms = float(math.sqrt(float((head * head).mean()))) if hasattr(head, "dtype") else math.sqrt(sum(float(x) * float(x) for x in head) / len(head))
    tail_rms = float(math.sqrt(float((tail * tail).mean()))) if hasattr(tail, "dtype") else math.sqrt(sum(float(x) * float(x) for x in tail) / len(tail))
    leading_clipped = not mostly_silent and head_rms > max(0.03, rms * 1.15)
    trailing_clipped = not mostly_silent and tail_rms > max(0.03, rms * 1.15)

    warnings: list[str] = []
    if clipped:
        warnings.append("input_clipping")
    if mostly_silent:
        warnings.append("input_very_quiet")
    if leading_clipped:
        warnings.append("possible_start_truncation")
    if trailing_clipped:
        warnings.append("possible_end_truncation")

    return {
        "container_format": container_format,
        "source_sample_rate": source_sample_rate,
        "source_channels": source_channels,
        "resampled_rate": WHISPER_SAMPLE_RATE,
        "duration_seconds": duration_seconds,
        "peak_amplitude": round(peak, 4),
        "rms_dbfs": rms_dbfs,
        "clipped": clipped,
        "mostly_silent": mostly_silent,
        "leading_clipped": leading_clipped,
        "trailing_clipped": trailing_clipped,
        "warnings": warnings,
    }


# General Indian-English scale homophone detector: a small cardinal word followed
# by 'lack' or 'lock' inside a reported loan-promise context (excluding 'lock-in').
_SCALE_HOMOPHONE = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|fifty|ek|do|teen|char|paanch)\s+(?:lack|lock)(?!-?in\b)\b",
    re.IGNORECASE,
)
_LOAN_PROMISE_CONTEXT = re.compile(r"\b(?:promised|told|said|agent|lender|bank|loan|amount|rupees?|rupaye)\b", re.IGNORECASE)


def suggest_financial_clarification(transcript: str) -> str | None:
    """Offer a reviewable clarification question for garbled Indian-English lakh homophones without mutating values."""
    if not transcript.strip() or not _LOAN_PROMISE_CONTEXT.search(transcript):
        return None
    match = _SCALE_HOMOPHONE.search(transcript)
    if not match:
        return None
    qty = match.group(1).lower()
    return f"Did you mean a loan amount of {qty} lakh rupees?"


def suggest_domain_recovery(transcript: str) -> tuple[str | None, list[dict[str, str]]]:
    """Suggest non-destructive recovery for garbled domain noun phrases via general phonetic similarity."""
    if not transcript.strip():
        return None, []
    tokens = list(re.finditer(r"[A-Za-z]+(?:'[A-Za-z]+)?", transcript))
    if len(tokens) < 2:
        return None, []
    best: tuple[float, int, int, str, str] | None = None
    for i in range(len(tokens) - 1):
        span_start = tokens[i].start()
        span_end = tokens[i + 1].end()
        heard = transcript[span_start:span_end]
        if _PROTECTED_FINANCIAL_TOKEN.search(heard):
            continue
        heard_clean = " ".join(heard.casefold().split())
        if heard_clean in _RECOVERY_TARGETS:
            continue
        for target in _RECOVERY_TARGETS:
            if abs(len(heard_clean) - len(target)) > 4:
                continue
            score = _normalized_similarity(heard_clean, target)
            if score >= 0.72 and (best is None or score > best[0]):
                best = (score, span_start, span_end, heard, target)
    if best is None:
        return None, []
    score, span_start, span_end, heard, target = best
    candidate = transcript[:span_start] + target + transcript[span_end:]
    return candidate, [{"heard": heard, "suggested": target, "reason": f"Phonetic similarity ({score:.2f}) to '{target}'"}]


def _decode_recording_with_diagnostics(audio: bytes) -> tuple[Any, dict[str, Any]]:
    import av
    import numpy as np

    container_format = recording_format(audio)
    if container_format is None:
        raise ValueError("This audio recording could not be decoded.")

    resampler = av.AudioResampler(format="s16", layout="mono", rate=WHISPER_SAMPLE_RATE)
    decoded = bytearray()
    limit_bytes = MAX_AUDIO_SECONDS * WHISPER_SAMPLE_RATE * 2
    source_sample_rate: int | None = None
    source_channels: int | None = None

    def append(frame) -> None:
        if len(decoded) + frame.samples * 2 > limit_bytes:
            raise ValueError("Keep recordings to 60 seconds or less.")
        decoded.extend(frame.to_ndarray().tobytes())

    try:
        with av.open(io.BytesIO(audio), mode="r", format=container_format,
                     metadata_errors="ignore", io_open=_deny_auxiliary_audio_io) as container:
            if not container.streams.audio:
                raise ValueError("No audio track was found in this recording.")
            audio_stream = container.streams.audio[0]
            source_sample_rate = getattr(audio_stream, "rate", None)
            source_channels = getattr(audio_stream, "channels", None)
            duration = container.duration / av.time_base if container.duration is not None else None
            if duration is not None and duration > MAX_AUDIO_SECONDS:
                raise ValueError("Keep recordings to 60 seconds or less.")
            for frame in container.decode(audio=0):
                frame.pts = None
                for output in resampler.resample(frame):
                    append(output)
            for output in resampler.resample(None):
                append(output)
    except (av.error.FFmpegError, OSError) as exc:
        raise ValueError("This audio recording could not be decoded.") from exc
    if not decoded:
        raise ValueError("There was no decodable audio. Try recording again or type instead.")
    samples = np.frombuffer(decoded, dtype=np.int16).astype(np.float32) / 32768.0
    diagnostics = analyze_audio_signal(
        samples,
        container_format=container_format,
        source_sample_rate=source_sample_rate,
        source_channels=source_channels,
    )
    return samples, diagnostics


def _decode_recording(audio: bytes):
    samples, _ = _decode_recording_with_diagnostics(audio)
    return samples


def _run_whisper(model: Any, samples: Any, language: SpeechLanguage):
    kwargs: dict[str, Any] = {
        "language": None if language == "auto" else language,
        "task": "transcribe",
        "beam_size": TRANSCRIPTION_BEAM_SIZE,
        "vad_filter": True,
        "condition_on_previous_text": False,
        "initial_prompt": DOMAIN_INITIAL_PROMPT,
    }
    try:
        segments, info = model.transcribe(samples, **kwargs)
    except TypeError:
        kwargs.pop("initial_prompt", None)
        segments, info = model.transcribe(samples, **kwargs)
    return list(segments), info


def transcribe_audio(audio: bytes, language: SpeechLanguage = "auto") -> dict[str, Any]:
    """Transcribe a validated short audio file without any network provider."""
    if not audio:
        raise ValueError("The recording is empty.")
    if len(audio) > MAX_AUDIO_UPLOAD:
        raise ValueError("The recording exceeds the 15 MB limit.")

    decode_start = time.perf_counter()
    samples = _decode_recording(audio)
    decode_ms = round((time.perf_counter() - decode_start) * 1000.0, 1)
    audio_diagnostics = analyze_audio_signal(samples, container_format=recording_format(audio))

    model = _get_model()
    asr_start = time.perf_counter()
    used_engine = f"faster-whisper-{MODEL_NAME.split()[0]}-cpu-int8"
    try:
        decoded, info = _run_whisper(model, samples, language)
    except Exception as exc:
        raise ValueError("Local transcription failed. Try a shorter recording or type instead.") from exc

    transcript = " ".join(segment.text.strip() for segment in decoded).strip()
    if not transcript:
        raise ValueError("No speech was clear enough to transcribe. Try again or type instead.")

    def evaluate(segments_list: list[Any], run_info: Any, text: str) -> tuple[float | None, list[str]]:
        conf = None
        flags: list[str] = []
        if language == "auto":
            conf = round(float(run_info.language_probability), 3)
            if run_info.language_probability < 0.55:
                flags.append("language_unclear")
            if run_info.language not in SUPPORTED_SPEECH_LANGUAGES:
                flags.append("unsupported_language")
        if any(segment.avg_logprob < MIN_SEGMENT_LOG_PROBABILITY for segment in segments_list):
            flags.append("low_segment_score")
        words = text.casefold().split()
        repeated_word = len(words) >= 4 and len({word.strip(".,!?;:।॥…") for word in words}) == 1
        if repeated_word or any(segment.compression_ratio > MAX_SEGMENT_COMPRESSION_RATIO for segment in segments_list):
            flags.append("repetitive_segment")
        return conf, flags

    confidence, reasons = evaluate(decoded, info, transcript)

    # Bounded offline fallback: only if primary output is uncertain AND a stronger
    # local fallback model is explicitly provisioned on disk.
    if reasons and _fallback_ready():
        fallback = _get_fallback_model()
        if fallback is not None:
            try:
                fb_decoded, fb_info = _run_whisper(fallback, samples, language)
                fb_transcript = " ".join(segment.text.strip() for segment in fb_decoded).strip()
                if fb_transcript:
                    fb_conf, fb_reasons = evaluate(fb_decoded, fb_info, fb_transcript)
                    if len(fb_reasons) <= len(reasons):
                        decoded, info, transcript = fb_decoded, fb_info, fb_transcript
                        confidence, reasons = fb_conf, fb_reasons
                        used_engine = "faster-whisper-fallback-cpu-int8"
            except Exception:
                pass

    asr_ms = round((time.perf_counter() - asr_start) * 1000.0, 1)
    suggested_transcript, recovery_suggestions = suggest_domain_recovery(transcript)
    clarification_prompt = suggest_financial_clarification(transcript)
    if recovery_suggestions and "domain_recovery_suggested" not in reasons:
        reasons.append("domain_recovery_suggested")
    if clarification_prompt and "financial_speech_clarification_needed" not in reasons:
        reasons.append("financial_speech_clarification_needed")

    return {
        "transcript": transcript,
        "suggested_transcript": suggested_transcript,
        "clarification_prompt": clarification_prompt,
        "recovery_suggestions": recovery_suggestions,
        "language": info.language,
        "language_probability": confidence,
        "uncertain": bool(reasons),
        "uncertainty_reasons": reasons,
        "requested_language": language,
        "engine": used_engine,
        "offline": True,
        "duration_seconds": round(float(decoded[-1].end), 2) if decoded else 0.0,
        "audio_diagnostics": audio_diagnostics,
        "timings_ms": {"decode_ms": decode_ms, "asr_ms": asr_ms},
    }
