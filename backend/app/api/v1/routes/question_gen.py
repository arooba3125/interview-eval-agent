"""Controller: questions written by Gemini for a role and CV, follow-up questions, and text from a CV file."""
from fastapi import APIRouter, File, HTTPException, UploadFile  # load APIRouter, File, HTTPException, UploadFile from FastAPI, the web server library

from app.api.v1.routes import analysis  # load analysis from our own "routes" file
from app.core.config import settings  # load settings from our own "config" file
from app.schemas.question_gen import (  # load these names from our own "question_gen" file
    FollowUpOut,  # the follow up out part
    FollowUpRequest,  # the follow up request part
    FollowUpResponse,  # the follow up response part
    GenerateQuestionsRequest,  # the generate questions request part
    GenerateQuestionsResponse,  # the generate questions response part
    GeneratedQuestionOut,  # the generated question out part
    GeneratorStatus,  # the generator status part
    ProfileTextResponse,  # the profile text response part
)  # end of this part
from app.services.document_text import DocumentError, extract_text  # load DocumentError, extract_text from our own "document_text" file
from app.services.follow_up import build_follow_up  # load build_follow_up from our own "follow_up" file
from app.services.gemini_questions import GeminiError, GeminiNotConfiguredError, GeminiQuestionGenerator  # load GeminiError, GeminiNotConfiguredError, GeminiQuestionGenerator from our own "gemini_questions" file

router = APIRouter()  # holds all the addresses in this file
generator = GeminiQuestionGenerator(settings.gemini_api_key, settings.gemini_model, settings.gemini_timeout_s)  # the Gemini helper, set up with key, model name and time limit
MAX_CV_UPLOAD_MB = 10  # largest CV (Curriculum Vitae) file allowed, in megabytes


@router.get("/questions/generator", response_model=GeneratorStatus, summary="Whether Gemini question writing is set up")  # address that tells if Gemini is ready
def generator_status() -> GeneratorStatus:  # check if Gemini can be used
    return GeneratorStatus(available=generator.available, model=generator.model)  # reply yes or no, and the model name


@router.post(  # address for sending new data (POST request)
    "/questions/generate",  # address ending: /questions/generate
    response_model=GenerateQuestionsResponse,  # the reply has this shape
    summary="Write new interview questions (with key points) for a role and an optional CV, using Gemini",  # short text for the API (Application Programming Interface) help page
    responses={502: {"description": "Gemini request failed"}, 503: {"description": "GEMINI_API_KEY is not set"}},  # the errors this address can return
)  # end of the router.post settings
def generate_questions(payload: GenerateQuestionsRequest) -> GenerateQuestionsResponse:  # ask Gemini to write interview questions
    # A plain def runs in the thread pool, so waiting for Gemini does not block other requests.
    # The CV text is passed to Gemini only; it is not stored or logged here.
    try:  # try the steps below and catch any error
        questions = generator.generate(payload.job_role, payload.experience_level, payload.kinds,  # send the job role, level and question types
                                       payload.profile, payload.asked, interviewer=payload.interviewer)  # also send the CV text, earlier questions and interviewer style
    except GeminiNotConfiguredError as exc:  # if this error happens: gemini not configured
        raise HTTPException(status_code=503, detail=str(exc)) from exc  # reply with error 503: the model or service is not available
    except GeminiError as exc:  # if this error happens: gemini
        raise HTTPException(status_code=502, detail=str(exc)) from exc  # reply with error 502: the outside service failed
    return GenerateQuestionsResponse(  # build the reply
        model=generator.model,  # which Gemini model wrote them
        questions=[GeneratedQuestionOut(text=q.text, topic=q.topic, kind=q.kind, reason=q.reason,  # one entry per question, with its topic, type and reason
                                        key_points=q.key_points()) for q in questions],  # and the key points a good answer should have
    )  # end of the returned result


@router.post(  # address for sending new data (POST request)
    "/questions/follow-up",  # address ending: /questions/follow-up
    response_model=FollowUpResponse,  # the reply has this shape
    summary="A follow-up question to an analysed answer, made locally or (with use_gemini) by Gemini",  # short text for the API help page
    responses={404: {"description": "Unknown answer"}, 409: {"description": "The answer is still being analysed"}},  # the errors this address can return
)  # end of the router.post settings
def follow_up_question(payload: FollowUpRequest) -> FollowUpResponse:  # make a follow-up question to an answer
    found = analysis.jobs.get(payload.job_id)  # find the analysed answer
    if found is None:  # was the answer not found?
        raise HTTPException(status_code=404, detail="This answer's analysis is no longer available.")  # reply with error 404: not found
    job, _ = found  # take the job and ignore its place in the line
    if job.status in ("queued", "processing") and job.answer_score is None and "answer_score" not in job.errors:  # is the score still missing because the analysis is running?
        raise HTTPException(status_code=409, detail="This answer is still being analysed.")  # reply with error 409: not ready yet
    q = build_follow_up(job, generator if payload.use_gemini and generator.available else None, payload.job_role,  # make the question, with Gemini only if asked for and available
                        payload.experience_level, payload.kind, payload.asked, payload.interviewer)  # pass the level, type, earlier questions and interviewer style
    return FollowUpResponse(question=None if q is None else FollowUpOut(  # reply with the question, or with nothing if none was made
        text=q.text, topic=q.topic, source=q.source, key_points=q.key_points()))  # the question text, topic, where it came from and its key points


@router.post(  # address for sending new data (POST request)
    "/profile/extract",  # address ending: /profile/extract
    response_model=ProfileTextResponse,  # the reply has this shape
    summary="Text of an uploaded CV or job description (PDF, Word .docx or text), read in memory",  # short text for the API help page
    responses={413: {"description": "File too large"}, 422: {"description": "Unsupported file or no text found"}},  # the errors this address can return
)  # end of the router.post settings
def extract_profile(file: UploadFile = File(..., description="PDF, .docx, .txt or .md")) -> ProfileTextResponse:  # get the text out of an uploaded CV file
    limit = MAX_CV_UPLOAD_MB * 1024 * 1024  # the size limit, changed from megabytes to bytes
    data = file.file.read(limit + 1)  # read one byte more than allowed, to notice big files
    if len(data) > limit:  # is the file too big?
        raise HTTPException(status_code=413, detail=f"The file is larger than {MAX_CV_UPLOAD_MB} MB.")  # reply with error 413: file too large
    try:  # try the steps below and catch any error
        text, truncated = extract_text(file.filename or "", data)  # read the text; "truncated" tells if it was cut short
    except DocumentError as exc:  # if this error happens: document
        raise HTTPException(status_code=422, detail=str(exc)) from exc  # reply with error 422: wrong or empty input
    return ProfileTextResponse(text=text, truncated=truncated, words=len(text.split()))  # reply with the text and its number of words
