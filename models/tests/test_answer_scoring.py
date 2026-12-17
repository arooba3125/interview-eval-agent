import re  # load regular expressions, to search for text patterns
from pathlib import Path  # load Path from file path tools

import pytest  # load pytest, the testing tool

from ie_models.answer_scoring.scorer import (  # load these names from our own "scorer" file
    knowledge_level,  # the knowledge level part
    load_rubrics,  # the load rubrics part
    normalise_question,  # the normalise question part
    passages,  # the passages part
    split_sentences,  # the split sentences part
)  # end of this part

ROOT = Path(__file__).resolve().parents[2]  # the main project folder
BANK = ROOT / "frontend" / "src" / "services" / "local" / "questionBank.ts"  # the question list of the website
CKPT = ROOT / "models" / "checkpoints"  # the folder with the models
HAVE_MODELS = (CKPT / "bge-base-en-v1.5" / "model.safetensors").is_file() and (  # is the sentence model there?
    CKPT / "nli-deberta-v3-base" / "model.safetensors").is_file()  # and the comparison model?


def test_every_practice_question_has_a_rubric() -> None:  # test: every practice question has a rubric
    questions = re.findall(r'[TB]\("[^"]+",\s*"([^"]+)"\)', BANK.read_text(encoding="utf-8"))  # read all questions from the website file
    rubrics, star = load_rubrics()  # read all key points
    assert len(questions) == 68  # 10 technical per role (6 roles) and 8 behavioural
    missing = [q for q in questions if normalise_question(q) not in rubrics]  # questions without key points
    assert not missing  # check that not missing
    assert set(star) == {"situation", "task", "action", "result"}  # check that set(star) equals {"situation"
    for r in rubrics.values():  # go through all key points
        assert r["kind"] in ("technical", "behavioural") and len(r["core"]) >= 3  # check that r["kind"] in ("technical"


def test_sentence_split_and_passages() -> None:  # test: sentence split and passages
    assert split_sentences("First point. Second one! Third?") == ["First point.", "Second one!", "Third?"]  # check that the result is as expected
    assert len(split_sentences(" ".join(["word"] * 80))) == 3  # run-on text is chunked
    assert passages("A b. C d.") == ["A b.", "C d.", "A b. C d."]  # check that passages("A b. C d.") equals ["A b."


def test_second_person_display() -> None:  # test: second person display
    from ie_models.answer_scoring.scorer import to_second_person  # load to_second_person from our own "scorer" file

    assert to_second_person("The speaker explains why they are proud of it.") == "You explain why you are proud of it."  # check that the result is as expected
    assert to_second_person("Indexes use extra storage space.") == "Indexes use extra storage space."  # check that the result is as expected


def test_model_folder_calibration_overrides_thresholds(tmp_path) -> None:  # test: model folder calibration overrides thresholds
    from ie_models.answer_scoring.scorer import MODEL_CALIBRATION, Calibration  # load MODEL_CALIBRATION, Calibration from our own "scorer" file

    default = Calibration.load()  # the normal cut-off values
    (tmp_path / MODEL_CALIBRATION).write_text('{"thresholds": {"entailment": 0.62, "contradiction": 0.8}}')  # write own values for a model
    tuned = Calibration.load(nli_dir=tmp_path)  # read them
    assert (tuned.entailment, tuned.contradiction) == (0.62, 0.8)  # check that (tuned.entailment
    assert tuned.relevance_threshold == default.relevance_threshold  # relevance comes from the encoder's calibration
    assert Calibration.load(nli_dir=tmp_path / "missing") == default  # check that Calibration.load(nli_dir=tmp_path / "missing") equals default


def test_knowledge_level_bands() -> None:  # test: knowledge level bands
    assert knowledge_level(1.0, 0.6, True) == "advanced"  # check that knowledge_level(1.0
    assert knowledge_level(0.75, 0.2, True) == "intermediate"  # check that knowledge_level(0.75
    assert knowledge_level(0.3, 0.0, True) == "basic"  # check that knowledge_level(0.3
    assert knowledge_level(0.1, 0.0, True) == "limited"  # check that knowledge_level(0.1
    assert knowledge_level(1.0, 1.0, False) == "limited"  # check that knowledge_level(1.0


@pytest.mark.skipif(not HAVE_MODELS, reason="answer-scoring models not downloaded")  # skip this test when the model files are missing
def test_scores_good_weak_and_off_topic_answers() -> None:  # test: scores good weak and off topic answers
    from ie_models.answer_scoring import score_answer  # load score_answer from our own "answer_scoring" file

    q = "Explain database indexing and when an index can hurt performance."  # an example question
    args = (CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base")  # the two model folders
    good = score_answer(q, "An index is a structure, usually a B-tree, that lets the database find rows without "  # score a good answer
                           "scanning the whole table, so filtered queries are faster. But every insert or update "  # the middle of the answer
                           "must also update the index, so writes are slower, and indexes use extra disk space.", *args)  # the end of the answer
    off = score_answer(q, "I enjoy hiking on weekends and I have a dog who loves the park.", *args)  # score an answer about something else
    assert good.on_topic and good.completeness >= 0.75 and good.knowledge_level in ("intermediate", "advanced")  # check that the result is as expected
    assert not off.on_topic and off.completeness == 0 and off.knowledge_level == "limited"  # check that the result is as expected
    assert off.suggestions[0].startswith("Your answer may not address the question")  # check that the result is as expected


@pytest.mark.skipif(not HAVE_MODELS, reason="answer-scoring models not downloaded")  # skip this test when the model files are missing
def test_star_parts_are_matched_one_to_one() -> None:  # test: star parts are matched one to one
    from ie_models.answer_scoring import load_scorer  # load load_scorer from our own "answer_scoring" file

    s = load_scorer(CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base")  # load the scorer
    story = ("Last year a teammate wanted to rewrite our API in a new framework, and I thought it was too risky "  # a good story: the situation
             "before a release. My job was to get the release out on time. I listened to his reasons and we agreed "  # the task and the start of the action
             "to build a small prototype first. The prototype showed the rewrite would take three months, so we "  # the action and the result
             "postponed it and shipped on time.")  # the end of the story
    found = [p for p in s.star_parts(story) if p.covered]  # the parts that were found
    assert len(found) >= 3  # check that len(found) is at least 3
    assert len({p.evidence for p in found}) == len(found)  # each part cites a different sentence
    vague = s.star_parts("Teamwork matters a lot to me. Good teams listen to each other and share credit.")  # a vague answer without a story
    assert not any(p.covered for p in vague)  # check that not any(p.covered for p in vague)


def test_supplied_rubric_is_cleaned() -> None:  # test: supplied rubric is cleaned
    from ie_models.answer_scoring.scorer import valid_rubric  # load valid_rubric from our own "scorer" file

    r = valid_rubric({"kind": "technical", "core": ["  A cache  stores results. ", "", "x" * 400], "advanced": None})  # clean a messy list of key points
    assert r == {"kind": "technical", "core": ["A cache stores results.", "x" * 300], "advanced": []}  # check that r equals {"kind": "technical"
    assert valid_rubric({"kind": "other", "core": ["a"]}) is None  # check that valid_rubric({"kind": "other"
    assert valid_rubric({"kind": "behavioural", "core": []}) is None  # check that valid_rubric({"kind": "behavioural"
    assert valid_rubric(None) is None  # check that valid_rubric(None) is empty
    follow_up = valid_rubric({"kind": "behavioural", "core": ["a"], "follow_up": True})  # key points of a follow-up question
    assert follow_up["follow_up"] is True and "follow_up" not in r  # check that follow_up["follow_up"] is True and "follow_up" is not in r


@pytest.mark.parametrize("text, expected", [  # repeat the test with each of these inputs
    ("The speaker gives an example from their code.", "You give an example from your code."),  # example: gives becomes give
    ("The speaker applies a principle.", "You apply a principle."),  # example: applies becomes apply
    ("The speaker discusses the trade-off.", "You discuss the trade-off."),  # example: discusses becomes discuss
    ("The speaker has a clear goal.", "You have a clear goal."),  # example: has becomes have
    ("The speaker took steps to fix it.", "You took steps to fix it."),  # example: the past stays the same
    ("Indexes speed up reads.", "Indexes speed up reads."),  # example: normal sentences stay the same
])  # end of the pytest.mark.parametrize settings
def test_key_points_are_shown_in_the_second_person(text, expected) -> None:  # test: key points are shown in the second person
    from ie_models.answer_scoring.scorer import to_second_person  # load to_second_person from our own "scorer" file

    assert to_second_person(text) == expected  # check that to_second_person(text) equals expected


@pytest.mark.skipif(not HAVE_MODELS, reason="scoring models not downloaded")  # skip this test when the model files are missing
def test_follow_up_is_scored_on_its_points_only() -> None:  # test: follow up is scored on its points only
    from ie_models.answer_scoring import score_answer  # load score_answer from our own "answer_scoring" file

    rubric = {"kind": "behavioural", "core": ["The speaker describes the outcome."], "advanced": [], "follow_up": True}  # key points for a follow-up
    r = score_answer("What was the result in the end, and how could you tell?",  # score a follow-up answer
                     "We shipped on time and the error rate dropped by half.",  # the answer
                     CKPT / "bge-base-en-v1.5", CKPT / "nli-deberta-v3-base", rubric)  # with the two models and the key points
    assert r.completeness == 1 and r.star == [] and r.on_topic is None and r.suggestions == []  # check that the result is as expected
    technical = score_answer("What else matters here?", "Nothing else.", CKPT / "bge-base-en-v1.5",  # score a technical follow-up
                             CKPT / "nli-deberta-v3-base", {**rubric, "kind": "technical"})  # with the same key points
    assert technical.knowledge_level is None and not any("directly" in s for s in technical.suggestions)  # check that the result is as expected


@pytest.mark.skipif(not HAVE_MODELS, reason="models not downloaded")  # skip this test when the model files are missing
def test_explanation_points_at_the_words_that_matter() -> None:  # test: explanation points at the words that matter
    from ie_models.answer_scoring.explain import explain_decision  # load explain_decision from our own "explain" file

    nli = CKPT / "nli-deberta-v3-base-scientsbank"  # our fine-tuned model
    nli = nli if (nli / "model.safetensors").is_file() else CKPT / "nli-deberta-v3-base"  # or the original one if ours is missing
    passage = "An index is a structure, usually a B-tree, that lets the database find rows quickly."  # an example sentence
    r = explain_decision(passage, "Indexes are often implemented as B-trees.", False, nli)  # explain why the point was covered
    assert [w.text for w in r.words] == passage.split()  # check that [w.text for w in r.words] equals passage.split()
    assert r.decision == "entailment" and max(abs(w.weight) for w in r.words) == 1.0  # check that the result is as expected
    assert "B-tree," in [w.text for w in sorted(r.words, key=lambda w: -w.weight)[:2]]  # check that "B-tree," in [w.text for w in sorted(r.words
    with pytest.raises(ValueError):  # this must fail with the named error
        explain_decision(" ", "Indexes are often implemented as B-trees.", False, nli)  # an empty text must fail
