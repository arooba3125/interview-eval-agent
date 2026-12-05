"""Response shape for POST/GET /api/v1/analysis/answers (background analysis of one answer)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from app.services.answer_jobs import AnswerJob


class AnswerJobResponse(BaseModel):
    job_id: str
    status: Literal["queued", "processing", "done", "error"]
    step: Literal["transcription", "answer_score", "text_emotion"] | None = Field(
        description="What is running now, while status is 'processing'.")
    answers_ahead: int = Field(description="Answers waiting before this one (0 once it has started).")
    transcription: dict[str, Any] | None = Field(description="Same shape as POST /analysis/transcribe, once ready.")
    answer_score: dict[str, Any] | None = Field(description="Same shape as POST /analysis/answer-score, once ready.")
    text_emotion: dict[str, Any] | None = Field(description="Same shape as POST /analysis/text-emotion, once ready.")
    errors: dict[str, str] = Field(description="Why a step could not run, keyed by step name.")

    @classmethod
    def from_job(cls, job: AnswerJob, ahead: int = 0) -> AnswerJobResponse:
        return cls(job_id=job.id, status=job.status, step=job.step, answers_ahead=ahead,
                   transcription=job.transcription, answer_score=job.answer_score,
                   text_emotion=job.text_emotion, errors=dict(job.errors))
