"""CPU-only, offline speech recognition backed by a locally provisioned Whisper model."""
from __future__ import annotations

import io
import os
import stat
import threading
from functools import lru_cache
from hashlib import sha256, file_digest
from pathlib import Path
from typing import Any, Literal

MODEL_PATH = Path(os.getenv("VAADACHECK_WHISPER_MODEL", "/models/whisper-tiny"))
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
PROVISION_MODEL = "Rebuild the API image with internet access to provision the pinned Faster-Whisper model."
MAX_AUDIO_SECONDS = 60
MAX_AUDIO_UPLOAD = 15 * 1024 * 1024
SUPPORTED_AUDIO_MEDIA_TYPES = {
    "audio/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav",
    "audio/mp4": "mov", "audio/mpeg": "mp3", "audio/aac": "aac",
}
WHISPER_SAMPLE_RATE = 16_000
SUPPORTED_SPEECH_LANGUAGES = ("hi", "en")
SpeechLanguage = Literal["auto", "hi", "en"]
MIN_SEGMENT_LOG_PROBABILITY = -1.0
MAX_SEGMENT_COMPRESSION_RATIO = 2.4
TRANSCRIPTION_BEAM_SIZE = 3
_model: Any | None = None
AssetStamp = tuple[tuple[int, int, int, int, int], ...]
_ModelKey = tuple[Path, AssetStamp]
_model_key: _ModelKey | None = None
_model_error: tuple[_ModelKey, str] | None = None
_model_lock = threading.Lock()


class ModelAssetError(RuntimeError):
    """A local speech asset is missing or differs from the pinned revision."""


def _asset_stamp(directory: Path) -> AssetStamp:
    stamps = []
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


@lru_cache(maxsize=4)
def _verify_asset_hashes(directory: Path, stamp: AssetStamp) -> None:
    # The file identities are part of the cache key so replacing an asset
    # invalidates the readiness check without repeatedly hashing the weights.
    del stamp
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


def _load_model_files(directory: Path) -> dict[str, bytes]:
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
        "model": "tiny multilingual",
        "model_repo": MODEL_REPO,
        "model_revision": MODEL_REVISION,
        "expected_model_bytes": sum(size for size, _ in MODEL_ASSETS.values()),
        "device": "cpu",
        "compute_type": "int8",
        "status": status,
        "offline": True,
        "model_loaded": status == "ready" and _model is not None and _model_key == key,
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
            model = WhisperModel(str(MODEL_PATH), files=files, local_files_only=True,
                                 device="cpu", compute_type="int8", cpu_threads=4)
            _model = model
            _model_key = key
            _model_error = None
            return model
        except Exception as exc:
            message = f"The local speech model could not load ({type(exc).__name__}). {PROVISION_MODEL}"
            _model_error = (key, message)
            raise RuntimeError(message) from exc


def recording_format(audio: bytes) -> str | None:
    """Identify supported audio containers before opening them in FFmpeg."""
    if audio.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if audio.startswith(b"OggS"):
        return "ogg"
    if audio[:4] in (b"RIFF", b"RF64") and audio[8:12] == b"WAVE":
        return "wav"
    if audio[4:8] in (b"ftyp", b"styp"):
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


def _decode_recording(audio: bytes):
    import av
    import numpy as np

    container_format = recording_format(audio)
    if container_format is None:
        raise ValueError("This audio recording could not be decoded.")

    resampler = av.AudioResampler(format="s16", layout="mono", rate=WHISPER_SAMPLE_RATE)
    decoded = bytearray()
    limit_bytes = MAX_AUDIO_SECONDS * WHISPER_SAMPLE_RATE * 2

    def append(frame) -> None:
        if len(decoded) + frame.samples * 2 > limit_bytes:
            raise ValueError("Keep recordings to 60 seconds or less.")
        decoded.extend(frame.to_ndarray().tobytes())

    try:
        with av.open(io.BytesIO(audio), mode="r", format=container_format,
                     metadata_errors="ignore", io_open=_deny_auxiliary_audio_io) as container:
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
    except (av.error.FFmpegError, OSError) as exc:
        raise ValueError("This audio recording could not be decoded.") from exc
    if not decoded:
        raise ValueError("There was no decodable audio. Try recording again or type instead.")
    return np.frombuffer(decoded, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_audio(audio: bytes, language: SpeechLanguage = "auto") -> dict[str, Any]:
    """Transcribe a validated short audio file without any network provider."""
    if not audio:
        raise ValueError("The recording is empty.")
    if len(audio) > MAX_AUDIO_UPLOAD:
        raise ValueError("The recording exceeds the 15 MB limit.")

    samples = _decode_recording(audio)
    model = _get_model()
    try:
        segments, info = model.transcribe(
            samples, language=None if language == "auto" else language,
            task="transcribe", beam_size=TRANSCRIPTION_BEAM_SIZE, vad_filter=True,
            condition_on_previous_text=False,
        )
        decoded = list(segments)
    except Exception as exc:
        raise ValueError("Local transcription failed. Try a shorter recording or type instead.") from exc
    transcript = " ".join(segment.text.strip() for segment in decoded).strip()
    if not transcript:
        raise ValueError("No speech was clear enough to transcribe. Try again or type instead.")
    # Whisper's language score measures the language, not the decoded words.
    # For a configured language the SDK returns 1.0 without detecting it.
    confidence = None
    reasons = []
    if language == "auto":
        confidence = round(float(info.language_probability), 3)
        if info.language_probability < 0.55:
            reasons.append("language_unclear")
        if info.language not in SUPPORTED_SPEECH_LANGUAGES:
            reasons.append("unsupported_language")
    # Keep transcript-quality checks in all language modes.
    if any(segment.avg_logprob < MIN_SEGMENT_LOG_PROBABILITY for segment in decoded):
        reasons.append("low_segment_score")
    words = transcript.casefold().split()
    repeated_word = len(words) >= 4 and len({word.strip(".,!?;:।॥…") for word in words}) == 1
    if repeated_word or any(segment.compression_ratio > MAX_SEGMENT_COMPRESSION_RATIO for segment in decoded):
        reasons.append("repetitive_segment")
    return {
        "transcript": transcript,
        "language": info.language,
        "language_probability": confidence,
        "uncertain": bool(reasons),
        "uncertainty_reasons": reasons,
        "requested_language": language,
        "engine": "faster-whisper-tiny-cpu-int8",
        "offline": True,
        "duration_seconds": round(float(decoded[-1].end), 2) if decoded else 0.0,
    }
