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

# STAR parts in the order they are worth asking about: (index in the score, key points).
STAR_ORDER = (
    (3, ["The speaker describes the outcome.", "The speaker says how they knew it worked or did not work."]),
    (2, ["The speaker describes specific actions they took.", "The speaker explains why they chose those actions."]),
    (1, ["The speaker states their own responsibility.", "The speaker states the goal."]),
    (0, ["The speaker describes where or when it happened.", "The speaker says who was involved."]),
)
REFLECTION_POINTS = ["The speaker names something they would change.", "The speaker explains why they would change it."]


@dataclass(frozen=True)
class Wording:
    """How one interviewer style words the local follow-ups. What is asked for, and scored, is the same."""

    star: tuple[str, str, str, str]  # situation, task, action, result
    reflection: str
    quote: str  # neutral: the model may be wrong about a conflict
    more: tuple[str, ...]
    detail: tuple[str, ...]
    deeper: tuple[str, ...]


WORDINGS = {
    "balanced": Wording(
        star=("Can you give me some background? Where was this, and who was involved?",
              "What exactly were you responsible for, and what were you trying to achieve?",
              "What did you personally do in that situation, step by step?",
              "What was the result in the end, and how could you tell?"),
        reflection="Looking back, what would you do differently next time?",
        quote="You said {quote}. Can you walk me through the reasoning behind that?",
        more=("What else matters here that you have not mentioned yet?",
              "Is there anything you would add to make that answer more complete?"),
        detail=("Can you explain that in more detail, with a concrete example?",
                "Can you walk me through how that works, step by step?"),
        deeper=("Let's go a level deeper. What limits, trade-offs or special cases would you watch for?",
                "What gets harder about this in a large, real-world setting?")),
    "friendly": Wording(
        star=("Could you set the scene for me? Where was this, and who was there with you?",
              "What was your part in this, and what were you hoping to achieve?",
              "I'd love to hear what you did yourself. Could you take me through it?",
              "How did it turn out in the end, and how did you know?"),
        reflection="If you could do it again, is there anything you would change, and why?",
        quote="You said {quote}. Could you tell me a bit more about how you see that?",
        more=("Is there anything else you would like to add about this?",
              "What other things would you think about here?"),
        detail=("Could you share an example to help me picture that?",
                "Could you take me through that slowly, one step at a time?"),
        deeper=("What are some tricky cases you would keep an eye on?",
                "How do you think this would change in a much bigger project?")),
    "strict": Wording(
        star=("Be specific. Where was this, when, and who was involved?",
              "What were you accountable for, and what was the goal?",
              "What did you do yourself, not the team?",
              "What was the outcome? Give me something measurable."),
        reflection="What would you do differently, and why?",
        quote="You said {quote}. What is that based on?",
        more=("What else matters here? Be complete.",
              "What would another candidate add to that answer?"),
        detail=("Be specific. Give me a concrete example.",
                "Explain exactly how that works, step by step."),
        deeper=("Where does that approach break down?",
                "What would go wrong with this at scale?")),
    "expert": Wording(
        star=("What was the context: the setup, the constraints and the people involved?",
              "What exactly was your responsibility, and how was success defined?",
              "Which steps did you take yourself, and why those rather than the alternatives?",
              "What was the result, and how did you measure it?"),
        reflection="Knowing what you know now, which decision would you change, and why?",
        quote="You said {quote}. Can you explain the mechanism behind that?",
        more=("Which other factors would influence your decision here?",
              "What else would a complete explanation need to cover?"),
        detail=("What happens underneath? Take me through the mechanism with an example.",
                "How would you explain that step by step to another specialist?"),
        deeper=("Which trade-offs and edge cases would shape your design?",
                "How does this behave at scale, and what would you measure?")),
}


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


def local_follow_up(score: dict[str, Any] | None, asked: list[str], interviewer: str = "balanced") -> FollowUp | None:
    """A follow-up from an answer's score (AnswerScoreResponse as a dict), or None when there is nothing
    useful to ask: the answer was not scored, was off topic, or already covered everything."""
    if not score or score["kind"] not in ("technical", "behavioural") or not score["key_points"]:
        return None
    # A short but relevant answer can fall under the on-topic threshold, so it is only trusted when no key
    # point was covered either.
    if not score["on_topic"] and not any(p["covered"] for p in score["key_points"]):
        return None
    used = set(asked)
    say = WORDINGS.get(interviewer, WORDINGS["balanced"])
    if score["kind"] == "behavioural":
        star = score["star"]
        for i, core in STAR_ORDER:
            if i < len(star) and not star[i]["covered"] and say.star[i] not in used:
                return FollowUp(say.star[i], "behavioural", core, "local")
        return None if say.reflection in used else FollowUp(say.reflection, "behavioural", REFLECTION_POINTS, "local")

    points = score["key_points"]
    missed = [p["text"] for p in points if p["level"] == "core" and not p["covered"] and not p["conflict"]]
    for p in points:
        quote = p["evidence"].strip().rstrip(".!?, ")
        if p["conflict"] and quote and len(quote.split()) <= MAX_QUOTE_WORDS:
            return FollowUp(say.quote.replace("{quote}", f"\u201c{quote}\u201d"), "technical", [p["text"], *missed][:4], "local")
    if missed:
        said_something = any(p["covered"] for p in points)
        return FollowUp(_pick(say.more if said_something else say.detail, used), "technical", missed[:4], "local")
    deeper = [p["text"] for p in points if p["level"] == "advanced" and not p["covered"] and not p["conflict"]]
    return FollowUp(_pick(say.deeper, used), "technical", deeper[:4], "local") if deeper else None


def build_follow_up(job: AnswerJob, generator: GeminiQuestionGenerator | None, job_role: str,
                    experience_level: str, kind: str, asked: list[str], interviewer: str = "balanced") -> FollowUp | None:
    """`generator` is given only when the candidate agreed to send answer text to Gemini."""
    text = ((job.transcription or {}).get("transcript") or "").strip()
    if len(text.split()) < MIN_WORDS:
        return None
    if generator is not None:
        try:
            q = generator.follow_up(job_role, experience_level, kind, job.question, text, asked,
                                    interviewer=interviewer)
            return FollowUp(q.text, q.kind, q.core, "gemini", q.advanced, q.topic)
        except (GeminiError, GeminiNotConfiguredError) as exc:
            logger.warning("Gemini follow-up failed, using a local one: %s", exc)
    return local_follow_up(job.answer_score, asked, interviewer)
