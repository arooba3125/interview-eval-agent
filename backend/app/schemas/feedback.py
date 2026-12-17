"""Feedback shown after each answer.

Content scores (knowledge, correctness) assess what was said.
Delivery items are observations (e.g. "3 pauses longer than 4 s"), not judgments
of confidence, anxiety or passion.
"""
from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data


class ContentAssessment(BaseModel):  # data shape for: content assessment
    transcript: str  # the text of the answer
    relevance: float = Field(ge=0, le=1)  # how close it is to the question (0 to 1)
    correctness: float = Field(ge=0, le=1)  # how correct it is (0 to 1)
    completeness: float = Field(ge=0, le=1)  # how complete it is (0 to 1)
    knowledge_level: str  # e.g. "basic", "working", "strong"
    covered_concepts: list[str] = []  # ideas the answer included
    missing_concepts: list[str] = []  # ideas the answer left out


class DeliveryObservation(BaseModel):  # data shape for: delivery observation
    signal: str  # e.g. "speaking_pace", "long_pauses", "gaze_away_ratio"
    value: float | str  # the measured value
    note: str  # plain-language observation, never a verdict about the person


class AnswerFeedback(BaseModel):  # data shape for: answer feedback
    question_id: str  # which question this belongs to
    content: ContentAssessment  # the feedback about what was said
    delivery: list[DeliveryObservation] = []  # the observations about how it was said
    suggestions: list[str] = []  # tips to improve
