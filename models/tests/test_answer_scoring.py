import re
from pathlib import Path

import pytest

from ie_models.answer_scoring.scorer import (
    knowledge_level,
    load_rubrics,
    normalise_question,
    passages,
    split_sentences,
)

ROOT = Path(__file__).resolve().parents[2]
BANK = ROOT / "frontend" / "src" / "services" / "local" / "questionBank.ts"
CKPT = ROOT / "models" / "checkpoints"
HAVE_MODELS = (CKPT / "bge-base-en-v1.5" / "model.safetensors").is_file() and (
    CKPT / "nli-deberta-v3-base" / "model.safetensors").is_file()


def test_every_practice_question_has_a_rubric() -> None:
    questions = re.findall(r'[TB]\("[^"]+",\s*"([^"]+)"\)', BANK.read_text(encoding="utf-8"))
    rubrics, star = load_rubrics()
    assert len(questions) == 68  # 10 technical per role (6 roles) and 8 behavioural
    missing = [q for q in questions if normalise_question(q) not in rubrics]
    assert not missing
    assert set(star) == {"situation", "task", "action", "result"}
    for r in rubrics.values():
        assert r["kind"] in ("technical", "behavioural") and len(r["core"]) >= 3


def test_sentence_split_and_passages() -> None:
    assert split_sentences("First point. Second one! Third?") == ["First point.", "Second one!", "Third?"]
    assert len(split_sentences(" ".join(["word"] * 80))) == 3  # run-on text is chunked
    assert passages("A b. C d.") == ["A b.", "C d.", "A b. C d."]


def test_second_person_display() -> None:
    from ie_models.answer_scoring.scorer import to_second_person

    assert to_second_person("The speaker explains why they are proud of it.") == "You explain why you are proud of it."
    assert to_second_person("Indexes use extra storage space.") == "Indexes use extra storage space."


def test_model_folder_calibration_overrides_thresholds(tmp_path) -> None:
    from ie_models.answer_scoring.scorer import MODEL_CALIBRATION, Calibration

    default = Calibration.load()
    (tmp_path / MODEL_CALIBRATION).write_text('{"thresholds": {"entailment": 0.62, "contradiction": 0.8}}')
    tuned = Calibration.load(nli_dir=tmp_path)
    assert (tuned.entailment, tuned.contradiction) == (0.62, 0.8)
    assert tuned.relevance_threshold == default.relevance_threshold  # relevance comes from the encoder's calibration
    assert Calibration.load(nli_dir=tmp_path / "missing") == default


def test_knowledge_level_bands() -> None:
    assert knowledge_level(1.0, 0.6, True) == "advanced"
    assert knowledge_level(0.75, 0.2, True) == "intermediate"
    assert knowledge_level(0.3, 0.0, True) == "basic"
    assert knowledge_level(0.1, 0.0, True) == "limited"
    assert knowledge_level(1.0, 1.0, False) == "limited"


@pytest.mark.skipif(not HAVE_MODELS, reason="answer-scoring models not downloaded")
def test_scores_good_weak_and_off_topic_answers() -> None:
    from ie_models.answer_scoring import score_answer

    q = "Explain database indexing and when an index can hurt performance."
    args = (CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base")
    good = score_answer(q, "An index is a structure, usually a B-tree, that lets the database find rows without "
                           "scanning the whole table, so filtered queries are faster. But every insert or update "
                           "must also update the index, so writes are slower, and indexes use extra disk space.", *args)
    off = score_answer(q, "I enjoy hiking on weekends and I have a dog who loves the park.", *args)
    assert good.on_topic and good.completeness >= 0.75 and good.knowledge_level in ("intermediate", "advanced")
    assert not off.on_topic and off.completeness == 0 and off.knowledge_level == "limited"
    assert off.suggestions[0].startswith("Your answer may not address the question")


@pytest.mark.skipif(not HAVE_MODELS, reason="answer-scoring models not downloaded")
def test_star_parts_are_matched_one_to_one() -> None:
    from ie_models.answer_scoring import load_scorer

    s = load_scorer(CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base")
    story = ("Last year a teammate wanted to rewrite our API in a new framework, and I thought it was too risky "
             "before a release. My job was to get the release out on time. I listened to his reasons and we agreed "
             "to build a small prototype first. The prototype showed the rewrite would take three months, so we "
             "postponed it and shipped on time.")
    found = [p for p in s.star_parts(story) if p.covered]
    assert len(found) >= 3
    assert len({p.evidence for p in found}) == len(found)  # each part cites a different sentence
    vague = s.star_parts("Teamwork matters a lot to me. Good teams listen to each other and share credit.")
    assert not any(p.covered for p in vague)


def test_supplied_rubric_is_cleaned() -> None:
    from ie_models.answer_scoring.scorer import valid_rubric

    r = valid_rubric({"kind": "technical", "core": ["  A cache  stores results. ", "", "x" * 400], "advanced": None})
    assert r == {"kind": "technical", "core": ["A cache stores results.", "x" * 300], "advanced": []}
    assert valid_rubric({"kind": "other", "core": ["a"]}) is None
    assert valid_rubric({"kind": "behavioural", "core": []}) is None
    assert valid_rubric(None) is None
    follow_up = valid_rubric({"kind": "behavioural", "core": ["a"], "follow_up": True})
    assert follow_up["follow_up"] is True and "follow_up" not in r


@pytest.mark.parametrize("text, expected", [
    ("The speaker gives an example from their code.", "You give an example from your code."),
    ("The speaker applies a principle.", "You apply a principle."),
    ("The speaker discusses the trade-off.", "You discuss the trade-off."),
    ("The speaker has a clear goal.", "You have a clear goal."),
    ("The speaker took steps to fix it.", "You took steps to fix it."),
    ("Indexes speed up reads.", "Indexes speed up reads."),
])
def test_key_points_are_shown_in_the_second_person(text, expected) -> None:
    from ie_models.answer_scoring.scorer import to_second_person

    assert to_second_person(text) == expected


@pytest.mark.skipif(not HAVE_MODELS, reason="scoring models not downloaded")
def test_follow_up_is_scored_on_its_points_only() -> None:
    from ie_models.answer_scoring import score_answer

    rubric = {"kind": "behavioural", "core": ["The speaker describes the outcome."], "advanced": [], "follow_up": True}
    r = score_answer("What was the result in the end, and how could you tell?",
                     "We shipped on time and the error rate dropped by half.",
                     CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base", rubric)
    assert r.completeness == 1 and r.star == [] and r.on_topic is None and r.suggestions == []
    technical = score_answer("What else matters here?", "Nothing else.", CKPT / "bge-base-en-v1.5",
                             CKPT / "nli-deberta-v3-base", {**rubric, "kind": "technical"})
    assert technical.knowledge_level is None and not any("directly" in s for s in technical.suggestions)


@pytest.mark.skipif(not HAVE_MODELS, reason="models not downloaded")
def test_explanation_points_at_the_words_that_matter() -> None:
    from ie_models.answer_scoring.explain import explain_decision

    nli = CKPT / "nli-deberta-v3-base-scientsbank"
    nli = nli if (nli / "model.safetensors").is_file() else CKPT / "nli-deberta-v3-base"
    passage = "An index is a structure, usually a B-tree, that lets the database find rows quickly."
    r = explain_decision(passage, "Indexes are often implemented as B-trees.", False, nli)
    assert [w.text for w in r.words] == passage.split()
    assert r.decision == "entailment" and max(abs(w.weight) for w in r.words) == 1.0
    assert "B-tree," in [w.text for w in sorted(r.words, key=lambda w: -w.weight)[:2]]
    with pytest.raises(ValueError):
        explain_decision(" ", "Indexes are often implemented as B-trees.", False, nli)
