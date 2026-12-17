"""Answer-content scoring: relevance, key-point coverage, possible conflicts and suggestions.

Scores compare what was said with reference key points for the question, using pretrained
Transformer models. They are estimates and can miss valid answers phrased in unusual ways.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from typing import TYPE_CHECKING, Literal  # load TYPE_CHECKING, Literal from type names

from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data

if TYPE_CHECKING:  # only for type checking, not when running
    from ie_models.common.types import AnswerScore  # the score class, needed only for type hints

ANSWER_SCORE_NOTICE = (  # the note shown to the user with every score
    "Compares your answer with reference key points for this question using language models. "  # says what is compared
    "It is an estimate: it can miss correct points phrased differently or valid answers that take "  # says that it is only an estimate
    "another approach."  # last part of the note
)  # end of ANSWER_SCORE_NOTICE


class KeyPointsIn(BaseModel):  # data shape for: key points in
    """Reference key points for a question that is not in the built-in bank (a generated question),
    in the rubrics.json format: short statements that a good answer would make."""
    kind: Literal["technical", "behavioural"]  # technical or behavioural question
    core: list[str] = Field(min_length=1, max_length=8)  # the 1 to 8 main points of a good answer
    advanced: list[str] = Field(default_factory=list, max_length=8)  # up to 8 extra points for a deeper answer
    follow_up: bool = Field(default=False, description="A follow-up question: no STAR, knowledge level or on-topic check")  # is this a follow-up question?


class AnswerScoreRequest(BaseModel):  # data shape for: answer score request
    question: str = Field(min_length=1, max_length=1000)  # the question text
    transcript: str = Field(max_length=20_000)  # the answer text
    key_points: KeyPointsIn | None = None  # custom key points, not required


class ExplainRequest(BaseModel):  # data shape for: explain request
    """A key point's result, as returned by the scorer: its evidence, its text and whether it was a conflict."""
    passage: str = Field(min_length=1, max_length=1200)  # the part of the answer that was checked
    point: str = Field(min_length=1, max_length=400)  # the key point text
    conflict: bool = False  # was it marked as a conflict?


class ExplainedWord(BaseModel):  # data shape for: explained word
    text: str  # the word itself
    weight: float = Field(ge=-1, le=1, description="Relative to the strongest word; positive pushed towards the decision")  # how strongly it pushed the decision


class ExplainResponse(BaseModel):  # data shape for: explain response
    decision: Literal["entailment", "contradiction"]  # entailment = stated, contradiction = says the opposite
    probability: float = Field(ge=0, le=1)  # how sure the model is (0 to 1)
    words: list[ExplainedWord]  # all words with their weights


class KeyPoint(BaseModel):  # data shape for: key point
    text: str  # as checked by the NLI model
    display: str  # as shown to the candidate
    level: Literal["core", "advanced", "star"]  # main point, extra point or STAR (Situation, Task, Action, Result) part
    covered: bool  # did the answer state it?
    conflict: bool  # did the answer say the opposite?
    entailment: float = Field(ge=0, le=1)  # chance that the answer states it
    contradiction: float = Field(ge=0, le=1)  # chance that the answer contradicts it
    evidence: str  # the part of the answer used as proof


class AnswerScoreResponse(BaseModel):  # data shape for: answer score response
    analysis_type: Literal["answer_score"] = "answer_score"  # the name of this analysis
    notice: str = ANSWER_SCORE_NOTICE  # the note for the user
    kind: Literal["technical", "behavioural", "unknown"]  # the type of question
    relevance: float = Field(ge=0, le=1)  # how close the answer is to the question
    on_topic: bool | None  # null: not checked (follow-up questions)
    completeness: float | None  # share of main points that were stated
    depth: float | None  # share of extra points that were stated
    correctness: float | None  # share of points without a conflict
    knowledge_level: Literal["limited", "basic", "intermediate", "advanced"] | None  # the estimated knowledge level
    key_points: list[KeyPoint]  # the result of every key point
    star: list[KeyPoint]  # the result of the four STAR parts
    suggestions: list[str]  # tips to improve the answer
    model: str  # the names of the models used

    @classmethod  # this function belongs to the class itself
    def from_result(cls, r: AnswerScore) -> AnswerScoreResponse:  # build this reply from the scorer's result
        kp = lambda k: KeyPoint(text=k.text, display=k.display or k.text, level=k.level, covered=k.covered, conflict=k.conflict,  # noqa: E731
                                entailment=k.entailment, contradiction=k.contradiction, evidence=k.evidence)  # copy both chances and the proof text
        return cls(kind=r.kind, relevance=r.relevance, on_topic=r.on_topic, completeness=r.completeness,  # fill in type, relevance and main points covered
                   depth=r.depth, correctness=r.correctness, knowledge_level=r.knowledge_level,  # fill in depth, correctness and level
                   key_points=[kp(k) for k in r.key_points], star=[kp(k) for k in r.star],  # convert every key point and STAR part
                   suggestions=r.suggestions, model=r.model)  # add the tips and model names
