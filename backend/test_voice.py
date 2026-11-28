import pytest

from voice import MODEL_PATH, model_status, transcribe_audio


def test_speech_model_is_explicitly_reported():
    state = model_status()
    assert state["offline"] is True
    assert state["engine"] == "faster-whisper"
    assert state["status"] in {"ready", "not_provisioned", "unavailable"}


def test_empty_recording_is_rejected_before_model_load():
    with pytest.raises(ValueError, match="empty"):
        transcribe_audio(b"")


def test_oversized_recording_is_rejected_before_decode():
    with pytest.raises(ValueError, match="15 MB"):
        transcribe_audio(b"x" * (15 * 1024 * 1024 + 1))


def test_malformed_audio_does_not_load_model():
    with pytest.raises(ValueError, match="could not be decoded"):
        transcribe_audio(b"not audio")
