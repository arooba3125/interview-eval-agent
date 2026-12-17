"""Follow-up questions: what an interviewer would ask after hearing an answer.

By default they are made on this computer from the answer's score: a missing part of a STAR story, a
statement that may conflict with a key point, or key points that were not mentioned. The question never
says what was missed. When the candidate turned it on, Gemini writes the follow-up from the transcript
instead; if that fails, the local one is used.

A follow-up is scored against its own key points: for local ones, those the first answer left out.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from dataclasses import dataclass, field  # load dataclass, field from tools to make simple data classes
from typing import Any  # load Any from type names

from app.services.answer_jobs import AnswerJob  # load AnswerJob from our own "answer_jobs" file
from app.services.gemini_questions import GeminiError, GeminiNotConfiguredError, GeminiQuestionGenerator, logger  # load these names from our own "gemini_questions" file

MIN_WORDS = 5  # too little was said to ask about
MAX_QUOTE_WORDS = 25  # longest quote to repeat, in words

# STAR parts in the order they are worth asking about: (index in the score, key points).
STAR_ORDER = (  # STAR (Situation, Task, Action, Result) parts, most useful first
    (3, ["The speaker describes the outcome.", "The speaker says how they knew it worked or did not work."]),  # ask about the result first
    (2, ["The speaker describes specific actions they took.", "The speaker explains why they chose those actions."]),  # then about the actions
    (1, ["The speaker states their own responsibility.", "The speaker states the goal."]),  # then about the task
    (0, ["The speaker describes where or when it happened.", "The speaker says who was involved."]),  # then about the situation
)  # end of STAR_ORDER
REFLECTION_POINTS = ["The speaker names something they would change.", "The speaker explains why they would change it."]  # key points for the "what would you change" question


@dataclass(frozen=True)  # make a simple data class that cannot be changed later
class Wording:  # the sentences of one interviewer style
    """How one interviewer style words the local follow-ups. What is asked for, and scored, is the same."""

    star: tuple[str, str, str, str]  # situation, task, action, result
    reflection: str  # question about what they would change
    quote: str  # neutral: the model may be wrong about a conflict
    more: tuple[str, ...]  # ask for missing points
    detail: tuple[str, ...]  # ask for more detail
    deeper: tuple[str, ...]  # ask a deeper question


WORDINGS = {  # the sentences of all four styles
    "balanced": Wording(  # the normal style
        star=("Can you give me some background? Where was this, and who was involved?",  # ask about the situation
              "What exactly were you responsible for, and what were you trying to achieve?",  # ask about the task
              "What did you personally do in that situation, step by step?",  # ask about the action
              "What was the result in the end, and how could you tell?"),  # ask about the result
        reflection="Looking back, what would you do differently next time?",  # ask what they would change
        quote="You said {quote}. Can you walk me through the reasoning behind that?",  # ask about something they said
        more=("What else matters here that you have not mentioned yet?",  # ask for missing points, version 1
              "Is there anything you would add to make that answer more complete?"),  # ask for missing points, version 2
        detail=("Can you explain that in more detail, with a concrete example?",  # ask for detail, version 1
                "Can you walk me through how that works, step by step?"),  # ask for detail, version 2
        deeper=("Let's go a level deeper. What limits, trade-offs or special cases would you watch for?",  # ask deeper, version 1
                "What gets harder about this in a large, real-world setting?")),  # ask deeper, version 2
    "friendly": Wording(  # the friendly style
        star=("Could you set the scene for me? Where was this, and who was there with you?",  # ask about the situation
              "What was your part in this, and what were you hoping to achieve?",  # ask about the task
              "I'd love to hear what you did yourself. Could you take me through it?",  # ask about the action
              "How did it turn out in the end, and how did you know?"),  # ask about the result
        reflection="If you could do it again, is there anything you would change, and why?",  # ask what they would change
        quote="You said {quote}. Could you tell me a bit more about how you see that?",  # ask about something they said
        more=("Is there anything else you would like to add about this?",  # ask for missing points, version 1
              "What other things would you think about here?"),  # ask for missing points, version 2
        detail=("Could you share an example to help me picture that?",  # ask for detail, version 1
                "Could you take me through that slowly, one step at a time?"),  # ask for detail, version 2
        deeper=("What are some tricky cases you would keep an eye on?",  # ask deeper, version 1
                "How do you think this would change in a much bigger project?")),  # ask deeper, version 2
    "strict": Wording(  # the strict style
        star=("Be specific. Where was this, when, and who was involved?",  # ask about the situation
              "What were you accountable for, and what was the goal?",  # ask about the task
              "What did you do yourself, not the team?",  # ask about the action
              "What was the outcome? Give me something measurable."),  # ask about the result
        reflection="What would you do differently, and why?",  # ask what they would change
        quote="You said {quote}. What is that based on?",  # ask about something they said
        more=("What else matters here? Be complete.",  # ask for missing points, version 1
              "What would another candidate add to that answer?"),  # ask for missing points, version 2
        detail=("Be specific. Give me a concrete example.",  # ask for detail, version 1
                "Explain exactly how that works, step by step."),  # ask for detail, version 2
        deeper=("Where does that approach break down?",  # ask deeper, version 1
                "What would go wrong with this at scale?")),  # ask deeper, version 2
    "expert": Wording(  # the expert style
        star=("What was the context: the setup, the constraints and the people involved?",  # ask about the situation
              "What exactly was your responsibility, and how was success defined?",  # ask about the task
              "Which steps did you take yourself, and why those rather than the alternatives?",  # ask about the action
              "What was the result, and how did you measure it?"),  # ask about the result
        reflection="Knowing what you know now, which decision would you change, and why?",  # ask what they would change
        quote="You said {quote}. Can you explain the mechanism behind that?",  # ask about something they said
        more=("Which other factors would influence your decision here?",  # ask for missing points, version 1
              "What else would a complete explanation need to cover?"),  # ask for missing points, version 2
        detail=("What happens underneath? Take me through the mechanism with an example.",  # ask for detail, version 1
                "How would you explain that step by step to another specialist?"),  # ask for detail, version 2
        deeper=("Which trade-offs and edge cases would shape your design?",  # ask deeper, version 1
                "How does this behave at scale, and what would you measure?")),  # ask deeper, version 2
}  # end of WORDINGS


@dataclass  # make a simple class that only holds data
class FollowUp:  # one follow-up question
    text: str  # the question text
    kind: str  # technical or behavioural
    core: list[str]  # the main points a good answer should have
    source: str  # "local" or "gemini"
    advanced: list[str] = field(default_factory=list)  # extra points for a deeper answer
    topic: str = ""  # the subject

    def key_points(self) -> dict[str, Any]:  # the key points in the form the scorer needs
        return {"kind": self.kind, "core": self.core, "advanced": self.advanced, "follow_up": True}  # marked as a follow-up


def _pick(options: tuple[str, ...], asked: set[str]) -> str:  # choose a sentence that was not used yet
    """The first wording not used in this interview yet, or the first one when all have been."""
    return next((o for o in options if o not in asked), options[0])  # the first unused one, otherwise the first one


def local_follow_up(score: dict[str, Any] | None, asked: list[str], interviewer: str = "balanced") -> FollowUp | None:  # make a follow-up question without Gemini
    """A follow-up from an answer's score (AnswerScoreResponse as a dict), or None when there is nothing
    useful to ask: the answer was not scored, was off topic, or already covered everything."""
    if not score or score["kind"] not in ("technical", "behavioural") or not score["key_points"]:  # is there no useful score?
        return None  # give back nothing
    # A short but relevant answer can fall under the on-topic threshold, so it is only trusted when no key
    # point was covered either.
    if not score["on_topic"] and not any(p["covered"] for p in score["key_points"]):  # was the answer off topic with nothing covered?
        return None  # give back nothing
    used = set(asked)  # the questions already asked
    say = WORDINGS.get(interviewer, WORDINGS["balanced"])  # the sentences of the chosen style
    if score["kind"] == "behavioural":  # is it a behavioural question?
        star = score["star"]  # the results of the four STAR parts
        for i, core in STAR_ORDER:  # go through them, most useful first
            if i < len(star) and not star[i]["covered"] and say.star[i] not in used:  # is this part missing and not asked yet?
                return FollowUp(say.star[i], "behavioural", core, "local")  # ask about it
        return None if say.reflection in used else FollowUp(say.reflection, "behavioural", REFLECTION_POINTS, "local")  # otherwise ask what they would change, once

    points = score["key_points"]  # the results of all key points
    missed = [p["text"] for p in points if p["level"] == "core" and not p["covered"] and not p["conflict"]]  # the main points that were not mentioned
    for p in points:  # go through every key point
        quote = p["evidence"].strip().rstrip(".!?, ")  # the words the user said, without end marks
        if p["conflict"] and quote and len(quote.split()) <= MAX_QUOTE_WORDS:  # did it conflict, and is the quote short enough?
            return FollowUp(say.quote.replace("{quote}", f"\u201c{quote}\u201d"), "technical", [p["text"], *missed][:4], "local")  # ask about that statement
    if missed:  # were main points missed?
        said_something = any(p["covered"] for p in points)  # was at least one point covered?
        return FollowUp(_pick(say.more if said_something else say.detail, used), "technical", missed[:4], "local")  # ask for more, or for detail if nothing was covered
    deeper = [p["text"] for p in points if p["level"] == "advanced" and not p["covered"] and not p["conflict"]]  # the extra points that were not mentioned
    return FollowUp(_pick(say.deeper, used), "technical", deeper[:4], "local") if deeper else None  # ask a deeper question, or nothing if all was covered


def build_follow_up(job: AnswerJob, generator: GeminiQuestionGenerator | None, job_role: str,  # choose between Gemini and the local way
                    experience_level: str, kind: str, asked: list[str], interviewer: str = "balanced") -> FollowUp | None:  # level, type, earlier questions and style
    """`generator` is given only when the candidate agreed to send answer text to Gemini."""
    text = ((job.transcription or {}).get("transcript") or "").strip()  # the answer text
    if len(text.split()) < MIN_WORDS:  # was too little said?
        return None  # give back nothing
    if generator is not None:  # may Gemini be used?
        try:  # try the steps below and catch any error
            q = generator.follow_up(job_role, experience_level, kind, job.question, text, asked,  # ask Gemini for a question
                                    interviewer=interviewer)  # in the chosen style
            return FollowUp(q.text, q.kind, q.core, "gemini", q.advanced, q.topic)  # give back Gemini's question
        except (GeminiError, GeminiNotConfiguredError) as exc:  # if one of these errors happens
            logger.warning("Gemini follow-up failed, using a local one: %s", exc)  # write a warning to the log
    return local_follow_up(job.answer_score, asked, interviewer)  # make the question on this computer
