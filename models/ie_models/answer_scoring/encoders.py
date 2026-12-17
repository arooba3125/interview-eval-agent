"""The two pretrained Transformer models used for answer scoring (inference only, CPU).

- SentenceEncoder: a bi-encoder (BAAI/bge-base-en-v1.5). Text -> 768-d unit vector from the [CLS]
  token. Cosine similarity measures how related two texts are; used for relevance and to retrieve
  the parts of an answer that relate to each key point.
- NLIModel: a cross-encoder (DeBERTa-v3-base fine-tuned on MNLI, FEVER and ANLI). Reads a premise
  and a hypothesis together and outputs P(entailment), P(neutral), P(contradiction). Used to check
  whether the answer states a key point, contradicts it, or does neither.

Both load once from a local folder (never downloaded at run time) and are shared between requests.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import threading  # load tools to run work at the same time
from functools import lru_cache  # load lru_cache from function helper tools
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # BGE retrieval instruction


class ScoringModelError(RuntimeError):  # our own error type: scoring model error
    """A scoring model folder is missing or could not be loaded."""


def _check_dir(path: Path, required: str) -> Path:  # make sure the model folder is complete
    path = Path(path)  # make it a path object
    if not (path / required).is_file():  # is the needed file missing?
        raise ScoringModelError(  # stop with this error: scoring model
            f"Model not found in {path} (expected {required}). See README.md (Models) to download it."  # the message with help
        )  # end of this error
    return path  # give back the checked folder


class SentenceEncoder:  # turns sentences into number lists that hold their meaning
    def __init__(self, model_dir: str | Path, max_length: int = 512):  # load the model from its folder
        import torch  # load PyTorch, the deep learning library
        from transformers import AutoModel, AutoTokenizer  # load AutoModel, AutoTokenizer from Hugging Face Transformers, the library of language and speech models

        self.model_dir = _check_dir(Path(model_dir), "model.safetensors")  # check the folder
        try:  # try the steps below and catch any error
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True)  # load the tokenizer, which splits text into word pieces
            self.model = AutoModel.from_pretrained(self.model_dir, local_files_only=True, dtype=torch.float32).eval()  # load the model, ready for use and not for training
        except Exception as exc:  # noqa: BLE001
            raise ScoringModelError(f"Could not load the sentence encoder from {self.model_dir}: {exc}") from exc  # stop with this error: scoring model
        self.max_length = max_length  # remember the max length
        self._torch = torch  # remember the torch

    def encode(self, texts: list[str], query: bool = False, batch_size: int = 32) -> np.ndarray:  # turn texts into number lists (embeddings)
        """Unit-length embeddings, one row per text. `query=True` adds the BGE retrieval prefix."""
        torch = self._torch  # shorter name for PyTorch
        if query:  # are these search texts?
            texts = [QUERY_PREFIX + t for t in texts]  # add the search instruction that BGE expects
        out = []  # collects the results
        with torch.inference_mode():  # no learning now, so run faster
            for i in range(0, len(texts), batch_size):  # go through the texts in groups
                enc = self.tokenizer(texts[i : i + batch_size], padding=True, truncation=True,  # turn the text into tokens of equal length
                                     max_length=self.max_length, return_tensors="pt")  # cut at the longest allowed length
                cls = self.model(**enc).last_hidden_state[:, 0]  # take the first token, which holds the meaning of the whole text
                out.append(torch.nn.functional.normalize(cls, dim=-1).numpy())  # scale every result to length 1
        return np.concatenate(out) if out else np.zeros((0, self.model.config.hidden_size), dtype=np.float32)  # join all groups, or give back an empty table


class NLIModel:  # NLI (Natural Language Inference) model: compares two texts
    def __init__(self, model_dir: str | Path, max_length: int = 384):  # load the model from its folder
        import torch  # load PyTorch, the deep learning library
        from transformers import AutoModelForSequenceClassification, AutoTokenizer  # load AutoModelForSequenceClassification, AutoTokenizer from Hugging Face Transformers, the library of language and speech models

        self.model_dir = _check_dir(Path(model_dir), "model.safetensors")  # check the folder
        try:  # try the steps below and catch any error
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True)  # load the tokenizer, which splits text into word pieces
            self.model = AutoModelForSequenceClassification.from_pretrained(  # load the model with its three-way decision layer
                self.model_dir, local_files_only=True, dtype=torch.float32).eval()  # ready for use and not for training
        except Exception as exc:  # noqa: BLE001
            raise ScoringModelError(f"Could not load the NLI model from {self.model_dir}: {exc}") from exc  # stop with this error: scoring model
        self.model.requires_grad_(False)  # only explain.py uses gradients, and only for the input
        labels = {v.lower(): int(k) for k, v in self.model.config.id2label.items()}  # which output number belongs to which label
        try:  # try the steps below and catch any error
            self.idx = (labels["entailment"], labels["neutral"], labels["contradiction"])  # positions of: states it, neutral, contradicts it
        except KeyError as exc:  # if this error happens: key
            raise ScoringModelError(f"{self.model_dir} is not an entailment/neutral/contradiction model") from exc  # stop with this error: scoring model
        self.max_length = max_length  # remember the max length
        self._torch = torch  # remember the torch

    def predict(self, premises: list[str], hypotheses: list[str], batch_size: int = 32) -> np.ndarray:  # get the three chances for each text pair
        """Rows of (P(entailment), P(neutral), P(contradiction)) for each premise/hypothesis pair."""
        torch = self._torch  # shorter name for PyTorch
        out = np.zeros((len(premises), 3), dtype=np.float32)  # empty table: one row per pair, three chances
        # Batch pairs of similar length together: much less padding, so faster on CPU.
        order = sorted(range(len(premises)), key=lambda n: len(premises[n]) + len(hypotheses[n]))  # sort the pairs by length
        with torch.inference_mode():  # no learning now, so run faster
            for i in range(0, len(order), batch_size):  # go through the pairs in groups
                idx = order[i : i + batch_size]  # the pairs of this group
                enc = self.tokenizer([premises[n] for n in idx], [hypotheses[n] for n in idx], padding=True,  # turn both texts into tokens
                                     truncation="only_first", max_length=self.max_length, return_tensors="pt")  # cut only the answer text if it is too long
                probs = self.model(**enc).logits.softmax(-1).numpy()  # run the model and turn its outputs into chances
                out[idx] = probs[:, list(self.idx)]  # save them in the original order
        return out  # give back the result


_lock = threading.Lock()  # a lock, so a model is not loaded twice at the same time


@lru_cache(maxsize=2)  # keep the loaded model for the next time
def _encoder(path: str) -> SentenceEncoder:  # get the sentence model
    return SentenceEncoder(path)  # load it


@lru_cache(maxsize=2)  # keep the loaded model for the next time
def _nli(path: str) -> NLIModel:  # get the comparison model
    return NLIModel(path)  # load it


def load_nli(nli_dir: str | Path) -> NLIModel:  # get only the comparison model
    with _lock:  # one thread at a time
        return _nli(str(Path(nli_dir).resolve()))  # load it, or use the loaded one


def load_models(encoder_dir: str | Path, nli_dir: str | Path) -> tuple[SentenceEncoder, NLIModel]:  # get both models
    with _lock:  # one thread at a time
        return _encoder(str(Path(encoder_dir).resolve())), _nli(str(Path(nli_dir).resolve()))  # load them, or use the loaded ones
