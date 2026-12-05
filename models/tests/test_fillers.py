import json

import numpy as np
import pytest

from ie_models.common.types import Transcript
from ie_models.vocal_analysis import measure_delivery
from ie_models.vocal_analysis.fillers import FillerEvent, frame_times, frames_to_events, median_smooth

SR = 16_000


def probs_with(spans: dict[str, list[tuple[float, float]]], seconds: float = 10.0, p: float = 0.9) -> np.ndarray:
    """Frame probabilities (none, uh, um) with P(kind) = p inside the given spans."""
    n = (int(seconds * SR) - 400) // 320 + 1
    out = np.zeros((n, 3), np.float32)
    out[:, 0] = 1.0
    t = frame_times(n)
    for col, kind in ((1, "uh"), (2, "um")):
        for a, b in spans.get(kind, []):
            m = (t >= a) & (t < b)
            out[m] = 0.0
            out[m, col], out[m, 0] = p, 1 - p
    return out


def test_events_have_the_right_kind_and_times() -> None:
    ev = frames_to_events(probs_with({"uh": [(1.0, 1.4)], "um": [(5.0, 5.6)]}), threshold=0.5, median_frames=1)
    assert [e.kind for e in ev] == ["uh", "um"]
    assert ev[0].start_s == pytest.approx(1.0, abs=0.03) and ev[0].end_s == pytest.approx(1.4, abs=0.03)
    assert ev[1].start_s == pytest.approx(5.0, abs=0.03) and ev[1].probability == pytest.approx(0.9)


def test_threshold_short_events_and_gap_merging() -> None:
    p = probs_with({"uh": [(1.0, 1.02), (3.0, 3.2), (3.24, 3.5)]})
    ev = frames_to_events(p, threshold=0.5, median_frames=1, min_duration_s=0.06, merge_gap_s=0.1)
    assert len(ev) == 1 and ev[0].start_s == pytest.approx(3.0, abs=0.03) and ev[0].end_s == pytest.approx(3.5, abs=0.03)
    assert frames_to_events(probs_with({"uh": [(1.0, 1.5)]}, p=0.4), threshold=0.5) == []


def test_median_smoothing_removes_single_frame_spikes() -> None:
    x = np.zeros(50, np.float32)
    x[10] = 1.0
    assert median_smooth(x, 5).max() == 0.0
    assert median_smooth(x, 1)[10] == 1.0


def test_delivery_uses_audio_events_and_transcript_phrases() -> None:
    words = [(f"w{i}", 0.4 * i, 0.4 * i + 0.3) for i in range(30)]
    t = Transcript(text="I mean this is " + " ".join(w for w, _, _ in words), words=words, word_probabilities=[0.95] * 30)
    audio = np.zeros(int(13 * SR), np.float32)
    events = [FillerEvent("um", 2.0, 2.4, 0.9), FillerEvent("uh", 6.0, 6.2, 0.8), FillerEvent("um", 9.0, 9.5, 0.7)]
    m = {x.signal: x for x in measure_delivery(audio, t, events).metrics}["filler_words"]
    assert m.status == "measured" and m.value == 4
    assert m.details["by_word"] == {"um": 2, "uh": 1, "i mean": 1}
    assert m.details["source"] == "audio_model" and len(m.details["events"]) == 3
    plain = {x.signal: x for x in measure_delivery(audio, t).metrics}["filler_words"]
    assert plain.details["source"] == "transcript" and plain.value == 1  # only "I mean" is in the text


def test_detector_runs_on_a_tiny_random_model(tmp_path) -> None:
    transformers = pytest.importorskip("transformers")
    from ie_models.vocal_analysis.fillers import FillerDetector

    cfg = transformers.WavLMConfig(hidden_size=32, num_hidden_layers=2, num_attention_heads=2, intermediate_size=64,
                                   conv_dim=(32,) * 7, num_conv_pos_embeddings=16, num_conv_pos_embedding_groups=4,
                                   num_labels=3, use_weighted_layer_sum=True)
    transformers.WavLMForAudioFrameClassification(cfg).save_pretrained(tmp_path)
    transformers.Wav2Vec2FeatureExtractor(do_normalize=True).save_pretrained(tmp_path)
    (tmp_path / "filler_config.json").write_text(json.dumps({"postprocess": {"threshold": 0.99}}))
    det = FillerDetector(tmp_path, chunk_s=5.0, context_s=1.0)
    audio = np.random.default_rng(0).normal(0, 0.05, 12 * SR).astype(np.float32)
    probs = det.frame_probs(audio)
    assert probs.shape == ((len(audio) - 400) // 320 + 1, 3)
    assert np.allclose(probs.sum(1), 1.0, atol=1e-4)
    assert det.postprocess["threshold"] == 0.99 and det.postprocess["median_frames"] == 5  # file + defaults
    assert isinstance(det.detect(audio), list)


def test_detector_refuses_non_finite_weights(tmp_path) -> None:
    transformers = pytest.importorskip("transformers")
    import torch
    from ie_models.vocal_analysis.fillers import FillerDetector, FillerModelError

    cfg = transformers.WavLMConfig(hidden_size=32, num_hidden_layers=2, num_attention_heads=2, intermediate_size=64,
                                   conv_dim=(32,) * 7, num_conv_pos_embeddings=16, num_conv_pos_embedding_groups=4,
                                   num_labels=3, use_weighted_layer_sum=True)
    m = transformers.WavLMForAudioFrameClassification(cfg)
    with torch.no_grad():
        m.layer_weights[1] = float("inf")
    m.save_pretrained(tmp_path)
    transformers.Wav2Vec2FeatureExtractor(do_normalize=True).save_pretrained(tmp_path)
    with pytest.raises(FillerModelError, match="non-finite"):
        FillerDetector(tmp_path)
