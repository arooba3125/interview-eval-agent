from ie_models.common.types import AnswerScore, KeyPointResult  # load AnswerScore, KeyPointResult from our own "types" file
from ie_models.feedback import build_suggestions  # load build_suggestions from our own "feedback" file


def kp(text, level="core", covered=False, conflict=False, evidence=""):  # make a key point result
    return KeyPointResult(text, level, covered, 0.9 if covered else 0.1, 0.9 if conflict else 0.0, conflict, evidence)  # with suitable chances


def test_missing_core_points_and_conflicts_become_suggestions() -> None:  # test: missing core points and conflicts become suggestions
    score = AnswerScore(kind="technical", relevance=0.8, on_topic=True, completeness=0.5,  # an example score
                        key_points=[kp("A covered point.", covered=True), kp("A missing point."),  # one covered and one missing point
                                    kp("A fact.", conflict=True, evidence="The opposite claim.")])  # and one conflict
    tips = build_suggestions(score)  # make the tips
    assert tips[0] == "Double-check “The opposite claim”. It may conflict with: A fact."  # check that the result is as expected
    assert "Consider covering: A missing point." in tips  # check that "Consider covering: A missing point." in tips
    assert not any("A covered point" in t for t in tips)  # check that not any("A covered point" in t for t in tips)


def test_off_topic_and_star_tips() -> None:  # test: off topic and star tips
    star = [kp("s", "star", True), kp("t", "star", True), kp("a", "star", True), kp("r", "star", False)]  # a story without a result
    score = AnswerScore(kind="behavioural", relevance=0.1, on_topic=False, key_points=[], star=star)  # an answer that is off topic
    tips = build_suggestions(score)  # make the tips
    assert tips[0].startswith("Your answer may not address the question")  # check that tips[0].startswith("Your answer may not address the question")
    assert any(t.startswith("Finish with the result") for t in tips)  # check that any(t.startswith("Finish with the result") for t in tips)
