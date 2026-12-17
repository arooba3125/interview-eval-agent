"""Which words of the quoted passage made the NLI model decide? (integrated gradients, on demand)

Integrated gradients (Sundararajan et al., 2017): the passage's word embeddings are moved in small steps
from a neutral baseline ([MASK] for every passage token) to the real text, and the gradient of the model's
output is averaged along the way. Gradient x (real - baseline), summed over the embedding, is each
token's share of the change in the output; the shares add up to the whole change (completeness).

The explained output is the log-odds of the decision: entailment for a covered key point, contradiction for a
possible conflict. The key point itself is kept fixed. It shows what the model reacted to, not whether the
model is right. Checked with model-training/answer-scoring/evaluate_explanations.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np

from .encoders import NLIModel, load_nli

STEPS = 48  # against 256 steps: median correlation of the word scores 0.999, about 3 s on a laptop CPU
BATCH = 8
MAX_PASSAGE_CHARS = 1200


@dataclass
class WordWeight:
    text: str
    weight: float  # share of the strongest word, -1 to 1; positive = pushed towards the decision


@dataclass
class Explanation:
    decision: str
    words: list[WordWeight]
    probability: float
    completeness_error: float  # |sum of shares - change in output| / |change in output|


def attribute(nli: NLIModel, passage: str, point: str, decision: Literal["entailment", "contradiction"],
              steps: int = STEPS) -> tuple[list[str], np.ndarray, float, float]:
    """(words of the passage, attribution of each word in log-odds, probability, completeness error)."""
    torch = nli._torch
    tok, model = nli.tokenizer, nli.model
    enc = tok(passage, point, truncation="only_first", max_length=nli.max_length, return_tensors="pt",
              return_offsets_mapping=True)
    offsets = enc.pop("offset_mapping")[0].tolist()
    in_passage = torch.tensor([s == 0 for s in enc.sequence_ids(0)])
    target = nli.idx[0 if decision == "entailment" else 2]
    others = [i for i in range(model.config.num_labels) if i != target]

    embed = model.get_input_embeddings()
    with torch.no_grad():
        real = embed(enc["input_ids"])
        base_ids = torch.where(in_passage[None], tok.mask_token_id, enc["input_ids"])
        base = embed(base_ids)

    def output(x):
        kwargs = {k: v.expand(len(x), -1) for k, v in enc.items() if k in ("attention_mask", "token_type_ids")}
        logits = model(inputs_embeds=x, **kwargs).logits
        return logits[:, target] - torch.logsumexp(logits[:, others], dim=1), logits

    total = torch.zeros_like(real[0])
    alphas = (torch.arange(steps, dtype=real.dtype) + 0.5) / steps  # midpoint rule
    with torch.enable_grad():
        for a in alphas.split(BATCH):
            x = (base + a[:, None, None] * (real - base)).detach().requires_grad_(True)
            grad, = torch.autograd.grad(output(x)[0].sum(), x)
            total += grad.sum(0)
    per_token = ((real - base)[0] * total / steps).sum(-1).numpy()
    with torch.no_grad():
        f_real, logits = output(real)
        change = float(f_real - output(base)[0])
    error = abs(float(per_token.sum()) - change) / max(abs(change), 1e-6)

    spans = [(m.start(), m.end()) for m in re.finditer(r"\S+", passage)]
    scores = np.zeros(len(spans))
    for i, (start, end) in enumerate(offsets):
        if in_passage[i] and end > start:
            w = next((n for n, (s, e) in enumerate(spans) if s <= end - 1 < e), None)  # tokens may include the space before
            if w is not None:
                scores[w] += per_token[i]
    return [passage[s:e] for s, e in spans], scores, float(logits.softmax(-1)[0, target]), error


def explain_decision(passage: str, point: str, conflict: bool, nli_dir: str | Path) -> Explanation:
    passage, point = " ".join(passage.split())[:MAX_PASSAGE_CHARS], " ".join(point.split())
    if not passage or not point:
        raise ValueError("A passage and a key point are needed.")
    decision = "contradiction" if conflict else "entailment"
    words, scores, p, error = attribute(load_nli(nli_dir), passage, point, decision)
    top = float(np.abs(scores).max()) or 1.0
    return Explanation(decision, [WordWeight(w, round(float(s) / top, 3)) for w, s in zip(words, scores)],
                       round(p, 4), round(error, 4))
