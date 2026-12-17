import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
from pathlib import Path  # load Path from file path tools

import pytest  # load pytest, the testing tool

from ie_models.text_emotion import (  # load these names from our own "text_emotion" file
    EmptyTranscriptError,  # the empty transcript error part
    ModelLoadError,  # the model load error part
    TextEmotionClassifier,  # the text emotion classifier part
    analyze_text_emotion,  # the analyze text emotion part
    clean_transcript,  # the clean transcript part
)  # end of this part

MODEL_DIR = (  # the folder of the BERT model
    Path(__file__).resolve().parents[2]  # start at the main project folder
    / "model-training" / "text" / "outputs" / "bert-goemotions-full" / "model"  # the rest of the path
)  # end of MODEL_DIR


@pytest.mark.parametrize("text", ["", "   ", "\n\t ", None, 42])  # repeat the test with each of these inputs
def test_empty_or_non_text_is_rejected(text) -> None:  # test: empty or non text is rejected
    with pytest.raises(EmptyTranscriptError):  # this must fail with the named error
        clean_transcript(text)  # clean an empty text


def test_whitespace_is_collapsed() -> None:  # test: whitespace is collapsed
    assert clean_transcript("  I  enjoyed\nthat project. ") == "I enjoyed that project."  # check that the result is as expected


def test_empty_transcript_is_rejected_before_loading(tmp_path) -> None:  # test: empty transcript is rejected before loading
    with pytest.raises(EmptyTranscriptError):  # this must fail with the named error
        analyze_text_emotion("  ", tmp_path / "missing")  # an empty text


def test_missing_model_folder(tmp_path) -> None:  # test: missing model folder
    with pytest.raises(ModelLoadError, match="not found"):  # this must fail with the named error
        TextEmotionClassifier(tmp_path / "missing")  # a folder that does not exist


def test_missing_inference_config(tmp_path) -> None:  # test: missing inference config
    with pytest.raises(ModelLoadError, match="inference_config.json"):  # this must fail with the named error
        TextEmotionClassifier(tmp_path)  # a folder without settings


@pytest.mark.parametrize("threshold", [0, 1.5, "0.3", None, True])  # repeat the test with each of these inputs
def test_invalid_threshold(tmp_path, threshold) -> None:  # test: invalid threshold
    (tmp_path / "inference_config.json").write_text(  # write a settings file
        json.dumps({"threshold": threshold, "max_length": 128, "labels": ["joy"]})  # with a wrong cut-off
    )  # end of this part
    with pytest.raises(ModelLoadError, match="threshold"):  # this must fail with the named error
        TextEmotionClassifier(tmp_path)  # loading must fail


@pytest.mark.skipif(not MODEL_DIR.is_dir(), reason="trained model not present")  # skip this test when the model files are missing
def test_real_model_prediction() -> None:  # test: real model prediction
    pytest.importorskip("transformers")  # skip this test if transformers is not installed
    result = analyze_text_emotion("Thank you so much, I really appreciate the opportunity!", MODEL_DIR)  # a sentence full of thanks
    assert len(result.scores) == 28  # check that len(result.scores) equals 28
    assert all(0 <= p <= 1 for p in result.scores.values())  # check that all(0 is at most p is at most 1 for p in result.scores.values())
    assert result.top_label == max(result.scores, key=result.scores.get)  # check that result.top_label equals max(result.scores
    assert all(result.scores[label] >= result.threshold - 1e-4 for label in result.labels)  # check that the result is as expected
    assert "gratitude" in result.labels  # check that "gratitude" in result.labels
