"""Controller: receive a recorded answer and return per-question feedback (flow steps 3 to 5)."""
from fastapi import APIRouter, File, Form, UploadFile  # load APIRouter, File, Form, UploadFile from FastAPI, the web server library

from app.schemas.feedback import AnswerFeedback  # load AnswerFeedback from our own "feedback" file
from app.services.evaluation_service import EvaluationService  # load EvaluationService from our own "evaluation_service" file

router = APIRouter()  # holds all the addresses in this file
service = EvaluationService()  # the service that evaluates answers (early version)


@router.post("/{session_id}/answers", response_model=AnswerFeedback)  # address for sending an answer of one session
async def submit_answer(  # receive one answer
    session_id: str,  # which interview session it belongs to
    question_id: str = Form(...),  # which question was answered
    audio: UploadFile = File(...),  # the voice recording
    video: UploadFile | None = File(None),  # the video recording, not required
) -> AnswerFeedback:  # end of the inputs; it gives back AnswerFeedback
    return await service.evaluate_answer(session_id, question_id, audio, video)  # evaluate the answer and return the feedback
