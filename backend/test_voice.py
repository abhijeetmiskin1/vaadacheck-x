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


@pytest.mark.parametrize(("requested", "detected", "probability", "log_probability", "compression", "reasons"), [
    ("auto", "en", 0.95, -0.4, 1.0, []),
    ("auto", "ur", 0.95, -0.4, 1.0, ["unsupported_language"]),
    ("auto", "en", 0.30, -0.4, 1.0, ["language_unclear"]),
    ("en", "en", 1.0, -0.4, 1.0, []),
    ("hi", "hi", 1.0, -1.4, 1.0, ["low_segment_score"]),
    ("hi", "hi", 1.0, -0.4, 3.0, ["repetitive_segment"]),
])
def test_transcript_quality_review_applies_to_detected_and_configured_language(
    monkeypatch, requested, detected, probability, log_probability, compression, reasons,
):
    segment = SimpleNamespace(text="processing fee", avg_logprob=log_probability,
                              compression_ratio=compression, end=1.0)
    info = SimpleNamespace(language=detected, language_probability=probability)

    def transcribe(_samples, **kwargs):
        assert kwargs == {"language": None if requested == "auto" else requested, "task": "transcribe",
                          "beam_size": 3, "vad_filter": True, "condition_on_previous_text": False,
                          "initial_prompt": voice.DOMAIN_INITIAL_PROMPT}
        return iter([segment]), info

    model = SimpleNamespace(transcribe=transcribe)
    monkeypatch.setattr(voice, "_decode_recording", lambda _: None)
    monkeypatch.setattr(voice, "_get_model", lambda: model)
    result = transcribe_audio(b"recording", requested)
    assert result["transcript"] == "processing fee"
    assert result["language"] == detected
    assert result["uncertain"] is bool(reasons)
    assert result["uncertainty_reasons"] == reasons
    assert result["requested_language"] == requested
    assert result["language_probability"] == (probability if requested == "auto" else None)


def test_domain_recovery_suggests_loan_agreement_without_mutating_raw_transcript_or_amounts():
    for garbled in (
        "Hello. I need help with low nagriming.",
        "Hello, I need a help with my low necromancy.",
        "Hello, I need help with my low nagrimad.",
        "Hello, I need help with my alone agreement.",
    ):
        suggested, hints = voice.suggest_domain_recovery(garbled)
        assert suggested is not None and "loan agreement" in suggested.lower(), garbled
        assert hints and hints[0]["suggested"] == "loan agreement"
    assert voice.suggest_domain_recovery("Processing fee is 0 rupees, not 3000.") == (None, [])
    assert voice.suggest_domain_recovery("Hello, I need help with my loan agreement.") == (None, [])


def test_audio_signal_diagnostics_detects_quiet_and_clipped_inputs():
    quiet_diag = voice.analyze_audio_signal([0.001] * 3200, container_format="wav")
    assert quiet_diag["mostly_silent"] is True
    assert "input_very_quiet" in quiet_diag["warnings"]
    clipped_diag = voice.analyze_audio_signal([0.995] * 3200, container_format="wav")
    assert clipped_diag["clipped"] is True
    assert "input_clipping" in clipped_diag["warnings"]


def test_empty_recording_is_rejected_before_model_load():
    with pytest.raises(ValueError, match="empty"):
        transcribe_audio(b"")


def test_repeated_one_word_hallucination_requires_review_even_below_compression_limit(monkeypatch):
    text = "xtiqan. xtiqan. xtiqan. xtiqan. xtiqan."
    segment = SimpleNamespace(text=text, avg_logprob=-0.4, compression_ratio=1.4, end=2.3)
    info = SimpleNamespace(language="hi", language_probability=1.0)
    model = SimpleNamespace(transcribe=lambda *_args, **_kwargs: (iter([segment]), info))
    monkeypatch.setattr(voice, "_decode_recording", lambda _: None)
    monkeypatch.setattr(voice, "_get_model", lambda: model)

    result = transcribe_audio(b"recording", "hi")

    assert result["transcript"] == text
    assert result["uncertain"] is True
    assert result["uncertainty_reasons"] == ["repetitive_segment"]


def test_oversized_recording_is_rejected_before_decode():
    with pytest.raises(ValueError, match="15 MB"):
        transcribe_audio(b"x" * (15 * 1024 * 1024 + 1))


def test_malformed_audio_does_not_load_model():
    with pytest.raises(ValueError, match="could not be decoded"):
        transcribe_audio(b"not audio")


@pytest.mark.parametrize(("media_type", "container", "codec", "options"), [
    ("audio/webm;codecs=opus", "webm", "libopus", {}),
    ("audio/mp4", "mp4", "aac", {"movflags": "empty_moov+frag_keyframe+default_base_moof"}),
])
def test_browser_audio_containers_pass_upload_validation_and_decode(monkeypatch, media_type, container, codec, options):
    import av
    import main
    from fastapi.testclient import TestClient

    recording = io.BytesIO()
    with av.open(recording, mode="w", format=container, options=options) as output:
        stream = output.add_stream(codec, rate=48_000)
        frame = av.AudioFrame(format="s16", layout="mono", samples=960)
        frame.sample_rate = 48_000
        frame.planes[0].update(bytes(frame.planes[0].buffer_size))
        for next_frame in (frame, None):
            for packet in stream.encode(next_frame):
                output.mux(packet)

    def read_recording(data, language):
        return {"samples": len(voice._decode_recording(data)), "requested_language": language}

    monkeypatch.setattr(main, "transcribe_audio", read_recording)
    with TestClient(main.app, base_url="http://localhost") as client:
        files = {"file": ("recording", recording.getvalue(), media_type)}
        for form, expected in (({}, "auto"), ({"language": "en"}, "en"), ({"language": "hi"}, "hi")):
            response = client.post("/api/voice/transcribe", files=files, data=form)
            assert response.status_code == 200, response.text
            assert response.json()["samples"] > 0
            assert response.json()["requested_language"] == expected
        unsupported = client.post("/api/voice/transcribe", files=files, data={"language": "ar"})
        assert unsupported.status_code == 422
        mismatch = client.post("/api/voice/transcribe", files={"file": ("recording", recording.getvalue(), "audio/wav")})
        assert mismatch.status_code == 415


def test_audio_file_limit_is_applied_before_decoding(monkeypatch):
    import main
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "MAX_AUDIO_UPLOAD", 8)
    with TestClient(main.app, base_url="http://localhost") as client:
        response = client.post("/api/voice/transcribe", files={"file": ("recording", b"OggS" + bytes(5), "audio/ogg")})
    assert response.status_code == 413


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
