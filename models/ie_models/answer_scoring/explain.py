"""Which words of the quoted passage made the NLI model decide? (integrated gradients, on demand)

Integrated gradients (Sundararajan et al., 2017): the passage's word embeddings are moved in small steps
from a neutral baseline ([MASK] for every passage token) to the real text, and the gradient of the model's
output is averaged along the way. Gradient x (real - baseline), summed over the embedding, is each
token's share of the change in the output; the shares add up to the whole change (completeness).

The explained output is the log-odds of the decision: entailment for a covered key point, contradiction for a
possible conflict. The key point itself is kept fixed. It shows what the model reacted to, not whether the
model is right. Checked with model-training/answer-scoring/evaluate_explanations.py.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import re  # load regular expressions, to search for text patterns
from dataclasses import dataclass  # load dataclass from tools to make simple data classes
from pathlib import Path  # load Path from file path tools
from typing import Literal  # load Literal from type names

import numpy as np  # load NumPy, for fast maths on lists of numbers

from .encoders import NLIModel, load_nli  # load NLIModel, load_nli from our own "encoders" file

STEPS = 48  # against 256 steps: median correlation of the word scores 0.999, about 3 s on a laptop CPU
BATCH = 8  # do 8 steps at once
MAX_PASSAGE_CHARS = 1200  # longest text to explain


@dataclass  # make a simple class that only holds data
class WordWeight:  # one word and its influence
    text: str  # the word
    weight: float  # share of the strongest word, -1 to 1; positive = pushed towards the decision


@dataclass  # make a simple class that only holds data
class Explanation:  # the whole explanation
    decision: str  # the decision that is explained
    words: list[WordWeight]  # all words with their influence
    probability: float  # how sure the model was
    completeness_error: float  # |sum of shares - change in output| / |change in output|


def attribute(nli: NLIModel, passage: str, point: str, decision: Literal["entailment", "contradiction"],  # find the influence of every word
              steps: int = STEPS) -> tuple[list[str], np.ndarray, float, float]:  # number of small steps
    """(words of the passage, attribution of each word in log-odds, probability, completeness error)."""
    torch = nli._torch  # shorter name for PyTorch
    tok, model = nli.tokenizer, nli.model  # shorter names for tokenizer and model
    enc = tok(passage, point, truncation="only_first", max_length=nli.max_length, return_tensors="pt",  # turn both texts into tokens
              return_offsets_mapping=True)  # also remember where each token is in the text
    offsets = enc.pop("offset_mapping")[0].tolist()  # the positions of the tokens
    in_passage = torch.tensor([s == 0 for s in enc.sequence_ids(0)])  # mark the tokens that belong to the answer
    target = nli.idx[0 if decision == "entailment" else 2]  # the output we want to explain
    others = [i for i in range(model.config.num_labels) if i != target]  # the other two outputs

    embed = model.get_input_embeddings()  # the layer that turns tokens into number lists
    with torch.no_grad():  # no learning needed here
        real = embed(enc["input_ids"])  # the number lists of the real text
        base_ids = torch.where(in_passage[None], tok.mask_token_id, enc["input_ids"])  # replace every answer token with an empty "mask" token
        base = embed(base_ids)  # the number lists of the empty text

    def output(x):  # run the model on a mixed text
        kwargs = {k: v.expand(len(x), -1) for k, v in enc.items() if k in ("attention_mask", "token_type_ids")}  # copy the extra inputs for every step
        logits = model(inputs_embeds=x, **kwargs).logits  # the three raw outputs
        return logits[:, target] - torch.logsumexp(logits[:, others], dim=1), logits  # how strongly the decision beats the other two

    total = torch.zeros_like(real[0])  # sum of all gradients, starts at zero
    alphas = (torch.arange(steps, dtype=real.dtype) + 0.5) / steps  # midpoint rule
    with torch.enable_grad():  # gradients are needed here
        for a in alphas.split(BATCH):  # take the steps in groups of 8
            x = (base + a[:, None, None] * (real - base)).detach().requires_grad_(True)  # mix the empty and the real text
            grad, = torch.autograd.grad(output(x)[0].sum(), x)  # how the output changes with the input
            total += grad.sum(0)  # add it to the sum
    per_token = ((real - base)[0] * total / steps).sum(-1).numpy()  # the share of every token
    with torch.no_grad():  # no learning needed here
        f_real, logits = output(real)  # the output for the real text
        change = float(f_real - output(base)[0])  # how much the output changed in total
    error = abs(float(per_token.sum()) - change) / max(abs(change), 1e-6)  # how far the shares are from the total change

    spans = [(m.start(), m.end()) for m in re.finditer(r"\S+", passage)]  # where each word starts and ends
    scores = np.zeros(len(spans))  # one score per word, starts at zero
    for i, (start, end) in enumerate(offsets):  # go through the tokens
        if in_passage[i] and end > start:  # does this token belong to the answer?
            w = next((n for n, (s, e) in enumerate(spans) if s <= end - 1 < e), None)  # tokens may include the space before
            if w is not None:  # was its word found?
                scores[w] += per_token[i]  # add the token's share to the word
    return [passage[s:e] for s, e in spans], scores, float(logits.softmax(-1)[0, target]), error  # words, scores, how sure the model was, and the error


def explain_decision(passage: str, point: str, conflict: bool, nli_dir: str | Path) -> Explanation:  # explain one decision
    passage, point = " ".join(passage.split())[:MAX_PASSAGE_CHARS], " ".join(point.split())  # clean both texts and cut the long one
    if not passage or not point:  # is one of them empty?
        raise ValueError("A passage and a key point are needed.")  # stop with this error: value
    decision = "contradiction" if conflict else "entailment"  # which decision is explained
    words, scores, p, error = attribute(load_nli(nli_dir), passage, point, decision)  # find the influence of every word
    top = float(np.abs(scores).max()) or 1.0  # the strongest influence
    return Explanation(decision, [WordWeight(w, round(float(s) / top, 3)) for w, s in zip(words, scores)],  # scale all words so that the strongest is 1
                       round(p, 4), round(error, 4))  # round the numbers
