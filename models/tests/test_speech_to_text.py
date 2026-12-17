from pathlib import Path  # load Path from file path tools
from types import SimpleNamespace  # load SimpleNamespace from simple object tools

import pytest  # load pytest, the testing tool

from ie_models.speech_to_text import AudioDecodeError, EmptyAudioError, ModelLoadError, transcribe  # load AudioDecodeError, EmptyAudioError, ModelLoadError, transcribe from our own "speech_to_text" file
from ie_models.speech_to_text.transcriber import _is_hallucination  # load _is_hallucination from our own "transcriber" file

MODEL_DIR = Path(__file__).resolve().parents[1] / "checkpoints" / "faster-whisper-small.en"  # the folder of the Whisper model


def segment(logprob: float, no_speech: float, words: int = 3) -> SimpleNamespace:  # make a fake Whisper result
    return SimpleNamespace(avg_logprob=logprob, no_speech_prob=no_speech,  # how sure it is, and if it is speech
                           words=[SimpleNamespace(start=i * 0.5, end=i * 0.5 + 0.4) for i in range(words)])  # with a few words


@pytest.mark.parametrize("logprob, no_speech", [(-0.80, 0.83), (-0.94, 0.90), (-1.2, 0.4)])  # repeat the test with each of these inputs
def test_text_invented_over_noise_is_dropped(logprob, no_speech) -> None:  # test: text invented over noise is dropped
    assert _is_hallucination(segment(logprob, no_speech))  # check that _is_hallucination(segment(logprob


# Measured on clean, very quiet (-54 dB) and babble-covered speech.
@pytest.mark.parametrize("logprob, no_speech", [(-0.19, 0.0), (-0.26, 0.21), (-0.52, 0.07)])  # repeat the test with each of these inputs
def test_real_speech_is_kept(logprob, no_speech) -> None:  # test: real speech is kept
    assert not _is_hallucination(segment(logprob, no_speech))  # check that not _is_hallucination(segment(logprob


def test_empty_audio_is_rejected_before_loading(tmp_path) -> None:  # test: empty audio is rejected before loading
    with pytest.raises(EmptyAudioError):  # this must fail with the named error
        transcribe(b"", tmp_path / "no-model")  # an empty recording


def test_missing_model_folder(tmp_path) -> None:  # test: missing model folder
    with pytest.raises(ModelLoadError, match="not found"):  # this must fail with the named error
        transcribe(b"some bytes", tmp_path / "no-model")  # no model folder


@pytest.mark.skipif(not (MODEL_DIR / "model.bin").is_file(), reason="faster-whisper-small.en not downloaded")  # skip this test when the model files are missing
def test_undecodable_audio() -> None:  # test: undecodable audio
    pytest.importorskip("faster_whisper")  # skip this test if faster_whisper is not installed
    with pytest.raises(AudioDecodeError):  # this must fail with the named error
        transcribe(b"not audio" * 20, MODEL_DIR)  # something that is not sound


@pytest.mark.skipif(not (MODEL_DIR / "model.bin").is_file(), reason="faster-whisper-small.en not downloaded")  # skip this test when the model files are missing
def test_silence_gives_empty_transcript() -> None:  # test: silence gives empty transcript
    av = pytest.importorskip("av")  # skip this test if av is not installed
    import io  # load tools to treat memory like a file

    import numpy as np  # load NumPy, for fast maths on lists of numbers

    # Two seconds of silence, encoded as webm/opus like a browser recording.
    buf = io.BytesIO()  # a file in memory
    out = av.open(buf, "w", format="webm")  # make a webm file
    stream = out.add_stream("libopus", rate=48000)  # with a sound track
    stream.layout = "mono"  # one channel
    frame = av.AudioFrame.from_ndarray(np.zeros((1, 96000), dtype=np.int16), format="s16", layout="mono")  # two seconds of silence
    frame.sample_rate = 48000  # 48,000 samples per second
    for p in stream.encode(frame):  # pack the sound
        out.mux(p)  # write it
    for p in stream.encode(None):  # pack the rest
        out.mux(p)  # write it
    out.close()  # finish the file

    result = transcribe(buf.getvalue(), MODEL_DIR)  # turn it into text
    assert result.text == ""  # check that result.text equals ""
    assert 1.5 < result.duration_s < 2.5  # check that 1.5 < result.duration_s < 2.5
