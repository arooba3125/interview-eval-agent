"""Turns an answer-content score into a few specific, actionable suggestions."""
from ie_models.common.types import AnswerScore

STAR_TIPS = {
    "situation": "Set the scene briefly: where you were and what was happening.",
    "task": "Say what your goal or responsibility was.",
    "action": "Describe the specific steps you took yourself.",
    "result": "Finish with the result, ideally with a number or concrete outcome.",
}
STAR_ORDER = ("situation", "task", "action", "result")


def build_suggestions(score: AnswerScore, limit: int = 4) -> list[str]:
    tips: list[str] = []
    if score.on_topic is False:  # None: not checked (follow-up questions)
        tips.append("Your answer may not address the question directly. Open with a one-sentence answer to it.")
    seen: set[str] = set()
    for kp in score.key_points:
        if kp.conflict and kp.evidence not in seen:
            seen.add(kp.evidence)
            quote = kp.evidence.rstrip(".")
            tips.append(f"Double-check “{quote}”. It may conflict with: {kp.display or kp.text}")
    if score.star:
        for name, kp in zip(STAR_ORDER, score.star):
            if not kp.covered:
                tips.append(STAR_TIPS[name])
    missing_core = [kp.display or kp.text for kp in score.key_points
                    if kp.level == "core" and not kp.covered and not kp.conflict]
    for text in missing_core[:2]:
        tips.append(f"Consider covering: {text}")
    if score.completeness is not None and score.completeness >= 0.75:
        missing_adv = [kp.display or kp.text for kp in score.key_points if kp.level == "advanced" and not kp.covered]
        if missing_adv:
            tips.append(f"To show more depth, you could add: {missing_adv[0]}")
    return tips[:limit]
