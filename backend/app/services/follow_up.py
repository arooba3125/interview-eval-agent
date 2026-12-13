"""Follow-up questions: what an interviewer would ask after hearing an answer.

By default they are made on this computer from the answer's score: a missing part of a STAR story, a
statement that may conflict with a key point, or key points that were not mentioned. The question never
says what was missed. When the candidate turned it on, Gemini writes the follow-up from the transcript
instead; if that fails, the local one is used.

A follow-up is scored against its own key points: for local ones, those the first answer left out.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.answer_jobs import AnswerJob
from app.services.gemini_questions import GeminiError, GeminiNotConfiguredError, GeminiQuestionGenerator, logger

MIN_WORDS = 5  # too little was said to ask about
MAX_QUOTE_WORDS = 25

# STAR parts in the order they are worth asking about: (index in the score, question, key points).
STAR_FOLLOW_UPS = (
    (3, "What was the result in the end, and how could you tell?",
     ["The speaker describes the outcome.", "The speaker says how they knew it worked or did not work."]),
    (2, "What did you personally do in that situation, step by step?",
     ["The speaker describes specific actions they took.", "The speaker explains why they chose those actions."]),
    (1, "What exactly were you responsible for, and what were you trying to achieve?",
     ["The speaker states their own responsibility.", "The speaker states the goal."]),
    (0, "Can you give me some background? Where was this, and who was involved?",
     ["The speaker describes where or when it happened.", "The speaker says who was involved."]),
)
REFLECTION = ("Looking back, what would you do differently next time?",
              ["The speaker names something they would change.", "The speaker explains why they would change it."])
MORE = ("What else matters here that you have not mentioned yet?",
        "Is there anything you would add to make that answer more complete?")
DETAIL = ("Can you explain that in more detail, with a concrete example?",
          "Can you walk me through how that works, step by step?")
DEEPER = ("Let's go a level deeper. What limits, trade-offs or special cases would you watch for?",
          "What gets harder about this in a large, real-world setting?")


@dataclass
class FollowUp:
    text: str
    kind: str
    core: list[str]
    source: str  # "local" or "gemini"
    advanced: list[str] = field(default_factory=list)
    topic: str = ""

    def key_points(self) -> dict[str, Any]:
        return {"kind": self.kind, "core": self.core, "advanced": self.advanced, "follow_up": True}


def _pick(options: tuple[str, ...], asked: set[str]) -> str:
    """The first wording not used in this interview yet, or the first one when all have been."""
    return next((o for o in options if o not in asked), options[0])


def local_follow_up(score: dict[str, Any] | None, asked: list[str]) -> FollowUp | None:
    """A follow-up from an answer's score (AnswerScoreResponse as a dict), or None when there is nothing
    useful to ask: the answer was not scored, was off topic, or already covered everything."""
    if not score or score["kind"] not in ("technical", "behavioural") or not score["key_points"]:
        return None
    # A short but relevant answer can fall under the on-topic threshold, so it is only trusted when no key
    # point was covered either.
    if not score["on_topic"] and not any(p["covered"] for p in score["key_points"]):
        return None
    used = set(asked)
    if score["kind"] == "behavioural":
        star = score["star"]
        for i, text, core in STAR_FOLLOW_UPS:
            if i < len(star) and not star[i]["covered"] and text not in used:
                return FollowUp(text, "behavioural", core, "local")
        text, core = REFLECTION
        return None if text in used else FollowUp(text, "behavioural", core, "local")

    points = score["key_points"]
    missed = [p["text"] for p in points if p["level"] == "core" and not p["covered"] and not p["conflict"]]
    for p in points:
        quote = p["evidence"].strip().rstrip(".!?, ")
        if p["conflict"] and quote and len(quote.split()) <= MAX_QUOTE_WORDS:
            # Neutral wording: the model may be wrong about the conflict.
            return FollowUp(f"You said \u201c{quote}\u201d. Can you walk me through the reasoning behind that?",
                            "technical", [p["text"], *missed][:4], "local")
    if missed:
        said_something = any(p["covered"] for p in points)
        return FollowUp(_pick(MORE if said_something else DETAIL, used), "technical", missed[:4], "local")
    deeper = [p["text"] for p in points if p["level"] == "advanced" and not p["covered"] and not p["conflict"]]
    return FollowUp(_pick(DEEPER, used), "technical", deeper[:4], "local") if deeper else None


def build_follow_up(job: AnswerJob, generator: GeminiQuestionGenerator | None, job_role: str,
                    experience_level: str, kind: str, asked: list[str]) -> FollowUp | None:
    """`generator` is given only when the candidate agreed to send answer text to Gemini."""
    text = ((job.transcription or {}).get("transcript") or "").strip()
    if len(text.split()) < MIN_WORDS:
        return None
    if generator is not None:
        try:
            q = generator.follow_up(job_role, experience_level, kind, job.question, text, asked)
            return FollowUp(q.text, q.kind, q.core, "gemini", q.advanced, q.topic)
        except (GeminiError, GeminiNotConfiguredError) as exc:
            logger.warning("Gemini follow-up failed, using a local one: %s", exc)
    return local_follow_up(job.answer_score, asked)
