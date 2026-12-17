"""Response shape for POST/GET /api/v1/analysis/answers (background analysis of one answer)."""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from typing import TYPE_CHECKING, Any, Literal  # load TYPE_CHECKING, Any, Literal from type names

from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data

if TYPE_CHECKING:  # only for type checking, not when running
    from app.services.answer_jobs import AnswerJob  # the job class, needed only for type hints


class AnswerJobResponse(BaseModel):  # data shape for: answer job response
    job_id: str  # the unique id of the job
    status: Literal["queued", "processing", "done", "error"]  # the state of the job
    step: Literal["transcription", "answer_score", "text_emotion"] | None = Field(  # which step is running now
        description="What is running now, while status is 'processing'.")  # help text for this field
    answers_ahead: int = Field(description="Answers waiting before this one (0 once it has started).")  # how many answers are waiting in front
    transcription: dict[str, Any] | None = Field(description="Same shape as POST /analysis/transcribe, once ready.")  # the text and speaking measurements
    answer_score: dict[str, Any] | None = Field(description="Same shape as POST /analysis/answer-score, once ready.")  # the answer score
    text_emotion: dict[str, Any] | None = Field(description="Same shape as POST /analysis/text-emotion, once ready.")  # the emotions found in the text
    errors: dict[str, str] = Field(description="Why a step could not run, keyed by step name.")  # the errors of single steps

    @classmethod  # this function belongs to the class itself
    def from_job(cls, job: AnswerJob, ahead: int = 0) -> AnswerJobResponse:  # build this reply from a job
        return cls(job_id=job.id, status=job.status, step=job.step, answers_ahead=ahead,  # copy the id, state, step and place in the line
                   transcription=job.transcription, answer_score=job.answer_score,  # copy the text and the score
                   text_emotion=job.text_emotion, errors=dict(job.errors))  # copy the emotions and errors
