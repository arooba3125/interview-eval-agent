from pathlib import Path
from types import SimpleNamespace

import pytest

from ie_models.speech_to_text import AudioDecodeError, EmptyAudioError, ModelLoadError, transcribe
from ie_models.speech_to_text.transcriber import _is_hallucination

MODEL_DIR = Path(__file__).resolve().parents[1] / "checkpoints" / "faster-whisper-small.en"


def segment(logprob: float, no_speech: float, words: int = 3) -> SimpleNamespace:
    return SimpleNamespace(avg_logprob=logprob, no_speech_prob=no_speech,
                           words=[SimpleNamespace(start=i * 0.5, end=i * 0.5 + 0.4) for i in range(words)])


@pytest.mark.parametrize("logprob, no_speech", [(-0.80, 0.83), (-0.94, 0.90), (-1.2, 0.4)])
def test_text_invented_over_noise_is_dropped(logprob, no_speech) -> None:
    assert _is_hallucination(segment(logprob, no_speech))


# Measured on clean, very quiet (-54 dB) and babble-covered speech.
@pytest.mark.parametrize("logprob, no_speech", [(-0.19, 0.0), (-0.26, 0.21), (-0.52, 0.07)])
def test_real_speech_is_kept(logprob, no_speech) -> None:
    assert not _is_hallucination(segment(logprob, no_speech))


def test_empty_audio_is_rejected_before_loading(tmp_path) -> None:
    with pytest.raises(EmptyAudioError):
        transcribe(b"", tmp_path / "no-model")


def test_missing_model_folder(tmp_path) -> None:
    with pytest.raises(ModelLoadError, match="not found"):
        transcribe(b"some bytes", tmp_path / "no-model")


@pytest.mark.skipif(not (MODEL_DIR / "model.bin").is_file(), reason="faster-whisper-small.en not downloaded")
def test_undecodable_audio() -> None:
    pytest.importorskip("faster_whisper")
    with pytest.raises(AudioDecodeError):
        transcribe(b"not audio" * 20, MODEL_DIR)


@pytest.mark.skipif(not (MODEL_DIR / "model.bin").is_file(), reason="faster-whisper-small.en not downloaded")
def test_silence_gives_empty_transcript() -> None:
    av = pytest.importorskip("av")
    import io

    import numpy as np

    # Two seconds of silence, encoded as webm/opus like a browser recording.
    buf = io.BytesIO()
    out = av.open(buf, "w", format="webm")
    stream = out.add_stream("libopus", rate=48000)
    stream.layout = "mono"
    frame = av.AudioFrame.from_ndarray(np.zeros((1, 96000), dtype=np.int16), format="s16", layout="mono")
    frame.sample_rate = 48000
    for p in stream.encode(frame):
        out.mux(p)
    for p in stream.encode(None):
        out.mux(p)
    out.close()

    result = transcribe(buf.getvalue(), MODEL_DIR)
    assert result.text == ""
    assert 1.5 < result.duration_s < 2.5
