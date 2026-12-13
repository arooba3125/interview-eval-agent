"""Questions written by Gemini for a role and CV, and text read from an uploaded CV file."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.answer_score import KeyPointsIn

Interviewer = Literal["balanced", "friendly", "strict", "expert"]  # how questions are worded, never how they are scored

GENERATOR_NOTICE = (
    "Questions are written by Google's Gemini API. Your role, experience level and the CV or job "
    "description text are sent to Google for this. Your recordings are never sent: they are analysed on "
    "this computer. The text of an answer is sent only if you let Gemini write follow-up questions."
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
    interviewer: Interviewer = "balanced"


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


class FollowUpRequest(BaseModel):
    job_id: str = Field(min_length=1, max_length=64, description="The analysed answer (POST /analysis/answers)")
    job_role: str = Field(min_length=2, max_length=80)
    experience_level: str = Field(min_length=1, max_length=30)
    kind: Literal["technical", "behavioural"]
    asked: list[str] = Field(default_factory=list, max_length=200, description="Questions already asked")
    use_gemini: bool = Field(default=False, description="Send the answer's transcript to Gemini to write the question. "
                                                        "Only with the candidate's agreement")
    interviewer: Interviewer = "balanced"


class FollowUpOut(BaseModel):
    text: str
    topic: str = Field(description="Empty for follow-ups made locally")
    source: Literal["local", "gemini"]
    key_points: KeyPointsIn


class FollowUpResponse(BaseModel):
    question: FollowUpOut | None = Field(description="null when there is nothing useful to ask")


class ProfileTextResponse(BaseModel):
    text: str
    truncated: bool
    words: int
