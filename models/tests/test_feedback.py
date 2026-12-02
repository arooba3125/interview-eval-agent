from ie_models.common.types import AnswerScore, KeyPointResult
from ie_models.feedback import build_suggestions


def kp(text, level="core", covered=False, conflict=False, evidence=""):
    return KeyPointResult(text, level, covered, 0.9 if covered else 0.1, 0.9 if conflict else 0.0, conflict, evidence)


def test_missing_core_points_and_conflicts_become_suggestions() -> None:
    score = AnswerScore(kind="technical", relevance=0.8, on_topic=True, completeness=0.5,
                        key_points=[kp("A covered point.", covered=True), kp("A missing point."),
                                    kp("A fact.", conflict=True, evidence="The opposite claim.")])
    tips = build_suggestions(score)
    assert tips[0] == "Double-check “The opposite claim”. It may conflict with: A fact."
    assert "Consider covering: A missing point." in tips
    assert not any("A covered point" in t for t in tips)


def test_off_topic_and_star_tips() -> None:
    star = [kp("s", "star", True), kp("t", "star", True), kp("a", "star", True), kp("r", "star", False)]
    score = AnswerScore(kind="behavioural", relevance=0.1, on_topic=False, key_points=[], star=star)
    tips = build_suggestions(score)
    assert tips[0].startswith("Your answer may not address the question")
    assert any(t.startswith("Finish with the result") for t in tips)
