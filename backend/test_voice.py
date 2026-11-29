import io
import sys
import wave
from hashlib import sha256
from types import SimpleNamespace

import pytest

import voice
from voice import model_status, transcribe_audio


def test_speech_model_is_explicitly_reported():
    state = model_status()
    assert state["offline"] is True
    assert state["engine"] == "faster-whisper"
    assert state["status"] in {"ready", "not_provisioned", "unavailable"}


@pytest.fixture
def model_files(tmp_path, monkeypatch):
    files = {"config.json": b"config", "model.bin": b"weights",
             "tokenizer.json": b"tokenizer", "vocabulary.txt": b"vocabulary"}
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    monkeypatch.setattr(voice, "MODEL_PATH", tmp_path)
    monkeypatch.setattr(voice, "MODEL_ASSETS", {
        name: (len(data), sha256(data).hexdigest()) for name, data in files.items()
    })
    monkeypatch.setattr(voice, "_model", None)
    monkeypatch.setattr(voice, "_model_key", None)
    monkeypatch.setattr(voice, "_model_error", None)
    return tmp_path, files


@pytest.mark.parametrize(("file_contents", "problem"), [
    (None, "missing"),
    (b"x", "incomplete"),
    (b"x" * 9, "integrity"),
])
def test_tokenizer_unavailable_never_calls_the_model_sdk(model_files, monkeypatch, file_contents, problem):
    directory, _ = model_files
    tokenizer = directory / "tokenizer.json"
    if file_contents is None:
        tokenizer.unlink()
    else:
        tokenizer.write_bytes(file_contents)

    def unexpected_load(*args, **kwargs):
        pytest.fail("The SDK must never receive an incomplete local model")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=unexpected_load))
    state = model_status()
    assert state["status"] == "not_provisioned"
    assert "tokenizer.json" in state["error"] and problem in state["error"]
    assert voice.PROVISION_MODEL in state["error"]
    with pytest.raises(voice.ModelAssetError, match=problem):
        voice._get_model()


def test_passes_only_verified_model_and_tokenizer_contents_to_the_sdk(model_files, monkeypatch):
    directory, expected_files = model_files
    model = object()

    def load(path, *, files, local_files_only, device, compute_type, cpu_threads):
        assert path == str(directory)
        assert files == expected_files
        assert local_files_only is True
        assert (device, compute_type, cpu_threads) == ("cpu", "int8", 4)
        return model

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=load))
    assert model_status()["model_loaded"] is False
    assert voice._get_model() is model
    assert model_status()["model_loaded"] is True


def test_model_initialization_failure_is_visible_and_can_recover(model_files, monkeypatch):
    def load(*args, **kwargs):
        raise RuntimeError("native init failed")

    sdk = SimpleNamespace(WhisperModel=load)
    monkeypatch.setitem(sys.modules, "faster_whisper", sdk)
    with pytest.raises(RuntimeError, match="could not load"):
        voice._get_model()
    assert model_status()["status"] == "unavailable"
    assert not model_status()["model_loaded"]
    sdk.WhisperModel = lambda *args, **kwargs: object()
    voice._get_model()
    assert model_status()["status"] == "ready"
    assert model_status()["model_loaded"] is True


@pytest.mark.parametrize(("language", "log_probability", "compression", "uncertain"), [
    ("en", -0.4, 1.0, False),
    ("hi", -1.4, 1.0, True),
    ("hi", -0.4, 3.0, True),
    ("ur", -0.4, 1.0, True),
])
def test_transcript_quality_can_require_review_despite_high_language_confidence(
    monkeypatch, language, log_probability, compression, uncertain,
):
    segment = SimpleNamespace(text="processing fee", avg_logprob=log_probability,
                              compression_ratio=compression, end=1.0)
    info = SimpleNamespace(language=language, language_probability=0.95)
    def transcribe(_samples, **kwargs):
        assert kwargs == {"beam_size": 3, "vad_filter": True, "condition_on_previous_text": False}
        return iter([segment]), info

    model = SimpleNamespace(transcribe=transcribe)
    monkeypatch.setattr(voice, "_decode_recording", lambda _: None)
    monkeypatch.setattr(voice, "_get_model", lambda: model)
    result = transcribe_audio(b"recording")
    assert result["uncertain"] is uncertain
    assert bool(result["uncertainty_reasons"]) is uncertain
    assert result["requested_language"] == "auto"


def test_empty_recording_is_rejected_before_model_load():
    with pytest.raises(ValueError, match="empty"):
        transcribe_audio(b"")


def test_oversized_recording_is_rejected_before_decode():
    with pytest.raises(ValueError, match="15 MB"):
        transcribe_audio(b"x" * (15 * 1024 * 1024 + 1))


def test_malformed_audio_does_not_load_model():
    with pytest.raises(ValueError, match="could not be decoded"):
        transcribe_audio(b"not audio")


def test_decoded_audio_length_is_bounded_even_without_duration_metadata(monkeypatch):
    import av

    output = io.BytesIO()
    with wave.open(output, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(8_000)
        sound.writeframes(b"\0\0" * 16_000)
    original_open = av.open

    class WithoutDuration:
        duration = None

        def __init__(self, container):
            self.container = container
            self.streams = container.streams

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.container.close()

        def decode(self, **kwargs):
            return self.container.decode(**kwargs)

    monkeypatch.setattr(av, "open", lambda *args, **kwargs: WithoutDuration(original_open(*args, **kwargs)))
    monkeypatch.setattr(voice, "MAX_AUDIO_SECONDS", 1)
    with pytest.raises(ValueError, match="60 seconds"):
        transcribe_audio(output.getvalue())
