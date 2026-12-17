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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import re  # load regular expressions, to search for text patterns
from dataclasses import dataclass  # load dataclass from tools to make simple data classes
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

from .scorer import load_scorer, normalise_question, split_sentences  # load load_scorer, normalise_question, split_sentences from our own "scorer" file

MAX_PROFILE_CHARS = 20_000  # longest CV (Curriculum Vitae) text to use
MAX_PIECES = 300  # use at most this many pieces
MIN_WORDS = 3  # a piece needs at least this many words
TOP_PIECES = 2  # use the best two pieces for the score
# Below this similarity a question is still ranked, but no CV line is quoted as the reason for it.
# Chosen on example CVs and job adverts (see models/tests/test_question_matcher.py and docs/MODELS.md).
EVIDENCE_THRESHOLD = 0.58  # from this closeness on, show the CV line as the reason


class EmptyProfileError(ValueError):  # our own error type: empty profile error
    """The CV or job description has no usable text."""


@dataclass(frozen=True)  # make a simple data class that cannot be changed later
class CandidateQuestion:  # one question that could be asked
    id: str  # its id
    text: str  # its text
    topic: str = ""  # its subject


@dataclass(frozen=True)  # make a simple data class that cannot be changed later
class QuestionMatch:  # the result for one question
    id: str  # the question's id
    similarity: float  # mean cosine similarity of the best-matching profile pieces
    evidence: str  # the profile piece that matches best ("" when below EVIDENCE_THRESHOLD)


def profile_pieces(text: str) -> list[str]:  # split the CV into short pieces
    """Lines of the profile, long lines split into sentences, bullets removed. Very short lines (a skill
    per line such as "Python", or headings) are joined into one piece instead of being lost."""
    text = str(text or "")[:MAX_PROFILE_CHARS]  # cut the text to the limit
    pieces: list[str] = []  # the good pieces
    short: list[str] = []  # the pieces that are too short
    for line in re.split(r"[\r\n]+", text):  # go through the lines
        line = re.sub(r"^\s*[-*•●▪>]+\s*", "", line).strip()  # remove the bullet sign
        if not line:  # is the line empty?
            continue  # skip to the next one
        for sent in split_sentences(line, max_words=40):  # split long lines into sentences
            target = pieces if len(sent.split()) >= MIN_WORDS else short  # long enough, or too short?
            if sent not in target:  # is it new?
                target.append(sent)  # keep it
    joined = ", ".join(short)  # join the short pieces
    if len(joined.split()) >= MIN_WORDS:  # are they long enough together?
        pieces.append(joined)  # use them as one piece
    return pieces[:MAX_PIECES]  # give back at most the limit


def question_document(q: CandidateQuestion, rubrics: dict[str, dict]) -> str:  # the text that stands for a question
    rubric = rubrics.get(normalise_question(q.text), {})  # look up its key points
    points = " ".join(rubric.get("core", []) + rubric.get("advanced", []))  # join main and extra points
    return " ".join(p for p in (f"{q.topic}." if q.topic else "", q.text, points) if p)  # join subject, question and points


_doc_cache: dict[tuple[int, str], np.ndarray] = {}  # remembers the number lists of the questions


def _embed_documents(encoder, docs: list[str]) -> np.ndarray:  # get the number lists of the questions
    """Question documents never change, so each is embedded once per loaded encoder."""
    missing = [d for d in dict.fromkeys(docs) if (id(encoder), d) not in _doc_cache]  # the ones not calculated yet
    if missing:  # are there any?
        for d, e in zip(missing, encoder.encode(missing)):  # calculate them
            _doc_cache[(id(encoder), d)] = e  # remember them
    return np.stack([_doc_cache[(id(encoder), d)] for d in docs])  # give back all as one table


def rank_questions(profile: str, questions: list[CandidateQuestion], encoder, rubrics: dict[str, dict]) -> list[QuestionMatch]:  # sort the questions by fit
    """Questions sorted from best to worst match with the profile."""
    pieces = profile_pieces(profile)  # split the CV
    if not pieces:  # is there no usable text?
        raise EmptyProfileError("The CV or job description has no usable text (lines of at least three words).")  # stop with this error: empty profile
    if not questions:  # are there no questions?
        return []  # give back an empty list
    p_emb = encoder.encode(pieces, query=True)  # number lists of the CV pieces
    q_emb = _embed_documents(encoder, [question_document(q, rubrics) for q in questions])  # number lists of the questions
    sims = q_emb @ p_emb.T  # questions x pieces
    k = min(TOP_PIECES, len(pieces))  # use two pieces, or fewer if there are not enough
    out = []  # collects the results
    for i, q in enumerate(questions):  # go through the questions
        order = np.argsort(-sims[i])  # the CV pieces from best to worst
        score = float(sims[i, order[:k]].mean())  # the average of the best pieces
        best = float(sims[i, order[0]])  # the closeness of the very best piece
        out.append(QuestionMatch(q.id, round(score, 4), pieces[order[0]] if best >= EVIDENCE_THRESHOLD else ""))  # keep the score, and the line if it is close enough
    return sorted(out, key=lambda m: -m.similarity)  # best question first


def match_questions(profile: str, questions: list[CandidateQuestion], encoder_dir: str | Path, nli_dir: str | Path) -> list[QuestionMatch]:  # do the whole matching
    """Rank questions for a profile, with the encoder already loaded for answer scoring."""
    if not profile_pieces(profile):  # reject before loading the models
        raise EmptyProfileError("The CV or job description has no usable text (lines of at least three words).")  # stop with this error: empty profile
    scorer = load_scorer(encoder_dir, nli_dir)  # get the loaded models
    return rank_questions(profile, questions, scorer.encoder, scorer.rubrics)  # rank the questions
