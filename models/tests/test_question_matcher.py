import numpy as np
import pytest

from ie_models.answer_scoring.question_matcher import (
    EVIDENCE_THRESHOLD,
    CandidateQuestion,
    EmptyProfileError,
    profile_pieces,
    question_document,
    rank_questions,
)
from ie_models.answer_scoring.scorer import load_rubrics

from test_answer_scoring import CKPT, HAVE_MODELS


class BagOfWordsEncoder:
    """Stand-in for the sentence encoder: unit vectors of word counts over a small vocabulary."""

    VOCAB = ["index", "database", "query", "react", "render", "component", "test", "team"]

    def encode(self, texts, query=False):
        rows = []
        for t in texts:
            words = t.lower().replace(".", " ").replace(",", " ").split()
            v = np.array([sum(w.startswith(k) for w in words) for k in self.VOCAB], dtype=float) + 1e-3
            rows.append(v / np.linalg.norm(v))
        return np.array(rows)


def test_profile_pieces_drop_bullets_headings_and_duplicates() -> None:
    text = "Jane Doe\n\n- Built REST APIs with FastAPI.\n• Built REST APIs with FastAPI.\nSkills\nLed a team of four. Shipped weekly."
    assert profile_pieces(text) == ["Built REST APIs with FastAPI.", "Led a team of four.", "Jane Doe, Skills, Shipped weekly."]
    assert profile_pieces("CV\n2021\n") == []
    assert profile_pieces("Skills\nPython\nSQL\nDocker") == ["Skills, Python, SQL, Docker"]


def test_question_document_adds_key_points() -> None:
    rubrics, _ = load_rubrics()
    q = CandidateQuestion("1", "Explain database indexing and when an index can hurt performance.", "Databases")
    doc = question_document(q, rubrics)
    assert doc.startswith("Databases. Explain database indexing") and len(doc) > len(q.text) + 100
    assert question_document(CandidateQuestion("2", "Unknown question?"), rubrics) == "Unknown question?"


def test_rank_orders_by_similarity_and_quotes_evidence() -> None:
    qs = [CandidateQuestion("react", "Why does a React component render twice?"),
          CandidateQuestion("db", "When does a database index speed up a query?")]
    profile = "Tuned database indexes so each query ran faster.\nWrote unit tests for the team."
    ranked = rank_questions(profile, qs, BagOfWordsEncoder(), {})
    assert [m.id for m in ranked] == ["db", "react"]
    assert ranked[0].evidence == "Tuned database indexes so each query ran faster."
    assert ranked[1].evidence == ""  # nothing in the profile is about React
    with pytest.raises(EmptyProfileError):
        rank_questions("CV\n2024", qs, BagOfWordsEncoder(), {})


@pytest.mark.skipif(not HAVE_MODELS, reason="answer scoring models not downloaded")
def test_real_encoder_matches_cv_lines_to_questions() -> None:
    from ie_models.answer_scoring import match_questions

    rubrics, _ = load_rubrics()
    qs = [CandidateQuestion(str(i), q) for i, q in enumerate(rubrics)]
    texts = list(rubrics)
    cv = ("Backend engineer.\n- Designed idempotent payment endpoints so retries never charged a customer twice.\n"
          "- Added retries, timeouts and circuit breakers around a slow third-party service.")
    ranked = match_questions(cv, qs, CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base")
    top = [texts[int(m.id)] for m in ranked[:4]]
    assert any("double-charging" in t for t in top)
    assert any("dependency is slow" in t for t in top)
    assert ranked[0].evidence and ranked[0].similarity > ranked[-1].similarity
    assert all(m.evidence == "" for m in ranked if m.similarity < EVIDENCE_THRESHOLD - 0.2)
