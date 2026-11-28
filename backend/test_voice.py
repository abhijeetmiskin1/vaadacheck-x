import io
import wave

import pytest

import voice
from voice import model_status, transcribe_audio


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
