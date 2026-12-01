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
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import threading

from ie_models.common.types import TextEmotionResult


class TextEmotionError(Exception):
    """Base class for text emotion errors."""


class EmptyTranscriptError(TextEmotionError, ValueError):
    """The transcript is missing, empty or only whitespace."""


class ModelLoadError(TextEmotionError, RuntimeError):
    """The saved model, tokenizer or configuration could not be loaded."""


def clean_transcript(text: object) -> str:
    """Collapse whitespace and reject empty input."""
    if not isinstance(text, str):
        raise EmptyTranscriptError("Transcript must be a string.")
    cleaned = " ".join(text.split())
    if not cleaned:
        raise EmptyTranscriptError("Transcript is empty: there is no text to analyse.")
    return cleaned


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelLoadError(f"Could not read {path}: {exc}") from exc


def _check_threshold(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 1:
        raise ModelLoadError(f"{where} must be a threshold between 0 and 1, got {value!r}.")
    return float(value)


def read_inference_config(model_dir: Path) -> dict:
    """Read and check a single model's inference_config.json (threshold, max_length, labels)."""
    path = model_dir / "inference_config.json"
    if not path.is_file():
        raise ModelLoadError(f"Missing {path}. Expected the model folder saved by finetune_goemotions.ipynb.")
    cfg = _read_json(path)
    threshold = _check_threshold(cfg.get("threshold"), f"{path} threshold")
    max_length = cfg.get("max_length", 128)
    if isinstance(max_length, bool) or not isinstance(max_length, int) or max_length < 16:
        raise ModelLoadError(f"{path} has an invalid max_length: {max_length!r}.")
    labels = cfg.get("labels")
    if not isinstance(labels, list) or not labels or not all(isinstance(x, str) for x in labels):
        raise ModelLoadError(f"{path} must contain a non-empty list of label names.")
    temperature = float(cfg.get("temperature", 1.0))
    thresholds = {lab: _check_threshold(t, f"{path} threshold for {lab}") for lab, t in (cfg.get("thresholds") or {}).items()}
    return {"threshold": threshold, "thresholds": thresholds, "max_length": max_length, "labels": labels,
            "base_model": str(cfg.get("base_model", "bert")), "temperature": temperature}


@dataclass
class _Member:
    name: str
    tokenizer: object
    model: object
    temperature: float
    weight: float


class TextEmotionClassifier:
    """Loads the saved model(s) once; call predict() for each transcript."""

    def __init__(self, model_dir: str | Path, device: str | None = None) -> None:
        self.model_dir = Path(model_dir)
        if not self.model_dir.is_dir():
            raise ModelLoadError(f"Text emotion model folder not found: {self.model_dir}")
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:
            raise ModelLoadError('Text emotion analysis needs torch and transformers: pip install -e "../models[text]"') from exc
        self._torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")

        ensemble_path = self.model_dir / "ensemble_config.json"
        if ensemble_path.is_file():
            cfg = _read_json(ensemble_path)
            self.labels = list(cfg.get("labels") or [])
            self.max_length = int(cfg.get("max_length", 128))
            self.threshold = _check_threshold(cfg.get("threshold"), f"{ensemble_path} threshold")
            specs = [(m["name"], (self.model_dir / m["model_dir"]).resolve(), float(m.get("temperature", 1.0)),
                      float(m.get("weight", 1.0)), m.get("base_model", "")) for m in cfg.get("members", [])]
            if not specs:
                raise ModelLoadError(f"{ensemble_path} lists no member models.")
            thresholds = cfg.get("thresholds") or {}
        else:
            cfg = read_inference_config(self.model_dir)
            self.labels, self.max_length, self.threshold = cfg["labels"], cfg["max_length"], cfg["threshold"]
            specs = [(self.model_dir.name, self.model_dir, cfg["temperature"], 1.0, cfg["base_model"])]
            thresholds = cfg["thresholds"]

        self.thresholds = {lab: _check_threshold(thresholds.get(lab, self.threshold), f"threshold for {lab}")
                           for lab in self.labels}
        total_w = sum(w for _, _, _, w, _ in specs)
        self.members: list[_Member] = []
        bases = []
        for name, path, temperature, weight, base in specs:
            try:
                # local_files_only: never download anything. float32 even if saved in half precision.
                tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
                mdl = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True, dtype=torch.float32)
            except Exception as exc:  # noqa: BLE001 - report any loading failure as one clear error
                raise ModelLoadError(f"Could not load the model or tokenizer from {path}: {exc}") from exc
            mdl.to(self.device).eval()
            id2label = mdl.config.id2label
            member_labels = [id2label[i] for i in range(mdl.config.num_labels)]
            if member_labels != self.labels:
                raise ModelLoadError(f"Labels of {path} do not match the configuration ({len(member_labels)} vs {len(self.labels)}).")
            self.members.append(_Member(name, tok, mdl, temperature, weight / total_w))
            bases.append(base or name)
        suffix = "" if len(self.members) == 1 else f" (ensemble of {len(self.members)})"
        self.model_name = " + ".join(bases) + " fine-tuned on GoEmotions" + suffix
        self._lock = threading.Lock()

    def _member_probs(self, m: _Member, text: str):
        # Long answers are split into overlapping windows; each label keeps its highest probability.
        encoded = m.tokenizer(text, truncation=True, max_length=self.max_length, stride=self.max_length // 4,
                              return_overflowing_tokens=True, padding=True, return_tensors="pt")
        encoded.pop("overflow_to_sample_mapping", None)
        inputs = {k: v.to(self.device) for k, v in encoded.items() if k in ("input_ids", "attention_mask", "token_type_ids")}
        with self._torch.no_grad():
            logits = m.model(**inputs).logits.float() / m.temperature
        probs = self._torch.sigmoid(logits)
        return probs.max(dim=0).values.cpu(), int(probs.shape[0])

    def predict(self, transcript: str) -> TextEmotionResult:
        text = clean_transcript(transcript)
        combined, chunks = None, 1
        with self._lock:
            for m in self.members:
                p, n = self._member_probs(m, text)
                combined = p * m.weight if combined is None else combined + p * m.weight
                chunks = max(chunks, n)
        per_label = combined.tolist()
        ranked = sorted(zip(self.labels, per_label), key=lambda kv: kv[1], reverse=True)
        top_label, top_score = ranked[0]
        return TextEmotionResult(
            labels=[lab for lab, p in ranked if p >= self.thresholds[lab]],
            scores={lab: round(float(p), 4) for lab, p in zip(self.labels, per_label)},
            top_label=top_label,
            top_score=round(float(top_score), 4),
            threshold=self.threshold,
            thresholds=dict(self.thresholds),
            chunks=chunks,
            model=self.model_name,
        )


_load_lock = threading.Lock()


@lru_cache(maxsize=2)
def _cached_classifier(model_dir: str) -> TextEmotionClassifier:
    # Failed loads raise and are not cached, so a fixed model folder works on the next call.
    return TextEmotionClassifier(model_dir)


def load_classifier(model_dir: str | Path) -> TextEmotionClassifier:
    # The server runs requests in a thread pool: without the lock, two first requests would
    # load the model at the same time and one could fail.
    with _load_lock:
        return _cached_classifier(str(Path(model_dir).resolve()))


def analyze_text_emotion(transcript: str, model_dir: str | Path) -> TextEmotionResult:
    """Entry point: validate the transcript, load the model(s) once, return the result."""
    clean_transcript(transcript)  # reject empty input before loading the model
    return load_classifier(model_dir).predict(transcript)
