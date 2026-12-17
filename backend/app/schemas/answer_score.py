"""Answer-content scoring: relevance, key-point coverage, possible conflicts and suggestions.

Scores compare what was said with reference key points for the question, using pretrained
Transformer models. They are estimates and can miss valid answers phrased in unusual ways.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from ie_models.common.types import AnswerScore

ANSWER_SCORE_NOTICE = (
    "Compares your answer with reference key points for this question using language models. "
    "It is an estimate: it can miss correct points phrased differently or valid answers that take "
    "another approach."
)


class KeyPointsIn(BaseModel):
    """Reference key points for a question that is not in the built-in bank (a generated question),
    in the rubrics.json format: short statements that a good answer would make."""
    kind: Literal["technical", "behavioural"]
    core: list[str] = Field(min_length=1, max_length=8)
    advanced: list[str] = Field(default_factory=list, max_length=8)
    follow_up: bool = Field(default=False, description="A follow-up question: no STAR, knowledge level or on-topic check")


class AnswerScoreRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    transcript: str = Field(max_length=20_000)
    key_points: KeyPointsIn | None = None


class ExplainRequest(BaseModel):
    """A key point's result, as returned by the scorer: its evidence, its text and whether it was a conflict."""
    passage: str = Field(min_length=1, max_length=1200)
    point: str = Field(min_length=1, max_length=400)
    conflict: bool = False


class ExplainedWord(BaseModel):
    text: str
    weight: float = Field(ge=-1, le=1, description="Relative to the strongest word; positive pushed towards the decision")


class ExplainResponse(BaseModel):
    decision: Literal["entailment", "contradiction"]
    probability: float = Field(ge=0, le=1)
    words: list[ExplainedWord]


class KeyPoint(BaseModel):
    text: str  # as checked by the NLI model
    display: str  # as shown to the candidate
    level: Literal["core", "advanced", "star"]
    covered: bool
    conflict: bool
    entailment: float = Field(ge=0, le=1)
    contradiction: float = Field(ge=0, le=1)
    evidence: str


class AnswerScoreResponse(BaseModel):
    analysis_type: Literal["answer_score"] = "answer_score"
    notice: str = ANSWER_SCORE_NOTICE
    kind: Literal["technical", "behavioural", "unknown"]
    relevance: float = Field(ge=0, le=1)
    on_topic: bool | None  # null: not checked (follow-up questions)
    completeness: float | None
    depth: float | None
    correctness: float | None
    knowledge_level: Literal["limited", "basic", "intermediate", "advanced"] | None
    key_points: list[KeyPoint]
    star: list[KeyPoint]
    suggestions: list[str]
    model: str

    @classmethod
    def from_result(cls, r: AnswerScore) -> AnswerScoreResponse:
        kp = lambda k: KeyPoint(text=k.text, display=k.display or k.text, level=k.level, covered=k.covered, conflict=k.conflict,  # noqa: E731
                                entailment=k.entailment, contradiction=k.contradiction, evidence=k.evidence)
        return cls(kind=r.kind, relevance=r.relevance, on_topic=r.on_topic, completeness=r.completeness,
                   depth=r.depth, correctness=r.correctness, knowledge_level=r.knowledge_level,
                   key_points=[kp(k) for k in r.key_points], star=[kp(k) for k in r.star],
                   suggestions=r.suggestions, model=r.model)
