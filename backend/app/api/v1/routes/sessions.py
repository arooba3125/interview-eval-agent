"""Controller: start an interview and fetch its end-of-interview summary (flow steps 1 and 7)."""
from fastapi import APIRouter  # load APIRouter from FastAPI, the web server library

from app.schemas.session import SessionCreate, SessionRead, SessionSummary  # load SessionCreate, SessionRead, SessionSummary from our own "session" file
from app.services.interview_service import InterviewService  # load InterviewService from our own "interview_service" file

router = APIRouter()  # holds all the addresses in this file
service = InterviewService()  # the service that manages interview sessions


@router.post("", response_model=SessionRead)  # address for starting a session
def create_session(payload: SessionCreate) -> SessionRead:  # start a new interview
    return service.start_session(payload)  # let the service create it


@router.get("/{session_id}/summary", response_model=SessionSummary)  # address for reading the summary
def get_summary(session_id: str) -> SessionSummary:  # return the end summary of one interview
    return service.summarize(session_id)  # let the service build it
