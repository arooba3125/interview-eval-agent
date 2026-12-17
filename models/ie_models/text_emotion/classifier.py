"""Experimental text emotion analysis: transformer models fine-tuned on GoEmotions (multi-label).

Two folder formats are supported:

1. A single model folder saved by finetune_goemotions.ipynb (weights, config, tokenizer and
   inference_config.json with a global threshold).
2. An ensemble folder written by model-training/text/build_ensemble.py: ensemble_config.json
   lists member model folders, each with its temperature (calibration) and weight, plus a
   detection threshold per label. All of it was fitted on the validation split only.

For each member, logits are divided by the member's temperature, turned into probabilities and
(for long answers) maximised over overlapping windows; members are then averaged with their
weights. A label is detected when its probability reaches that label's threshold.

The models were trained on Reddit comments, not interview answers, so results are experimental.
They describe the text only: they are not a measure of the candidate's knowledge, correctness,
confidence, anxiety, passion or job suitability.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
from dataclasses import dataclass  # load dataclass from tools to make simple data classes
from functools import lru_cache  # load lru_cache from function helper tools
from pathlib import Path  # load Path from file path tools
import threading  # load tools to run work at the same time

from ie_models.common.types import TextEmotionResult  # load TextEmotionResult from our own "types" file


class TextEmotionError(Exception):  # our own error type: text emotion error
    """Base class for text emotion errors."""


class EmptyTranscriptError(TextEmotionError, ValueError):  # our own error type: empty transcript
    """The transcript is missing, empty or only whitespace."""


class ModelLoadError(TextEmotionError, RuntimeError):  # our own error type: model load
    """The saved model, tokenizer or configuration could not be loaded."""


def clean_transcript(text: object) -> str:  # clean the text
    """Collapse whitespace and reject empty input."""
    if not isinstance(text, str):  # is it not a text?
        raise EmptyTranscriptError("Transcript must be a string.")  # stop with this error: empty transcript
    cleaned = " ".join(text.split())  # remove extra spaces
    if not cleaned:  # is nothing left?
        raise EmptyTranscriptError("Transcript is empty: there is no text to analyse.")  # stop with this error: empty transcript
    return cleaned  # give back the clean text


def _read_json(path: Path) -> dict:  # read a JSON (JavaScript Object Notation) file
    try:  # try the steps below and catch any error
        return json.loads(path.read_text(encoding="utf-8"))  # read and unpack it
    except (OSError, json.JSONDecodeError) as exc:  # if one of these errors happens
        raise ModelLoadError(f"Could not read {path}: {exc}") from exc  # stop with this error: model load


def _check_threshold(value: object, where: str) -> float:  # check that a cut-off makes sense
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 1:  # is it not a number between 0 and 1?
        raise ModelLoadError(f"{where} must be a threshold between 0 and 1, got {value!r}.")  # stop with this error: model load
    return float(value)  # give it back as a number


def read_inference_config(model_dir: Path) -> dict:  # read the settings of one model
    """Read and check a single model's inference_config.json (threshold, max_length, labels)."""
    path = model_dir / "inference_config.json"  # the settings file
    if not path.is_file():  # is it missing?
        raise ModelLoadError(f"Missing {path}. Expected the model folder saved by finetune_goemotions.ipynb.")  # stop with this error: model load
    cfg = _read_json(path)  # read it
    threshold = _check_threshold(cfg.get("threshold"), f"{path} threshold")  # check the cut-off
    max_length = cfg.get("max_length", 128)  # the longest text in tokens
    if isinstance(max_length, bool) or not isinstance(max_length, int) or max_length < 16:  # is that number wrong?
        raise ModelLoadError(f"{path} has an invalid max_length: {max_length!r}.")  # stop with this error: model load
    labels = cfg.get("labels")  # the names of the emotions
    if not isinstance(labels, list) or not labels or not all(isinstance(x, str) for x in labels):  # is the list wrong?
        raise ModelLoadError(f"{path} must contain a non-empty list of label names.")  # stop with this error: model load
    temperature = float(cfg.get("temperature", 1.0))  # the number that corrects the probabilities
    thresholds = {lab: _check_threshold(t, f"{path} threshold for {lab}") for lab, t in (cfg.get("thresholds") or {}).items()}  # check the cut-off of every emotion
    return {"threshold": threshold, "thresholds": thresholds, "max_length": max_length, "labels": labels,  # give back the settings
            "base_model": str(cfg.get("base_model", "bert")), "temperature": temperature}  # with the base model's name and the temperature


@dataclass  # make a simple class that only holds data
class _Member:  # one model of the group
    name: str  # its name
    tokenizer: object  # splits text into word pieces
    model: object  # the model itself
    temperature: float  # the number that corrects its probabilities
    weight: float  # its share of the vote


class TextEmotionClassifier:  # finds emotions in text
    """Loads the saved model(s) once; call predict() for each transcript."""

    def __init__(self, model_dir: str | Path, device: str | None = None) -> None:  # load all models
        self.model_dir = Path(model_dir)  # remember the model dir
        if not self.model_dir.is_dir():  # is the folder missing?
            raise ModelLoadError(f"Text emotion model folder not found: {self.model_dir}")  # stop with this error: model load
        try:  # try the steps below and catch any error
            import torch  # load PyTorch, the deep learning library
            from transformers import AutoModelForSequenceClassification, AutoTokenizer  # load AutoModelForSequenceClassification, AutoTokenizer from Hugging Face Transformers, the library of language and speech models
        except ImportError as exc:  # if this error happens: import
            raise ModelLoadError('Text emotion analysis needs torch and transformers: pip install -e "../models[text]"') from exc  # stop with this error: model load
        self._torch = torch  # remember the torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")  # use the graphics card if there is one

        ensemble_path = self.model_dir / "ensemble_config.json"  # the settings of a group of models
        if ensemble_path.is_file():  # is there such a file?
            cfg = _read_json(ensemble_path)  # read it
            self.labels = list(cfg.get("labels") or [])  # the names of the emotions
            self.max_length = int(cfg.get("max_length", 128))  # the longest text in tokens
            self.threshold = _check_threshold(cfg.get("threshold"), f"{ensemble_path} threshold")  # the general cut-off
            specs = [(m["name"], (self.model_dir / m["model_dir"]).resolve(), float(m.get("temperature", 1.0)),  # name, folder and temperature of each model
                      float(m.get("weight", 1.0)), m.get("base_model", "")) for m in cfg.get("members", [])]  # and its share of the vote
            if not specs:  # is the list empty?
                raise ModelLoadError(f"{ensemble_path} lists no member models.")  # stop with this error: model load
            thresholds = cfg.get("thresholds") or {}  # the cut-off of each emotion
        else:  # otherwise
            cfg = read_inference_config(self.model_dir)  # read the settings of the single model
            self.labels, self.max_length, self.threshold = cfg["labels"], cfg["max_length"], cfg["threshold"]  # use its values
            specs = [(self.model_dir.name, self.model_dir, cfg["temperature"], 1.0, cfg["base_model"])]  # a group with only one model
            thresholds = cfg["thresholds"]  # the cut-off of each emotion

        self.thresholds = {lab: _check_threshold(thresholds.get(lab, self.threshold), f"threshold for {lab}")  # use the own cut-off of an emotion, or the general one
                           for lab in self.labels}  # for every emotion
        total_w = sum(w for _, _, _, w, _ in specs)  # the sum of all shares
        self.members: list[_Member] = []  # the loaded models
        bases = []  # the base model names
        for name, path, temperature, weight, base in specs:  # go through the models
            try:  # try the steps below and catch any error
                # local_files_only: never download anything. float32 even if saved in half precision.
                tok = AutoTokenizer.from_pretrained(path, local_files_only=True)  # load the tokenizer from the folder
                mdl = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True, dtype=torch.float32)  # load the model from the folder
            except Exception as exc:  # noqa: BLE001 - report any loading failure as one clear error
                raise ModelLoadError(f"Could not load the model or tokenizer from {path}: {exc}") from exc  # stop with this error: model load
            mdl.to(self.device).eval()  # ready for use and not for training
            id2label = mdl.config.id2label  # its emotion names
            member_labels = [id2label[i] for i in range(mdl.config.num_labels)]  # in the order of its outputs
            if member_labels != self.labels:  # are they different from the settings?
                raise ModelLoadError(f"Labels of {path} do not match the configuration ({len(member_labels)} vs {len(self.labels)}).")  # stop with this error: model load
            self.members.append(_Member(name, tok, mdl, temperature, weight / total_w))  # keep the model; all shares add up to 1
            bases.append(base or name)  # keep its base name
        suffix = "" if len(self.members) == 1 else f" (ensemble of {len(self.members)})"  # say how many models there are
        self.model_name = " + ".join(bases) + " fine-tuned on GoEmotions" + suffix  # the name shown to the user
        self._lock = threading.Lock()  # a lock for the prediction

    def _member_probs(self, m: _Member, text: str):  # get the probabilities from one model
        # Long answers are split into overlapping windows; each label keeps its highest probability.
        encoded = m.tokenizer(text, truncation=True, max_length=self.max_length, stride=self.max_length // 4,  # split the text into tokens; long texts become overlapping parts
                              return_overflowing_tokens=True, padding=True, return_tensors="pt")  # make all parts equally long
        encoded.pop("overflow_to_sample_mapping", None)  # remove a value we do not need
        inputs = {k: v.to(self.device) for k, v in encoded.items() if k in ("input_ids", "attention_mask", "token_type_ids")}  # keep only the inputs the model knows
        with self._torch.no_grad():  # no learning now
            logits = m.model(**inputs).logits.float() / m.temperature  # run the model and correct the outputs with the temperature
        probs = self._torch.sigmoid(logits)  # turn the outputs into separate yes/no chances
        return probs.max(dim=0).values.cpu(), int(probs.shape[0])  # the highest chance over all parts, and the number of parts

    def predict(self, transcript: str) -> TextEmotionResult:  # find the emotions of one answer
        text = clean_transcript(transcript)  # clean the text
        combined, chunks = None, 1  # no result yet, one part
        with self._lock:  # only one thread may do this at a time
            for m in self.members:  # go through the models
                p, n = self._member_probs(m, text)  # get its probabilities
                combined = p * m.weight if combined is None else combined + p * m.weight  # add them with its share of the vote
                chunks = max(chunks, n)  # remember the highest number of parts
        per_label = combined.tolist()  # as a normal list
        ranked = sorted(zip(self.labels, per_label), key=lambda kv: kv[1], reverse=True)  # the strongest emotion first
        top_label, top_score = ranked[0]  # the strongest one
        return TextEmotionResult(  # give back the result
            labels=[lab for lab, p in ranked if p >= self.thresholds[lab]],  # the emotions that reach their cut-off
            scores={lab: round(float(p), 4) for lab, p in zip(self.labels, per_label)},  # the rounded chance of every emotion
            top_label=top_label,  # the strongest emotion
            top_score=round(float(top_score), 4),  # its rounded score
            threshold=self.threshold,  # copy the threshold
            thresholds=dict(self.thresholds),  # the cut-offs used
            chunks=chunks,  # the number of parts
            model=self.model_name,  # copy the model name
        )  # end of the returned result


_load_lock = threading.Lock()  # a lock, so the models are not loaded twice


@lru_cache(maxsize=2)  # keep the loaded models for the next time
def _cached_classifier(model_dir: str) -> TextEmotionClassifier:  # get the models
    # Failed loads raise and are not cached, so a fixed model folder works on the next call.
    return TextEmotionClassifier(model_dir)  # load them


def load_classifier(model_dir: str | Path) -> TextEmotionClassifier:  # get the loaded models
    # The server runs requests in a thread pool: without the lock, two first requests would
    # load the model at the same time and one could fail.
    with _load_lock:  # one thread at a time
        return _cached_classifier(str(Path(model_dir).resolve()))  # load them, or use the loaded ones


def analyze_text_emotion(transcript: str, model_dir: str | Path) -> TextEmotionResult:  # the function the server calls
    """Entry point: validate the transcript, load the model(s) once, return the result."""
    clean_transcript(transcript)  # reject empty input before loading the model
    return load_classifier(model_dir).predict(transcript)  # run the models
