"""Answer-content scoring with two pretrained Transformers (inference only).

Pipeline for one answer:

1. Segment the transcript into sentences and overlapping two-sentence passages.
2. Relevance: cosine similarity between the question and the answer (bi-encoder embeddings),
   scaled to 0-1 and thresholded with values fitted on SciEntsBank (see calibration.json). An answer
   that states at least half of the core key points also counts as on topic.
3. Key points (from rubrics.json): for each point, retrieve the most similar passages by
   embedding similarity, then run the NLI cross-encoder on (passage, key point). The point is
   covered when P(entailment) reaches the fitted threshold. It is flagged as a possible conflict
   when it is not covered and P(contradiction) reaches its threshold in both directions
   (passage -> point and point -> passage), which removes many one-sided false alarms.
4. Behavioural questions: zero-shot STAR detection, each STAR part matched one-to-one to the
   sentence that entails it most (NLI), so one sentence cannot count for several parts.
5. Completeness = share of core points covered; depth = share of advanced points covered;
   correctness = 1 - share of points contradicted; knowledge level from core and advanced coverage.

The scores describe what was said compared with reference key points. They are estimates from
models and can miss paraphrases or unusual but valid answers.
"""
from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from ie_models.common.types import AnswerScore, KeyPointResult

from .encoders import load_models

HERE = Path(__file__).resolve().parent
RUBRICS_PATH = HERE / "rubrics.json"
CALIBRATION_PATH = HERE / "calibration.json"
MODEL_CALIBRATION = "answer_calibration.json"  # optional, inside a fine-tuned NLI model's folder
MAX_CHARS = 8000
STAR_THRESHOLD = 0.5  # see the STAR check in models/tests/test_answer_scoring.py and docs/MODELS.md
STAR_DISPLAY = {
    "situation": "You set out the situation or background.",
    "task": "You state your goal, problem or responsibility.",
    "action": "You describe what you did.",
    "result": "You describe the outcome.",
}
TOP_K = 3


class EmptyAnswerError(ValueError):
    """The transcript is missing or empty."""


@dataclass(frozen=True)
class Calibration:
    entailment: float = 0.5  # P(entailment) for a key point to count as stated
    contradiction: float = 0.7  # P(contradiction) to flag a possible conflict
    relevance_threshold: float = 0.5  # cosine similarity: below = possibly off topic
    relevance_low: float = 0.3  # cosine mapped to 0
    relevance_high: float = 0.8  # cosine mapped to 1

    @classmethod
    def load(cls, path: Path = CALIBRATION_PATH, nli_dir: str | Path | None = None) -> "Calibration":
        """Thresholds from calibration.json. A fine-tuned NLI model carries its own entailment and
        contradiction thresholds in <nli_dir>/answer_calibration.json, which take precedence."""
        values: dict[str, float] = {}
        for p in (path, Path(nli_dir) / MODEL_CALIBRATION if nli_dir else None):
            if p is not None and p.is_file():
                data = json.loads(p.read_text(encoding="utf-8")).get("thresholds", {})
                values.update({k: float(v) for k, v in data.items() if k in cls.__dataclass_fields__})
        return cls(**values)


_SECOND_PERSON = [("The speaker ", "You "), (" they ", " you "), (" their ", " your "), (" them", " you")]
_IRREGULAR = {"has": "have", "is": "are", "was": "were", "does": "do", "goes": "go"}
_NOT_VERBS = {"always", "perhaps", "sometimes"}


def _second_person_verb(match: re.Match) -> str:
    """'You gives' -> 'You give', 'You applies' -> 'You apply'; other words are kept."""
    verb = match.group(1)
    if verb in _IRREGULAR:
        verb = _IRREGULAR[verb]
    elif verb.endswith("ies"):
        verb = verb[:-3] + "y"
    elif re.search(r"(ss|sh|ch|x|zz)es$", verb):
        verb = verb[:-2]
    elif verb.endswith("s") and not verb.endswith("ss") and verb not in _NOT_VERBS:
        verb = verb[:-1]
    return f"You {verb}"


def to_second_person(text: str) -> str:
    """'The speaker took steps to fix it.' -> 'You took steps to fix it.' (display only)."""
    if not text.startswith("The speaker "):
        return text
    for a, b in _SECOND_PERSON:
        text = text.replace(a, b)
    return re.sub(r"^You (\w+)", _second_person_verb, text)


def normalise_question(text: str) -> str:
    return " ".join(text.lower().split()).rstrip("?. ")


def load_rubrics(path: Path = RUBRICS_PATH) -> tuple[dict[str, dict], dict[str, str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {normalise_question(q): r for q, r in data["questions"].items()}, data["star"]


def split_sentences(text: str, max_words: int = 35) -> list[str]:
    """Sentences, with very long run-on sentences cut into chunks of about max_words words."""
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", text.strip()):
        words = sent.split()
        for i in range(0, len(words), max_words):
            chunk = " ".join(words[i : i + max_words])
            if len(chunk) > 2:
                out.append(chunk)
    return out


def passages(text: str) -> list[str]:
    """Single sentences plus consecutive pairs, so a point made across two sentences is found."""
    sents = split_sentences(text)
    pairs = [f"{a} {b}" for a, b in zip(sents, sents[1:])]
    return sents + pairs or [text]


class AnswerScorer:
    def __init__(self, encoder_dir: str | Path, nli_dir: str | Path, calibration: Calibration | None = None):
        self.encoder, self.nli = load_models(encoder_dir, nli_dir)
        self.cal = calibration or Calibration.load(nli_dir=nli_dir)
        self.rubrics, self.star = load_rubrics()
        self.model_name = f"{Path(encoder_dir).name} + {Path(nli_dir).name}"

    # ---- building blocks -------------------------------------------------------------
    def relevance(self, question: str, answer: str) -> tuple[float, float]:
        """(cosine similarity, scaled 0-1 relevance)."""
        q = self.encoder.encode([question], query=True)[0]
        a = self.encoder.encode([answer])[0]
        cos = float(q @ a)
        lo, hi = self.cal.relevance_low, self.cal.relevance_high
        return cos, float(np.clip((cos - lo) / (hi - lo), 0.0, 1.0))

    def check_points(self, points: list[tuple[str, str]], answer: str, top_k: int = TOP_K) -> list[KeyPointResult]:
        """NLI check of each (text, level) point against its most similar answer passages."""
        if not points:
            return []
        psg = passages(answer)
        single = set(split_sentences(answer))
        p_emb = self.encoder.encode(psg)
        k_emb = self.encoder.encode([t for t, _ in points], query=True)
        sims = k_emb @ p_emb.T  # points x passages
        premises, hyps, owner, used = [], [], [], []
        for i, (text, _) in enumerate(points):
            cands = [psg[j] for j in np.argsort(-sims[i])[:top_k]]
            premises += cands
            hyps += [text] * len(cands)
            owner += [i] * len(cands)
            used.append(cands)
        probs = self.nli.predict(premises, hyps)
        owner_arr = np.array(owner)

        # Reverse direction only for pairs that look contradictory (cheap, few pairs).
        suspect = [n for n in range(len(premises)) if probs[n, 2] >= self.cal.contradiction]
        reverse = np.zeros(len(premises))
        if suspect:
            rev = self.nli.predict([hyps[n] for n in suspect], [premises[n] for n in suspect])
            reverse[suspect] = rev[:, 2]
        two_way = np.minimum(probs[:, 2], reverse)

        results = []
        for i, (text, level) in enumerate(points):
            rows = np.where(owner_arr == i)[0]
            ent, con = probs[rows, 0], two_way[rows]
            covered = float(ent.max()) >= self.cal.entailment
            conflict = not covered and float(con.max()) >= self.cal.contradiction
            score = con if conflict else ent
            threshold = self.cal.contradiction if conflict else self.cal.entailment
            # Quote one sentence when a single sentence is enough on its own; else the best passage.
            singles = [n for n, c in enumerate(used[i]) if c in single and score[n] >= threshold]
            best = max(singles, key=lambda n: score[n]) if singles else int(score.argmax())
            evidence = used[i][best] if (covered or conflict) else ""
            results.append(KeyPointResult(text, level, covered, round(float(ent.max()), 4),
                                          round(float(con.max()), 4), conflict, evidence, to_second_person(text)))
        return results

    def star_parts(self, answer: str) -> list[KeyPointResult]:
        """Zero-shot STAR detection. Every sentence is tested against the four STAR descriptions
        with NLI, then sentences and parts are matched one-to-one: each part gets a different sentence,
        and only one that entails it (>= threshold). So one
        sentence can never count for several parts."""
        sents = split_sentences(answer)
        names = list(self.star)
        hyps = [self.star[n] for n in names]
        probs = self.nli.predict([s for s in sents for _ in hyps], hyps * len(sents))[:, 0].reshape(len(sents), len(hyps))
        # Exact assignment: each part's top candidate sentences (or none); keep the combination with
        # the most parts matched to distinct sentences, then the highest total entailment.
        options = [[i for i in np.argsort(-probs[:, j])[:4] if probs[i, j] >= STAR_THRESHOLD] + [None]
                   for j in range(len(names))]
        best_key, match = (-1, -1.0), {}
        for combo in itertools.product(*options):
            chosen = [i for i in combo if i is not None]
            if len(chosen) != len(set(chosen)):
                continue
            key = (len(chosen), float(sum(probs[i, j] for j, i in enumerate(combo) if i is not None)))
            if key > best_key:
                best_key, match = key, {j: i for j, i in enumerate(combo) if i is not None}
        out = []
        for j, name in enumerate(names):
            i = match.get(j)
            out.append(KeyPointResult(STAR_DISPLAY[name], "star", i is not None, round(float(probs[:, j].max()), 4),
                                      0.0, False, sents[i] if i is not None else "", STAR_DISPLAY[name]))
        return out

    # ---- full score ---------------------------------------------------------------------
    def score(self, question: str, transcript: str, rubric: dict | None = None) -> AnswerScore:
        """`rubric` ({kind, core, advanced}) is used when given, for questions that are not in
        rubrics.json (for example generated ones); otherwise it is looked up by the question text.
        With `follow_up: true` in it, the STAR structure, the knowledge level and the on-topic check are
        left out: a follow-up asks for one part of a story or topic, and good short replies to one have
        about the same similarity to the question (0.34 to 0.53) as unrelated ones (up to 0.36)."""
        answer = " ".join(str(transcript or "").split())[:MAX_CHARS]
        if not answer:
            raise EmptyAnswerError("The transcript is empty: there is no answer to score.")
        question = " ".join(str(question or "").split())
        cos, rel = self.relevance(question, answer)
        on_topic = cos >= self.cal.relevance_threshold
        rubric = valid_rubric(rubric) or self.rubrics.get(normalise_question(question))
        if rubric is None:
            return AnswerScore(kind="unknown", relevance=round(rel, 3), on_topic=on_topic, model=self.model_name)

        points = [(t, "core") for t in rubric["core"]] + [(t, "advanced") for t in rubric.get("advanced", [])]
        key_points = self.check_points(points, answer)
        star = self.star_parts(answer) if rubric["kind"] == "behavioural" and not rubric.get("follow_up") else []

        core = [k for k in key_points if k.level == "core"]
        adv = [k for k in key_points if k.level == "advanced"]
        completeness = sum(k.covered for k in core) / len(core)
        # Stating most of the key points is direct evidence the answer is on topic, even when the
        # wording is far from the question's (common for personal stories).
        on_topic = on_topic or completeness >= 0.5
        depth = sum(k.covered for k in adv) / len(adv) if adv else 0.0
        correctness = 1 - sum(k.conflict for k in key_points) / len(key_points)
        level = None
        if rubric["kind"] == "technical" and not rubric.get("follow_up"):
            level = knowledge_level(completeness, depth, on_topic)
        return AnswerScore(
            kind=rubric["kind"], relevance=round(rel, 3), on_topic=None if rubric.get("follow_up") else on_topic,
            completeness=round(completeness, 3), depth=round(depth, 3), correctness=round(correctness, 3),
            knowledge_level=level, key_points=key_points, star=star, model=self.model_name,
        )


def valid_rubric(rubric: dict | None) -> dict | None:
    """A supplied rubric in the rubrics.json format, cleaned; None when it is missing or unusable."""
    if not isinstance(rubric, dict) or rubric.get("kind") not in ("technical", "behavioural"):
        return None
    clean = lambda xs: [" ".join(str(x).split())[:300] for x in (xs or []) if str(x).strip()][:8]  # noqa: E731
    core = clean(rubric.get("core"))
    if not core:
        return None
    out = {"kind": rubric["kind"], "core": core, "advanced": clean(rubric.get("advanced"))}
    if rubric.get("follow_up") is True:
        out["follow_up"] = True
    return out


def knowledge_level(completeness: float, depth: float, on_topic: bool) -> str:
    """Estimated from coverage of the reference key points (not a test of the person)."""
    if not on_topic or completeness < 0.25:
        return "limited"
    if completeness >= 0.75 and depth >= 0.5:
        return "advanced"
    if completeness >= 0.5:
        return "intermediate"
    return "basic"


@lru_cache(maxsize=2)
def _scorer(encoder_dir: str, nli_dir: str) -> AnswerScorer:
    return AnswerScorer(encoder_dir, nli_dir)


def load_scorer(encoder_dir: str | Path, nli_dir: str | Path) -> AnswerScorer:
    return _scorer(str(Path(encoder_dir).resolve()), str(Path(nli_dir).resolve()))


def score_answer(question: str, transcript: str, encoder_dir: str | Path, nli_dir: str | Path,
                 rubric: dict | None = None) -> AnswerScore:
    """Score one answer; suggestions are added from the result (ie_models.feedback)."""
    from ie_models.feedback import build_suggestions

    if not str(transcript or "").strip():  # reject before loading the models
        raise EmptyAnswerError("The transcript is empty: there is no answer to score.")
    result = load_scorer(encoder_dir, nli_dir).score(question, transcript, rubric)
    result.suggestions = build_suggestions(result)
    return result
