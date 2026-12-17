"""Controller: serve the next question for a session (flow step 2)."""
from fastapi import APIRouter  # load APIRouter from FastAPI, the web server library

from app.schemas.question import QuestionRead  # load QuestionRead from our own "question" file
from app.services.question_service import QuestionService  # load QuestionService from our own "question_service" file

router = APIRouter()  # holds all the addresses in this file
service = QuestionService()  # the service that picks questions


@router.get("/{session_id}/next-question", response_model=QuestionRead | None)  # address for reading the next question
def next_question(session_id: str) -> QuestionRead | None:  # return the next question, or nothing when finished
    return service.next_question(session_id)  # ask the service for it
