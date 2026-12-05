"""Rank practice questions by how well they fit a CV or job description (semantic retrieval)."""
from __future__ import annotations

from pydantic import BaseModel, Field

QUESTION_MATCH_NOTICE = (
    "Questions are ranked by meaning similarity between your text and each question's topic and key "
    "points. Your text is used only for this and is not stored."
)


class CandidateQuestionIn(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=1000)
    topic: str = Field(default="", max_length=100)


class QuestionMatchRequest(BaseModel):
    profile: str = Field(min_length=20, max_length=20_000, description="CV or job description text")
    questions: list[CandidateQuestionIn] = Field(min_length=1, max_length=300)


class QuestionMatchOut(BaseModel):
    id: str
    similarity: float
    evidence: str = Field(description="The line of the profile that matches best, or empty when no line matches clearly")


class QuestionMatchResponse(BaseModel):
    analysis_type: str = "question_match"
    notice: str = QUESTION_MATCH_NOTICE
    matches: list[QuestionMatchOut]
