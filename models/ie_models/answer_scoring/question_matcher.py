"""Choose practice questions that fit a candidate's CV or a job description (inference only).

Semantic retrieval with the same bi-encoder that answer scoring uses (BAAI/bge-base-en-v1.5), so no
extra model is needed:

1. The profile text (CV or job advert) is split into short pieces: lines, and long lines into
   sentences. Pieces of fewer than three words (headings, dates) are dropped.
2. Each candidate question becomes a document: its topic, the question and the key points from
   rubrics.json. The key points name the concepts a good answer covers (for example "index",
   "B-tree", "query plan"), which gives the question far more to match on than its wording alone.
3. Every piece is embedded as a query and every question document as a passage. A question's
   similarity is the mean of its two best-matching pieces, so one stray line cannot decide it.
   The best piece is returned as the reason the question was chosen.

The text is processed in memory and never stored. Similarities rank questions; they say nothing
about the candidate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .scorer import load_scorer, normalise_question, split_sentences

MAX_PROFILE_CHARS = 20_000
MAX_PIECES = 300
MIN_WORDS = 3
TOP_PIECES = 2
# Below this similarity a question is still ranked, but no CV line is quoted as the reason for it.
# Chosen on example CVs and job adverts (see models/tests/test_question_matcher.py and docs/MODELS.md).
EVIDENCE_THRESHOLD = 0.58


class EmptyProfileError(ValueError):
    """The CV or job description has no usable text."""


@dataclass(frozen=True)
class CandidateQuestion:
    id: str
    text: str
    topic: str = ""


@dataclass(frozen=True)
class QuestionMatch:
    id: str
    similarity: float  # mean cosine similarity of the best-matching profile pieces
    evidence: str  # the profile piece that matches best ("" when below EVIDENCE_THRESHOLD)


def profile_pieces(text: str) -> list[str]:
    """Lines of the profile, long lines split into sentences, bullets removed. Very short lines (a skill
    per line such as "Python", or headings) are joined into one piece instead of being lost."""
    text = str(text or "")[:MAX_PROFILE_CHARS]
    pieces: list[str] = []
    short: list[str] = []
    for line in re.split(r"[\r\n]+", text):
        line = re.sub(r"^\s*[-*•●▪>]+\s*", "", line).strip()
        if not line:
            continue
        for sent in split_sentences(line, max_words=40):
            target = pieces if len(sent.split()) >= MIN_WORDS else short
            if sent not in target:
                target.append(sent)
    joined = ", ".join(short)
    if len(joined.split()) >= MIN_WORDS:
        pieces.append(joined)
    return pieces[:MAX_PIECES]


def question_document(q: CandidateQuestion, rubrics: dict[str, dict]) -> str:
    rubric = rubrics.get(normalise_question(q.text), {})
    points = " ".join(rubric.get("core", []) + rubric.get("advanced", []))
    return " ".join(p for p in (f"{q.topic}." if q.topic else "", q.text, points) if p)


_doc_cache: dict[tuple[int, str], np.ndarray] = {}


def _embed_documents(encoder, docs: list[str]) -> np.ndarray:
    """Question documents never change, so each is embedded once per loaded encoder."""
    missing = [d for d in dict.fromkeys(docs) if (id(encoder), d) not in _doc_cache]
    if missing:
        for d, e in zip(missing, encoder.encode(missing)):
            _doc_cache[(id(encoder), d)] = e
    return np.stack([_doc_cache[(id(encoder), d)] for d in docs])


def rank_questions(profile: str, questions: list[CandidateQuestion], encoder, rubrics: dict[str, dict]) -> list[QuestionMatch]:
    """Questions sorted from best to worst match with the profile."""
    pieces = profile_pieces(profile)
    if not pieces:
        raise EmptyProfileError("The CV or job description has no usable text (lines of at least three words).")
    if not questions:
        return []
    p_emb = encoder.encode(pieces, query=True)
    q_emb = _embed_documents(encoder, [question_document(q, rubrics) for q in questions])
    sims = q_emb @ p_emb.T  # questions x pieces
    k = min(TOP_PIECES, len(pieces))
    out = []
    for i, q in enumerate(questions):
        order = np.argsort(-sims[i])
        score = float(sims[i, order[:k]].mean())
        best = float(sims[i, order[0]])
        out.append(QuestionMatch(q.id, round(score, 4), pieces[order[0]] if best >= EVIDENCE_THRESHOLD else ""))
    return sorted(out, key=lambda m: -m.similarity)


def match_questions(profile: str, questions: list[CandidateQuestion], encoder_dir: str | Path, nli_dir: str | Path) -> list[QuestionMatch]:
    """Rank questions for a profile, with the encoder already loaded for answer scoring."""
    if not profile_pieces(profile):  # reject before loading the models
        raise EmptyProfileError("The CV or job description has no usable text (lines of at least three words).")
    scorer = load_scorer(encoder_dir, nli_dir)
    return rank_questions(profile, questions, scorer.encoder, scorer.rubrics)
