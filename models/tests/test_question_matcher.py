import numpy as np  # load NumPy, for fast maths on lists of numbers
import pytest  # load pytest, the testing tool

from ie_models.answer_scoring.question_matcher import (  # load these names from our own "question_matcher" file
    EVIDENCE_THRESHOLD,  # the evidence threshold part
    CandidateQuestion,  # the candidate question part
    EmptyProfileError,  # the empty profile error part
    profile_pieces,  # the profile pieces part
    question_document,  # the question document part
    rank_questions,  # the rank questions part
)  # end of this part
from ie_models.answer_scoring.scorer import load_rubrics  # load load_rubrics from our own "scorer" file

from test_answer_scoring import CKPT, HAVE_MODELS  # load CKPT, HAVE_MODELS from test_answer_scoring


class BagOfWordsEncoder:  # a simple stand-in for the real model
    """Stand-in for the sentence encoder: unit vectors of word counts over a small vocabulary."""

    VOCAB = ["index", "database", "query", "react", "render", "component", "test", "team"]  # the words it knows

    def encode(self, texts, query=False):  # turn texts into numbers
        rows = []  # collects the results
        for t in texts:  # go through the texts
            words = t.lower().replace(".", " ").replace(",", " ").split()  # split into words
            v = np.array([sum(w.startswith(k) for w in words) for k in self.VOCAB], dtype=float) + 1e-3  # count the known words
            rows.append(v / np.linalg.norm(v))  # scale to length 1
        return np.array(rows)  # give back a table


def test_profile_pieces_drop_bullets_headings_and_duplicates() -> None:  # test: profile pieces drop bullets headings and duplicates
    text = "Jane Doe\n\n- Built REST APIs with FastAPI.\n• Built REST APIs with FastAPI.\nSkills\nLed a team of four. Shipped weekly."  # a messy example CV (Curriculum Vitae)
    assert profile_pieces(text) == ["Built REST APIs with FastAPI.", "Led a team of four.", "Jane Doe, Skills, Shipped weekly."]  # check that profile_pieces(text) equals ["Built REST APIs with FastAPI."
    assert profile_pieces("CV\n2021\n") == []  # check that profile_pieces("CV\n2021\n") equals []
    assert profile_pieces("Skills\nPython\nSQL\nDocker") == ["Skills, Python, SQL, Docker"]  # check that profile_pieces("Skills\nPython\nSQL\nDocker") equals ["Skills


def test_question_document_adds_key_points() -> None:  # test: question document adds key points
    rubrics, _ = load_rubrics()  # read the key points
    q = CandidateQuestion("1", "Explain database indexing and when an index can hurt performance.", "Databases")  # an example question
    doc = question_document(q, rubrics)  # make its full text
    assert doc.startswith("Databases. Explain database indexing") and len(doc) > len(q.text) + 100  # check that the result is as expected
    assert question_document(CandidateQuestion("2", "Unknown question?"), rubrics) == "Unknown question?"  # check that question_document(CandidateQuestion("2"


def test_rank_orders_by_similarity_and_quotes_evidence() -> None:  # test: rank orders by similarity and quotes evidence
    qs = [CandidateQuestion("react", "Why does a React component render twice?"),  # a React question
          CandidateQuestion("db", "When does a database index speed up a query?")]  # a database question
    profile = "Tuned database indexes so each query ran faster.\nWrote unit tests for the team."  # a CV about databases
    ranked = rank_questions(profile, qs, BagOfWordsEncoder(), {})  # rank the questions
    assert [m.id for m in ranked] == ["db", "react"]  # check that [m.id for m in ranked] equals ["db"
    assert ranked[0].evidence == "Tuned database indexes so each query ran faster."  # check that the result is as expected
    assert ranked[1].evidence == ""  # nothing in the profile is about React
    with pytest.raises(EmptyProfileError):  # this must fail with the named error
        rank_questions("CV\n2024", qs, BagOfWordsEncoder(), {})  # a CV without usable text


@pytest.mark.skipif(not HAVE_MODELS, reason="answer scoring models not downloaded")  # skip this test when the model files are missing
def test_real_encoder_matches_cv_lines_to_questions() -> None:  # test: real encoder matches cv lines to questions
    from ie_models.answer_scoring import match_questions  # load match_questions from our own "answer_scoring" file

    rubrics, _ = load_rubrics()  # read the key points
    qs = [CandidateQuestion(str(i), q) for i, q in enumerate(rubrics)]  # all questions
    texts = list(rubrics)  # their texts
    cv = ("Backend engineer.\n- Designed idempotent payment endpoints so retries never charged a customer twice.\n"  # a CV about payments
          "- Added retries, timeouts and circuit breakers around a slow third-party service.")  # and slow services
    ranked = match_questions(cv, qs, CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base")  # rank with the real model
    top = [texts[int(m.id)] for m in ranked[:4]]  # the best four
    assert any("double-charging" in t for t in top)  # check that any("double-charging" in t for t in top)
    assert any("dependency is slow" in t for t in top)  # check that any("dependency is slow" in t for t in top)
    assert ranked[0].evidence and ranked[0].similarity > ranked[-1].similarity  # check that ranked[0].evidence and ranked[0].similarity > ranked[-1].similarity
    assert all(m.evidence == "" for m in ranked if m.similarity < EVIDENCE_THRESHOLD - 0.2)  # check that the result is as expected
