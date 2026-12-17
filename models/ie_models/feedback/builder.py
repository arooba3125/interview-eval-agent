"""Turns an answer-content score into a few specific, actionable suggestions."""
from ie_models.common.types import AnswerScore  # load AnswerScore from our own "types" file

STAR_TIPS = {  # one tip for each missing STAR part
    "situation": "Set the scene briefly: where you were and what was happening.",  # tip for a missing Situation
    "task": "Say what your goal or responsibility was.",  # tip for a missing Task
    "action": "Describe the specific steps you took yourself.",  # tip for a missing Action
    "result": "Finish with the result, ideally with a number or concrete outcome.",  # tip for a missing Result
}  # end of STAR_TIPS
STAR_ORDER = ("situation", "task", "action", "result")  # the order of the four parts


def build_suggestions(score: AnswerScore, limit: int = 4) -> list[str]:  # make at most 4 tips from a score
    tips: list[str] = []  # collects the tips
    if score.on_topic is False:  # None: not checked (follow-up questions)
        tips.append("Your answer may not address the question directly. Open with a one-sentence answer to it.")  # tip: answer the question first
    seen: set[str] = set()  # the quotes already used
    for kp in score.key_points:  # go through the key points
        if kp.conflict and kp.evidence not in seen:  # a conflict with a new quote?
            seen.add(kp.evidence)  # remember the quote
            quote = kp.evidence.rstrip(".")  # the quote without the end mark
            tips.append(f"Double-check “{quote}”. It may conflict with: {kp.display or kp.text}")  # tip: check this statement
    if score.star:  # are there STAR results?
        for name, kp in zip(STAR_ORDER, score.star):  # go through the four parts
            if not kp.covered:  # is this part missing?
                tips.append(STAR_TIPS[name])  # add its tip
    missing_core = [kp.display or kp.text for kp in score.key_points  # the main points that are missing
                    if kp.level == "core" and not kp.covered and not kp.conflict]  # without those already shown as conflicts
    for text in missing_core[:2]:  # take the first two
        tips.append(f"Consider covering: {text}")  # tip: mention this point
    if score.completeness is not None and score.completeness >= 0.75:  # were most main points covered?
        missing_adv = [kp.display or kp.text for kp in score.key_points if kp.level == "advanced" and not kp.covered]  # the extra points that are missing
        if missing_adv:  # are there any?
            tips.append(f"To show more depth, you could add: {missing_adv[0]}")  # tip: go deeper
    return tips[:limit]  # give back at most "limit" tips
