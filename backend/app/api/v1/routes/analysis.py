"""Controller: speech-to-text, delivery, answer scoring, gaze and experimental text emotion analysis."""
import json

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.answer_job import AnswerJobResponse
from app.schemas.answer_score import (
    AnswerScoreRequest,
    AnswerScoreResponse,
    ExplainedWord,
    ExplainRequest,
    ExplainResponse,
    KeyPointsIn,
)
from app.schemas.text_emotion import TextEmotionRequest, TextEmotionResponse
from app.schemas.gaze import GazeResponse
from app.schemas.question_match import QuestionMatchOut, QuestionMatchRequest, QuestionMatchResponse
from app.schemas.transcription import TranscriptionResponse
from app.services.analysis_service import (
    AnalysisService,
    AnswerScoringUnavailableError,
    EmptyProfileError,
    EmptyTranscriptError,
    GazeUnavailableError,
    InvalidAudioError,
    InvalidFrameError,
    SpeechToTextUnavailableError,
    TextEmotionUnavailableError,
)
from app.services.answer_jobs import AnswerJobQueue

router = APIRouter()
service = AnalysisService()
jobs = AnswerJobQueue(service)


def _read_audio(audio: UploadFile) -> bytes:
    limit = settings.max_audio_upload_mb * 1024 * 1024
    data = audio.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"The recording is larger than {settings.max_audio_upload_mb} MB.")
    if not data:
        raise HTTPException(status_code=422, detail="The recording is empty. Record the answer again.")
    return data


@router.post(
    "/answers",
    response_model=AnswerJobResponse,
    status_code=202,
    summary="Queue a recorded answer for analysis in the background (transcript, delivery, answer score, text emotion)",
    responses={413: {"description": "Recording is larger than the upload limit"}, 422: {"description": "Empty recording"}},
)
def submit_answer(
    audio: UploadFile = File(..., description="The recording (webm, mp4, ogg or wav)"),
    question: str = Form(..., min_length=1, max_length=1000, description="The question text, for answer scoring"),
    key_points: str | None = Form(
        None, max_length=10_000,
        description='Optional JSON {"kind", "core", "advanced"}: key points of a question that is not in the built-in bank',
    ),
) -> AnswerJobResponse:
    rubric = None
    if key_points:
        try:
            rubric = KeyPointsIn.model_validate(json.loads(key_points)).model_dump()
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=422, detail="key_points is not valid JSON in the expected format.") from exc
    job = jobs.submit(_read_audio(audio), question, rubric)
    return AnswerJobResponse.from_job(job, ahead=jobs.get(job.id)[1])


@router.get(
    "/answers/{job_id}",
    response_model=AnswerJobResponse,
    summary="Progress and results of a queued answer",
    responses={404: {"description": "Unknown job (or forgotten after a server restart)"}},
)
def get_answer(job_id: str) -> AnswerJobResponse:
    found = jobs.get(job_id)
    if found is None:
        raise HTTPException(status_code=404, detail="This answer's analysis is no longer available. The server may have been restarted.")
    return AnswerJobResponse.from_job(*found)


@router.post(
    "/gaze",
    response_model=GazeResponse,
    summary="Approximate gaze direction from camera frames (local, nothing stored)",
    responses={
        413: {"description": "A frame is larger than the upload limit"},
        422: {"description": "No frames, more than 5, or a frame that is not an image"},
        503: {"description": "Gaze model or face landmarker could not be loaded"},
    },
)
def estimate_gaze(
    frames: list[UploadFile] = File(..., description="1 to 5 JPEG or PNG camera frames, as repeated 'frames' fields"),
) -> GazeResponse:
    # Frames are read into memory, analysed and dropped; they are never written to disk or kept.
    limit = settings.max_frame_upload_kb * 1024
    data: list[bytes] = []
    for f in frames:
        chunk = f.file.read(limit + 1)
        if len(chunk) > limit:
            raise HTTPException(status_code=413, detail=f"A frame is larger than {settings.max_frame_upload_kb} KB.")
        data.append(chunk)
    try:
        result = service.estimate_gaze(data)
    except InvalidFrameError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GazeUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Gaze model unavailable: {exc}") from exc
    finally:
        data.clear()
    return GazeResponse.from_result(result)


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    summary="Transcribe a recorded answer and measure its delivery (local Whisper)",
    responses={
        413: {"description": "Recording is larger than the upload limit"},
        422: {"description": "Empty recording, or audio that cannot be decoded"},
        503: {"description": "Speech-to-text model could not be loaded"},
    },
)
def transcribe_answer(audio: UploadFile = File(..., description="The recording (webm, mp4, ogg or wav)")) -> TranscriptionResponse:
    # A plain def runs in FastAPI's thread pool, so CPU-bound transcription does not block the server.
    limit = settings.max_audio_upload_mb * 1024 * 1024
    data = audio.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"The recording is larger than {settings.max_audio_upload_mb} MB.")
    try:
        result, delivery = service.transcribe(data)
    except InvalidAudioError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SpeechToTextUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Speech-to-text model unavailable: {exc}") from exc
    return TranscriptionResponse.from_result(result, delivery)


@router.post(
    "/text-emotion",
    response_model=TextEmotionResponse,
    summary="Experimental text emotion analysis",
    responses={
        422: {"description": "Empty or invalid transcript"},
        503: {"description": "Text emotion model could not be loaded"},
    },
)
def analyze_text_emotion(payload: TextEmotionRequest) -> TextEmotionResponse:
    try:
        result = service.analyze_text_emotion(payload.transcript)
    except EmptyTranscriptError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TextEmotionUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Text emotion model unavailable: {exc}") from exc
    return TextEmotionResponse.from_result(result)


@router.post(
    "/answer-score",
    response_model=AnswerScoreResponse,
    summary="Score an answer against the question's reference key points",
    responses={
        422: {"description": "Empty or invalid transcript"},
        503: {"description": "Answer-scoring models could not be loaded"},
    },
)
def score_answer(payload: AnswerScoreRequest) -> AnswerScoreResponse:
    try:
        rubric = payload.key_points.model_dump() if payload.key_points else None
        result = service.score_answer(payload.question, payload.transcript, rubric)
    except EmptyTranscriptError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AnswerScoringUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Answer scoring unavailable: {exc}") from exc
    return AnswerScoreResponse.from_result(result)


@router.post(
    "/explain-point",
    response_model=ExplainResponse,
    summary="Which words made the model decide that a key point was stated or contradicted",
    responses={422: {"description": "Empty text"}, 503: {"description": "Answer-scoring model could not be loaded"}},
)
def explain_point(payload: ExplainRequest) -> ExplainResponse:
    try:
        result = service.explain_point(payload.passage, payload.point, payload.conflict)
    except EmptyTranscriptError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AnswerScoringUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Answer scoring unavailable: {exc}") from exc
    return ExplainResponse(decision=result.decision, probability=result.probability,
                           words=[ExplainedWord(text=w.text, weight=w.weight) for w in result.words])


@router.post(
    "/question-match",
    response_model=QuestionMatchResponse,
    summary="Rank practice questions by how well they fit a CV or job description",
    responses={422: {"description": "No usable text"}, 503: {"description": "Embedding model unavailable"}},
)
def match_questions(payload: QuestionMatchRequest) -> QuestionMatchResponse:
    # The profile text is used in memory only: it is not stored or logged.
    try:
        matches = service.match_questions(payload.profile, [(q.id, q.text, q.topic) for q in payload.questions])
    except EmptyProfileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AnswerScoringUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Question matching unavailable: {exc}") from exc
    return QuestionMatchResponse(
        matches=[QuestionMatchOut(id=m.id, similarity=m.similarity, evidence=m.evidence) for m in matches]
    )
