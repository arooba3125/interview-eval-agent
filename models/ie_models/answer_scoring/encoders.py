"""The two pretrained Transformer models used for answer scoring (inference only, CPU).

- SentenceEncoder: a bi-encoder (BAAI/bge-base-en-v1.5). Text -> 768-d unit vector from the [CLS]
  token. Cosine similarity measures how related two texts are; used for relevance and to retrieve
  the parts of an answer that relate to each key point.
- NLIModel: a cross-encoder (DeBERTa-v3-base fine-tuned on MNLI, FEVER and ANLI). Reads a premise
  and a hypothesis together and outputs P(entailment), P(neutral), P(contradiction). Used to check
  whether the answer states a key point, contradicts it, or does neither.

Both load once from a local folder (never downloaded at run time) and are shared between requests.
"""
from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # BGE retrieval instruction


class ScoringModelError(RuntimeError):
    """A scoring model folder is missing or could not be loaded."""


def _check_dir(path: Path, required: str) -> Path:
    path = Path(path)
    if not (path / required).is_file():
        raise ScoringModelError(
            f"Model not found in {path} (expected {required}). See README.md (Models) to download it."
        )
    return path


class SentenceEncoder:
    def __init__(self, model_dir: str | Path, max_length: int = 512):
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.model_dir = _check_dir(Path(model_dir), "model.safetensors")
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True)
            self.model = AutoModel.from_pretrained(self.model_dir, local_files_only=True, dtype=torch.float32).eval()
        except Exception as exc:  # noqa: BLE001
            raise ScoringModelError(f"Could not load the sentence encoder from {self.model_dir}: {exc}") from exc
        self.max_length = max_length
        self._torch = torch

    def encode(self, texts: list[str], query: bool = False, batch_size: int = 32) -> np.ndarray:
        """Unit-length embeddings, one row per text. `query=True` adds the BGE retrieval prefix."""
        torch = self._torch
        if query:
            texts = [QUERY_PREFIX + t for t in texts]
        out = []
        with torch.inference_mode():
            for i in range(0, len(texts), batch_size):
                enc = self.tokenizer(texts[i : i + batch_size], padding=True, truncation=True,
                                     max_length=self.max_length, return_tensors="pt")
                cls = self.model(**enc).last_hidden_state[:, 0]
                out.append(torch.nn.functional.normalize(cls, dim=-1).numpy())
        return np.concatenate(out) if out else np.zeros((0, self.model.config.hidden_size), dtype=np.float32)


class NLIModel:
    def __init__(self, model_dir: str | Path, max_length: int = 384):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.model_dir = _check_dir(Path(model_dir), "model.safetensors")
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True)
            self.model = AutoModelForSequenceClassification.from_pretrained(
                self.model_dir, local_files_only=True, dtype=torch.float32).eval()
        except Exception as exc:  # noqa: BLE001
            raise ScoringModelError(f"Could not load the NLI model from {self.model_dir}: {exc}") from exc
        self.model.requires_grad_(False)  # only explain.py uses gradients, and only for the input
        labels = {v.lower(): int(k) for k, v in self.model.config.id2label.items()}
        try:
            self.idx = (labels["entailment"], labels["neutral"], labels["contradiction"])
        except KeyError as exc:
            raise ScoringModelError(f"{self.model_dir} is not an entailment/neutral/contradiction model") from exc
        self.max_length = max_length
        self._torch = torch

    def predict(self, premises: list[str], hypotheses: list[str], batch_size: int = 32) -> np.ndarray:
        """Rows of (P(entailment), P(neutral), P(contradiction)) for each premise/hypothesis pair."""
        torch = self._torch
        out = np.zeros((len(premises), 3), dtype=np.float32)
        # Batch pairs of similar length together: much less padding, so faster on CPU.
        order = sorted(range(len(premises)), key=lambda n: len(premises[n]) + len(hypotheses[n]))
        with torch.inference_mode():
            for i in range(0, len(order), batch_size):
                idx = order[i : i + batch_size]
                enc = self.tokenizer([premises[n] for n in idx], [hypotheses[n] for n in idx], padding=True,
                                     truncation="only_first", max_length=self.max_length, return_tensors="pt")
                probs = self.model(**enc).logits.softmax(-1).numpy()
                out[idx] = probs[:, list(self.idx)]
        return out


_lock = threading.Lock()


@lru_cache(maxsize=2)
def _encoder(path: str) -> SentenceEncoder:
    return SentenceEncoder(path)


@lru_cache(maxsize=2)
def _nli(path: str) -> NLIModel:
    return NLIModel(path)


def load_nli(nli_dir: str | Path) -> NLIModel:
    with _lock:
        return _nli(str(Path(nli_dir).resolve()))


def load_models(encoder_dir: str | Path, nli_dir: str | Path) -> tuple[SentenceEncoder, NLIModel]:
    with _lock:
        return _encoder(str(Path(encoder_dir).resolve())), _nli(str(Path(nli_dir).resolve()))
