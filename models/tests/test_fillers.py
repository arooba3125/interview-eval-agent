import json  # load JSON (JavaScript Object Notation) tools, to read and write data files

import numpy as np  # load NumPy, for fast maths on lists of numbers
import pytest  # load pytest, the testing tool

from ie_models.common.types import Transcript  # load Transcript from our own "types" file
from ie_models.vocal_analysis import measure_delivery  # load measure_delivery from our own "vocal_analysis" file
from ie_models.vocal_analysis.fillers import FillerEvent, frame_times, frames_to_events, median_smooth  # load FillerEvent, frame_times, frames_to_events, median_smooth from our own "fillers" file

SR = 16_000  # 16,000 sound samples per second


def probs_with(spans: dict[str, list[tuple[float, float]]], seconds: float = 10.0, p: float = 0.9) -> np.ndarray:  # make a table of chances
    """Frame probabilities (none, uh, um) with P(kind) = p inside the given spans."""
    n = (int(seconds * SR) - 400) // 320 + 1  # the number of frames
    out = np.zeros((n, 3), np.float32)  # an empty table
    out[:, 0] = 1.0  # "none" everywhere
    t = frame_times(n)  # the time of every frame
    for col, kind in ((1, "uh"), (2, "um")):  # for "uh" and "um"
        for a, b in spans.get(kind, []):  # go through the wanted times
            m = (t >= a) & (t < b)  # the frames in this time
            out[m] = 0.0  # clear them
            out[m, col], out[m, 0] = p, 1 - p  # set the chance
    return out  # give back the result


def test_events_have_the_right_kind_and_times() -> None:  # test: events have the right kind and times
    ev = frames_to_events(probs_with({"uh": [(1.0, 1.4)], "um": [(5.0, 5.6)]}), threshold=0.5, median_frames=1)  # one "uh" and one "um"
    assert [e.kind for e in ev] == ["uh", "um"]  # check that [e.kind for e in ev] equals ["uh"
    assert ev[0].start_s == pytest.approx(1.0, abs=0.03) and ev[0].end_s == pytest.approx(1.4, abs=0.03)  # check that ev[0].start_s equals pytest.approx(1.0
    assert ev[1].start_s == pytest.approx(5.0, abs=0.03) and ev[1].probability == pytest.approx(0.9)  # check that ev[1].start_s equals pytest.approx(5.0


def test_threshold_short_events_and_gap_merging() -> None:  # test: threshold short events and gap merging
    p = probs_with({"uh": [(1.0, 1.02), (3.0, 3.2), (3.24, 3.5)]})  # one too short and two close together
    ev = frames_to_events(p, threshold=0.5, median_frames=1, min_duration_s=0.06, merge_gap_s=0.1)  # turn them into sounds
    assert len(ev) == 1 and ev[0].start_s == pytest.approx(3.0, abs=0.03) and ev[0].end_s == pytest.approx(3.5, abs=0.03)  # check that len(ev) equals 1 and ev[0].start_s equals pytest.approx(3.0
    assert frames_to_events(probs_with({"uh": [(1.0, 1.5)]}, p=0.4), threshold=0.5) == []  # check that frames_to_events(probs_with({"uh": [(1.0


def test_median_smoothing_removes_single_frame_spikes() -> None:  # test: median smoothing removes single frame spikes
    x = np.zeros(50, np.float32)  # 50 zeros
    x[10] = 1.0  # one single jump
    assert median_smooth(x, 5).max() == 0.0  # check that median_smooth(x
    assert median_smooth(x, 1)[10] == 1.0  # check that median_smooth(x


def test_delivery_uses_audio_events_and_transcript_phrases() -> None:  # test: delivery uses audio events and transcript phrases
    words = [(f"w{i}", 0.4 * i, 0.4 * i + 0.3) for i in range(30)]  # 30 words
    t = Transcript(text="I mean this is " + " ".join(w for w, _, _ in words), words=words, word_probabilities=[0.95] * 30)  # a text with "I mean"
    audio = np.zeros(int(13 * SR), np.float32)  # silence
    events = [FillerEvent("um", 2.0, 2.4, 0.9), FillerEvent("uh", 6.0, 6.2, 0.8), FillerEvent("um", 9.0, 9.5, 0.7)]  # three found sounds
    m = {x.signal: x for x in measure_delivery(audio, t, events).metrics}["filler_words"]  # measure the fillers
    assert m.status == "measured" and m.value == 4  # check that m.status equals "measured" and m.value equals 4
    assert m.details["by_word"] == {"um": 2, "uh": 1, "i mean": 1}  # check that m.details["by_word"] equals {"um": 2
    assert m.details["source"] == "audio_model" and len(m.details["events"]) == 3  # check that the result is as expected
    plain = {x.signal: x for x in measure_delivery(audio, t).metrics}["filler_words"]  # the same without the model
    assert plain.details["source"] == "transcript" and plain.value == 1  # only "I mean" is in the text


def test_detector_runs_on_a_tiny_random_model(tmp_path) -> None:  # test: detector runs on a tiny random model
    transformers = pytest.importorskip("transformers")  # skip this test if transformers is not installed
    from ie_models.vocal_analysis.fillers import FillerDetector  # load FillerDetector from our own "fillers" file

    cfg = transformers.WavLMConfig(hidden_size=32, num_hidden_layers=2, num_attention_heads=2, intermediate_size=64,  # a very small model
                                   conv_dim=(32,) * 7, num_conv_pos_embeddings=16, num_conv_pos_embedding_groups=4,  # with small layers
                                   num_labels=3, use_weighted_layer_sum=True)  # and three outputs
    transformers.WavLMForAudioFrameClassification(cfg).save_pretrained(tmp_path)  # save it with random numbers
    transformers.Wav2Vec2FeatureExtractor(do_normalize=True).save_pretrained(tmp_path)  # save the sound tool
    (tmp_path / "filler_config.json").write_text(json.dumps({"postprocess": {"threshold": 0.99}}))  # save a settings file
    det = FillerDetector(tmp_path, chunk_s=5.0, context_s=1.0)  # load it
    audio = np.random.default_rng(0).normal(0, 0.05, 12 * SR).astype(np.float32)  # 12 seconds of noise
    probs = det.frame_probs(audio)  # get the chances
    assert probs.shape == ((len(audio) - 400) // 320 + 1, 3)  # check that probs.shape equals ((len(audio) - 400) // 320 + 1
    assert np.allclose(probs.sum(1), 1.0, atol=1e-4)  # check that np.allclose(probs.sum(1)
    assert det.postprocess["threshold"] == 0.99 and det.postprocess["median_frames"] == 5  # file + defaults
    assert isinstance(det.detect(audio), list)  # check that isinstance(det.detect(audio)


def test_detector_refuses_non_finite_weights(tmp_path) -> None:  # test: detector refuses non finite weights
    transformers = pytest.importorskip("transformers")  # skip this test if transformers is not installed
    import torch  # load PyTorch, the deep learning library
    from ie_models.vocal_analysis.fillers import FillerDetector, FillerModelError  # load FillerDetector, FillerModelError from our own "fillers" file

    cfg = transformers.WavLMConfig(hidden_size=32, num_hidden_layers=2, num_attention_heads=2, intermediate_size=64,  # a very small model
                                   conv_dim=(32,) * 7, num_conv_pos_embeddings=16, num_conv_pos_embedding_groups=4,  # with small layers
                                   num_labels=3, use_weighted_layer_sum=True)  # and three outputs
    m = transformers.WavLMForAudioFrameClassification(cfg)  # make it
    with torch.no_grad():  # no learning
        m.layer_weights[1] = float("inf")  # break one number
    m.save_pretrained(tmp_path)  # save it
    transformers.Wav2Vec2FeatureExtractor(do_normalize=True).save_pretrained(tmp_path)  # save the sound tool
    with pytest.raises(FillerModelError, match="non-finite"):  # this must fail with the named error
        FillerDetector(tmp_path)  # loading must fail
