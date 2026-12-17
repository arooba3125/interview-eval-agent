"""Controller: speech-to-text, delivery, answer scoring, gaze and experimental text emotion analysis."""
import json  # load JSON (JavaScript Object Notation) tools, to read and write data files

from fastapi import APIRouter, File, Form, HTTPException, UploadFile  # load APIRouter, File, Form, HTTPException, UploadFile from FastAPI, the web server library
from pydantic import ValidationError  # load ValidationError from Pydantic, which checks the shape of data

from app.core.config import settings  # load settings from our own "config" file
from app.schemas.answer_job import AnswerJobResponse  # load AnswerJobResponse from our own "answer_job" file
from app.schemas.answer_score import (  # load these names from our own "answer_score" file
    AnswerScoreRequest,  # the answer score request part
    AnswerScoreResponse,  # the answer score response part
    ExplainedWord,  # the explained word part
    ExplainRequest,  # the explain request part
    ExplainResponse,  # the explain response part
    KeyPointsIn,  # the key points in part
)  # end of this part
from app.schemas.text_emotion import TextEmotionRequest, TextEmotionResponse  # load TextEmotionRequest, TextEmotionResponse from our own "text_emotion" file
from app.schemas.gaze import GazeResponse  # load GazeResponse from our own "gaze" file
from app.schemas.question_match import QuestionMatchOut, QuestionMatchRequest, QuestionMatchResponse  # load QuestionMatchOut, QuestionMatchRequest, QuestionMatchResponse from our own "question_match" file
from app.schemas.transcription import TranscriptionResponse  # load TranscriptionResponse from our own "transcription" file
from app.services.analysis_service import (  # load these names from our own "analysis_service" file
    AnalysisService,  # the analysis service part
    AnswerScoringUnavailableError,  # the answer scoring unavailable error part
    EmptyProfileError,  # the empty profile error part
    EmptyTranscriptError,  # the empty transcript error part
    GazeUnavailableError,  # the gaze unavailable error part
    InvalidAudioError,  # the invalid audio error part
    InvalidFrameError,  # the invalid frame error part
    SpeechToTextUnavailableError,  # the speech to text unavailable error part
    TextEmotionUnavailableError,  # the text emotion unavailable error part
)  # end of this part
from app.services.answer_jobs import AnswerJobQueue  # load AnswerJobQueue from our own "answer_jobs" file

router = APIRouter()  # holds all the addresses in this file
service = AnalysisService()  # the service that runs the AI (Artificial Intelligence) models
jobs = AnswerJobQueue(service)  # the waiting line for answers analysed in the background


def _read_audio(audio: UploadFile) -> bytes:  # read an uploaded recording safely
    limit = settings.max_audio_upload_mb * 1024 * 1024  # the size limit, changed from megabytes to bytes
    data = audio.file.read(limit + 1)  # read one byte more than allowed, to notice files that are too big
    if len(data) > limit:  # is the file too big?
        raise HTTPException(status_code=413, detail=f"The recording is larger than {settings.max_audio_upload_mb} MB.")  # reply with error 413: file too large
    if not data:  # is the file empty?
        raise HTTPException(status_code=422, detail="The recording is empty. Record the answer again.")  # reply with error 422: wrong or empty input
    return data  # give back the sound data


@router.post(  # address for sending new data (POST request)
    "/answers",  # address ending: /answers
    response_model=AnswerJobResponse,  # the reply has this shape
    status_code=202,  # 202 means "accepted, work is still going on"
    summary="Queue a recorded answer for analysis in the background (transcript, delivery, answer score, text emotion)",  # short text for the API (Application Programming Interface) help page
    responses={413: {"description": "Recording is larger than the upload limit"}, 422: {"description": "Empty recording"}},  # the errors this address can return
)  # end of the router.post settings
def submit_answer(  # take a recorded answer and queue it
    audio: UploadFile = File(..., description="The recording (webm, mp4, ogg or wav)"),  # the uploaded recording
    question: str = Form(..., min_length=1, max_length=1000, description="The question text, for answer scoring"),  # the question that was answered
    key_points: str | None = Form(  # optional key points sent as text
        None, max_length=10_000,  # not required, and at most 10,000 characters
        description='Optional JSON {"kind", "core", "advanced"}: key points of a question that is not in the built-in bank',  # help text for this input
    ),  # end of key_points
) -> AnswerJobResponse:  # end of the inputs; it gives back AnswerJobResponse
    rubric = None  # no custom key points yet
    if key_points:  # did the browser send key points?
        try:  # try the steps below and catch any error
            rubric = KeyPointsIn.model_validate(json.loads(key_points)).model_dump()  # read the text as JSON and check its shape
        except (ValueError, ValidationError) as exc:  # if the text is broken or has the wrong shape
            raise HTTPException(status_code=422, detail="key_points is not valid JSON in the expected format.") from exc  # reply with error 422: wrong or empty input
    job = jobs.submit(_read_audio(audio), question, rubric)  # put the answer in the waiting line
    return AnswerJobResponse.from_job(job, ahead=jobs.get(job.id)[1])  # reply with the job id and how many answers are ahead


@router.get(  # address for reading data (GET request)
    "/answers/{job_id}",  # the job id is part of the address
    response_model=AnswerJobResponse,  # the reply has this shape
    summary="Progress and results of a queued answer",  # short text for the API help page
    responses={404: {"description": "Unknown job (or forgotten after a server restart)"}},  # the errors this address can return
)  # end of the router.get settings
def get_answer(job_id: str) -> AnswerJobResponse:  # return the progress of one answer
    found = jobs.get(job_id)  # look the job up by its id
    if found is None:  # was the job not found?
        raise HTTPException(status_code=404, detail="This answer's analysis is no longer available. The server may have been restarted.")  # reply with error 404: not found
    return AnswerJobResponse.from_job(*found)  # reply with the job's current state


@router.post(  # address for sending new data (POST request)
    "/gaze",  # address ending: /gaze
    response_model=GazeResponse,  # the reply has this shape
    summary="Approximate gaze direction from camera frames (local, nothing stored)",  # short text for the API help page
    responses={  # the errors this address can return
        413: {"description": "A frame is larger than the upload limit"},  # error 413: a picture is too large
        422: {"description": "No frames, more than 5, or a frame that is not an image"},  # error 422: wrong number of pictures or not a picture
        503: {"description": "Gaze model or face landmarker could not be loaded"},  # error 503: the gaze model could not be loaded
    },  # end of responses
)  # end of the router.post settings
def estimate_gaze(  # estimate where the person is looking
    frames: list[UploadFile] = File(..., description="1 to 5 JPEG or PNG camera frames, as repeated 'frames' fields"),  # the uploaded camera pictures
) -> GazeResponse:  # end of the inputs; it gives back GazeResponse
    # Frames are read into memory, analysed and dropped; they are never written to disk or kept.
    limit = settings.max_frame_upload_kb * 1024  # the size limit, changed from kilobytes to bytes
    data: list[bytes] = []  # empty list for the picture data
    for f in frames:  # go through every picture
        chunk = f.file.read(limit + 1)  # read one byte more than allowed, to notice big files
        if len(chunk) > limit:  # is this picture too big?
            raise HTTPException(status_code=413, detail=f"A frame is larger than {settings.max_frame_upload_kb} KB.")  # reply with error 413: file too large
        data.append(chunk)  # keep the picture in memory
    try:  # try the steps below and catch any error
        result = service.estimate_gaze(data)  # run the gaze models on the pictures
    except InvalidFrameError as exc:  # if this error happens: invalid frame
        raise HTTPException(status_code=422, detail=str(exc)) from exc  # reply with error 422: wrong or empty input
    except GazeUnavailableError as exc:  # if this error happens: gaze unavailable
        raise HTTPException(status_code=503, detail=f"Gaze model unavailable: {exc}") from exc  # reply with error 503: the model or service is not available
    finally:  # always do this at the end
        data.clear()  # delete the pictures from memory
    return GazeResponse.from_result(result)  # send the result in the agreed shape


@router.post(  # address for sending new data (POST request)
    "/transcribe",  # address ending: /transcribe
    response_model=TranscriptionResponse,  # the reply has this shape
    summary="Transcribe a recorded answer and measure its delivery (local Whisper)",  # short text for the API help page
    responses={  # the errors this address can return
        413: {"description": "Recording is larger than the upload limit"},  # error 413: the recording is too large
        422: {"description": "Empty recording, or audio that cannot be decoded"},  # error 422: empty or unreadable sound
        503: {"description": "Speech-to-text model could not be loaded"},  # error 503: the speech model could not be loaded
    },  # end of responses
)  # end of the router.post settings
def transcribe_answer(audio: UploadFile = File(..., description="The recording (webm, mp4, ogg or wav)")) -> TranscriptionResponse:  # turn a recording into text at once
    # A plain def runs in FastAPI's thread pool, so CPU-bound transcription does not block the server.
    limit = settings.max_audio_upload_mb * 1024 * 1024  # the size limit, changed from megabytes to bytes
    data = audio.file.read(limit + 1)  # read one byte more than allowed, to notice big files
    if len(data) > limit:  # is the file too big?
        raise HTTPException(status_code=413, detail=f"The recording is larger than {settings.max_audio_upload_mb} MB.")  # reply with error 413: file too large
    try:  # try the steps below and catch any error
        result, delivery = service.transcribe(data)  # get the text and the speaking measurements
    except InvalidAudioError as exc:  # if this error happens: invalid audio
        raise HTTPException(status_code=422, detail=str(exc)) from exc  # reply with error 422: wrong or empty input
    except SpeechToTextUnavailableError as exc:  # if this error happens: speech to text unavailable
        raise HTTPException(status_code=503, detail=f"Speech-to-text model unavailable: {exc}") from exc  # reply with error 503: the model or service is not available
    return TranscriptionResponse.from_result(result, delivery)  # send the result in the agreed shape


@router.post(  # address for sending new data (POST request)
    "/text-emotion",  # address ending: /text-emotion
    response_model=TextEmotionResponse,  # the reply has this shape
    summary="Experimental text emotion analysis",  # short text for the API help page
    responses={  # the errors this address can return
        422: {"description": "Empty or invalid transcript"},  # error 422: the text is empty or wrong
        503: {"description": "Text emotion model could not be loaded"},  # error 503: the emotion model could not be loaded
    },  # end of responses
)  # end of the router.post settings
def analyze_text_emotion(payload: TextEmotionRequest) -> TextEmotionResponse:  # find emotions in the words of an answer
    try:  # try the steps below and catch any error
        result = service.analyze_text_emotion(payload.transcript)  # run the emotion models on the text
    except EmptyTranscriptError as exc:  # if this error happens: empty transcript
        raise HTTPException(status_code=422, detail=str(exc)) from exc  # reply with error 422: wrong or empty input
    except TextEmotionUnavailableError as exc:  # if this error happens: text emotion unavailable
        raise HTTPException(status_code=503, detail=f"Text emotion model unavailable: {exc}") from exc  # reply with error 503: the model or service is not available
    return TextEmotionResponse.from_result(result)  # send the result in the agreed shape


@router.post(  # address for sending new data (POST request)
    "/answer-score",  # address ending: /answer-score
    response_model=AnswerScoreResponse,  # the reply has this shape
    summary="Score an answer against the question's reference key points",  # short text for the API help page
    responses={  # the errors this address can return
        422: {"description": "Empty or invalid transcript"},  # error 422: the text is empty or wrong
        503: {"description": "Answer-scoring models could not be loaded"},  # error 503: the scoring models could not be loaded
    },  # end of responses
)  # end of the router.post settings
def score_answer(payload: AnswerScoreRequest) -> AnswerScoreResponse:  # score one written or transcribed answer
    try:  # try the steps below and catch any error
        rubric = payload.key_points.model_dump() if payload.key_points else None  # use the key points that were sent, if any
        result = service.score_answer(payload.question, payload.transcript, rubric)  # compare the answer with the key points
    except EmptyTranscriptError as exc:  # if this error happens: empty transcript
        raise HTTPException(status_code=422, detail=str(exc)) from exc  # reply with error 422: wrong or empty input
    except AnswerScoringUnavailableError as exc:  # if this error happens: answer scoring unavailable
        raise HTTPException(status_code=503, detail=f"Answer scoring unavailable: {exc}") from exc  # reply with error 503: the model or service is not available
    return AnswerScoreResponse.from_result(result)  # send the result in the agreed shape


@router.post(  # address for sending new data (POST request)
    "/explain-point",  # address ending: /explain-point
    response_model=ExplainResponse,  # the reply has this shape
    summary="Which words made the model decide that a key point was stated or contradicted",  # short text for the API help page
    responses={422: {"description": "Empty text"}, 503: {"description": "Answer-scoring model could not be loaded"}},  # the errors this address can return
)  # end of the router.post settings
def explain_point(payload: ExplainRequest) -> ExplainResponse:  # explain one key-point decision (the "Why?" button)
    try:  # try the steps below and catch any error
        result = service.explain_point(payload.passage, payload.point, payload.conflict)  # find how much each word mattered
    except EmptyTranscriptError as exc:  # if this error happens: empty transcript
        raise HTTPException(status_code=422, detail=str(exc)) from exc  # reply with error 422: wrong or empty input
    except AnswerScoringUnavailableError as exc:  # if this error happens: answer scoring unavailable
        raise HTTPException(status_code=503, detail=f"Answer scoring unavailable: {exc}") from exc  # reply with error 503: the model or service is not available
    return ExplainResponse(decision=result.decision, probability=result.probability,  # send the decision and how sure the model was
                           words=[ExplainedWord(text=w.text, weight=w.weight) for w in result.words])  # send every word with its weight


@router.post(  # address for sending new data (POST request)
    "/question-match",  # address ending: /question-match
    response_model=QuestionMatchResponse,  # the reply has this shape
    summary="Rank practice questions by how well they fit a CV or job description",  # short text for the API help page
    responses={422: {"description": "No usable text"}, 503: {"description": "Embedding model unavailable"}},  # the errors this address can return
)  # end of the router.post settings
def match_questions(payload: QuestionMatchRequest) -> QuestionMatchResponse:  # find the questions that fit a CV (Curriculum Vitae)
    # The profile text is used in memory only: it is not stored or logged.
    try:  # try the steps below and catch any error
        matches = service.match_questions(payload.profile, [(q.id, q.text, q.topic) for q in payload.questions])  # compare the CV text with every question
    except EmptyProfileError as exc:  # if this error happens: empty profile
        raise HTTPException(status_code=422, detail=str(exc)) from exc  # reply with error 422: wrong or empty input
    except AnswerScoringUnavailableError as exc:  # if this error happens: answer scoring unavailable
        raise HTTPException(status_code=503, detail=f"Question matching unavailable: {exc}") from exc  # reply with error 503: the model or service is not available
    return QuestionMatchResponse(  # build the reply
        matches=[QuestionMatchOut(id=m.id, similarity=m.similarity, evidence=m.evidence) for m in matches]  # one entry per question: id, closeness and the CV line that matched
    )  # end of the returned result
