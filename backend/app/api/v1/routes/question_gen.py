"""Controller: questions written by Gemini for a role and CV, follow-up questions, and text from a CV file."""
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.api.v1.routes import analysis
from app.core.config import settings
from app.schemas.question_gen import (
    FollowUpOut,
    FollowUpRequest,
    FollowUpResponse,
    GenerateQuestionsRequest,
    GenerateQuestionsResponse,
    GeneratedQuestionOut,
    GeneratorStatus,
    ProfileTextResponse,
)
from app.services.document_text import DocumentError, extract_text
from app.services.follow_up import build_follow_up
from app.services.gemini_questions import GeminiError, GeminiNotConfiguredError, GeminiQuestionGenerator

router = APIRouter()
generator = GeminiQuestionGenerator(settings.gemini_api_key, settings.gemini_model, settings.gemini_timeout_s)
MAX_CV_UPLOAD_MB = 10


@router.get("/questions/generator", response_model=GeneratorStatus, summary="Whether Gemini question writing is set up")
def generator_status() -> GeneratorStatus:
    return GeneratorStatus(available=generator.available, model=generator.model)


@router.post(
    "/questions/generate",
    response_model=GenerateQuestionsResponse,
    summary="Write new interview questions (with key points) for a role and an optional CV, using Gemini",
    responses={502: {"description": "Gemini request failed"}, 503: {"description": "GEMINI_API_KEY is not set"}},
)
def generate_questions(payload: GenerateQuestionsRequest) -> GenerateQuestionsResponse:
    # A plain def runs in the thread pool, so waiting for Gemini does not block other requests.
    # The CV text is passed to Gemini only; it is not stored or logged here.
    try:
        questions = generator.generate(payload.job_role, payload.experience_level, payload.kinds,
                                       payload.profile, payload.asked, interviewer=payload.interviewer)
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return GenerateQuestionsResponse(
        model=generator.model,
        questions=[GeneratedQuestionOut(text=q.text, topic=q.topic, kind=q.kind, reason=q.reason,
                                        key_points=q.key_points()) for q in questions],
    )


@router.post(
    "/questions/follow-up",
    response_model=FollowUpResponse,
    summary="A follow-up question to an analysed answer, made locally or (with use_gemini) by Gemini",
    responses={404: {"description": "Unknown answer"}, 409: {"description": "The answer is still being analysed"}},
)
def follow_up_question(payload: FollowUpRequest) -> FollowUpResponse:
    found = analysis.jobs.get(payload.job_id)
    if found is None:
        raise HTTPException(status_code=404, detail="This answer's analysis is no longer available.")
    job, _ = found
    if job.status in ("queued", "processing") and job.answer_score is None and "answer_score" not in job.errors:
        raise HTTPException(status_code=409, detail="This answer is still being analysed.")
    q = build_follow_up(job, generator if payload.use_gemini and generator.available else None, payload.job_role,
                        payload.experience_level, payload.kind, payload.asked, payload.interviewer)
    return FollowUpResponse(question=None if q is None else FollowUpOut(
        text=q.text, topic=q.topic, source=q.source, key_points=q.key_points()))


@router.post(
    "/profile/extract",
    response_model=ProfileTextResponse,
    summary="Text of an uploaded CV or job description (PDF, Word .docx or text), read in memory",
    responses={413: {"description": "File too large"}, 422: {"description": "Unsupported file or no text found"}},
)
def extract_profile(file: UploadFile = File(..., description="PDF, .docx, .txt or .md")) -> ProfileTextResponse:
    limit = MAX_CV_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"The file is larger than {MAX_CV_UPLOAD_MB} MB.")
    try:
        text, truncated = extract_text(file.filename or "", data)
    except DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ProfileTextResponse(text=text, truncated=truncated, words=len(text.split()))
