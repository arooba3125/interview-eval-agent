"""Controller: questions written by Gemini for a role and CV, and text from an uploaded CV file."""
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import settings
from app.schemas.question_gen import (
    GenerateQuestionsRequest,
    GenerateQuestionsResponse,
    GeneratedQuestionOut,
    GeneratorStatus,
    ProfileTextResponse,
)
from app.services.document_text import DocumentError, extract_text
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
                                       payload.profile, payload.asked)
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
