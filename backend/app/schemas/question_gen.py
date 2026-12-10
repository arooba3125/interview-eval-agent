"""Questions written by Gemini for a role and CV, and text read from an uploaded CV file."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.answer_score import KeyPointsIn

GENERATOR_NOTICE = (
    "Questions are written by Google's Gemini API. Your role, experience level and the CV or job "
    "description text are sent to Google for this. Your recorded answers are not sent: they are "
    "analysed on this computer."
)


class GeneratorStatus(BaseModel):
    available: bool
    provider: Literal["gemini"] = "gemini"
    model: str
    notice: str = GENERATOR_NOTICE


class GenerateQuestionsRequest(BaseModel):
    job_role: str = Field(min_length=2, max_length=80)
    experience_level: str = Field(min_length=1, max_length=30)
    kinds: list[Literal["technical", "behavioural"]] = Field(min_length=1, max_length=6)
    profile: str = Field(default="", max_length=20_000, description="CV or job description text (optional)")
    asked: list[str] = Field(default_factory=list, max_length=200, description="Questions already asked")


class GeneratedQuestionOut(BaseModel):
    text: str
    topic: str
    kind: Literal["technical", "behavioural"]
    reason: str = Field(description="The CV detail the question is about, or empty")
    key_points: KeyPointsIn


class GenerateQuestionsResponse(BaseModel):
    provider: Literal["gemini"] = "gemini"
    model: str
    questions: list[GeneratedQuestionOut]


class ProfileTextResponse(BaseModel):
    text: str
    truncated: bool
    words: int
