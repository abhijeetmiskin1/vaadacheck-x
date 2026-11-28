"""CPU-only, offline speech recognition backed by a locally provisioned Whisper model."""
from __future__ import annotations

import io
import os
import threading
from pathlib import Path
from typing import Any

MODEL_PATH = Path(os.getenv("VAADACHECK_WHISPER_MODEL", "/models/whisper-tiny"))
MODEL_REPO = "Systran/faster-whisper-tiny"
MODEL_REVISION = "d90ca5fe260221311c53c58e660288d3deb8d356"
MAX_AUDIO_SECONDS = 60
WHISPER_SAMPLE_RATE = 16_000
FINANCIAL_HOTWORDS = (
    "lakh, ek lakh, एक लाख, rupees, rupaye, रुपये, hazaar, हजार, "
    "crore, करोड़, thousand, loan amount, interest rate, APR, EMI, "
    "processing fee, insurance, disbursement, administration fee, ब्याज, किस्त"
)
_model: Any | None = None
_model_error: str | None = None
_model_lock = threading.Lock()


def model_status() -> dict[str, Any]:
    present = all((MODEL_PATH / name).is_file() for name in ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"))
    dependency_error = None
    if present:
        try:
            # Import without constructing the model so readiness reflects the
            # installed runtime dependencies, not just the downloaded weights.
            from faster_whisper import WhisperModel as _WhisperModel  # noqa: F401
        except Exception:
            dependency_error = "The local speech engine dependencies are unavailable."
    ready = present and dependency_error is None and _model_error is None
    return {
        "engine": "faster-whisper",
        "model": "tiny multilingual",
        "status": "ready" if ready else "unavailable" if _model_error or dependency_error else "not_provisioned",
        "offline": True,
        "model_loaded": _model is not None,
        "languages": ["hi", "en"],
        "error": _model_error or dependency_error,
    }


def _get_model():
    global _model, _model_error
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        if model_status()["status"] == "not_provisioned":
            _model_error = "The local speech model is not installed. Rebuild the Docker image with network access."
            raise RuntimeError(_model_error)
        try:
            from faster_whisper import WhisperModel
            _model = WhisperModel(str(MODEL_PATH), device="cpu", compute_type="int8", cpu_threads=4)
            _model_error = None
            return _model
        except Exception as exc:
            _model_error = f"The local speech model could not load ({type(exc).__name__})."
            raise RuntimeError(_model_error) from exc


def _decode_recording(audio: bytes):
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=WHISPER_SAMPLE_RATE)
    decoded = bytearray()
    limit_bytes = MAX_AUDIO_SECONDS * WHISPER_SAMPLE_RATE * 2

    def append(frame) -> None:
        if len(decoded) + frame.samples * 2 > limit_bytes:
            raise ValueError("Keep recordings to 60 seconds or less.")
        decoded.extend(frame.to_ndarray().tobytes())

    try:
        with av.open(io.BytesIO(audio), mode="r", metadata_errors="ignore") as container:
            if not container.streams.audio:
                raise ValueError("No audio track was found in this recording.")
            duration = container.duration / av.time_base if container.duration is not None else None
            if duration is not None and duration > MAX_AUDIO_SECONDS:
                raise ValueError("Keep recordings to 60 seconds or less.")
            for frame in container.decode(audio=0):
                frame.pts = None
                for output in resampler.resample(frame):
                    append(output)
            for output in resampler.resample(None):
                append(output)
    except av.error.FFmpegError as exc:
        raise ValueError("This audio recording could not be decoded.") from exc
    if not decoded:
        raise ValueError("There was no decodable audio. Try recording again or type instead.")
    return np.frombuffer(decoded, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_audio(audio: bytes) -> dict[str, Any]:
    """Transcribe a validated short audio file without any network provider."""
    if not audio:
        raise ValueError("The recording is empty.")
    if len(audio) > 15 * 1024 * 1024:
        raise ValueError("The recording exceeds the 15 MB limit.")

    samples = _decode_recording(audio)
    model = _get_model()
    try:
        segments, info = model.transcribe(
            samples, beam_size=1, vad_filter=True,
            condition_on_previous_text=False, hotwords=FINANCIAL_HOTWORDS,
        )
        decoded = list(segments)
    except Exception as exc:
        raise ValueError("Local transcription failed. Try a shorter recording or type instead.") from exc
    transcript = " ".join(segment.text.strip() for segment in decoded).strip()
    if not transcript:
        raise ValueError("No speech was clear enough to transcribe. Try again or type instead.")
    confidence = round(float(info.language_probability), 3)
    return {
        "transcript": transcript,
        "language": info.language,
        "language_probability": confidence,
        "uncertain": confidence < 0.55,
        "engine": "faster-whisper-tiny-cpu-int8",
        "offline": True,
        "duration_seconds": round(float(decoded[-1].end), 2) if decoded else 0.0,
    }
