"""Interview flow: create sessions, track progress, build the final summary."""
import uuid  # load tools to make unique ids

from app.repositories.session_repository import SessionRepository  # load SessionRepository from our own "session_repository" file
from app.schemas.session import SessionCreate, SessionRead, SessionSummary  # load SessionCreate, SessionRead, SessionSummary from our own "session" file


class InterviewService:  # manages interview sessions
    def __init__(self, repo: SessionRepository | None = None) -> None:  # set up the service
        self.repo = repo or SessionRepository()  # use the given storage or make one

    def start_session(self, payload: SessionCreate) -> SessionRead:  # start an interview
        session = SessionRead(id=str(uuid.uuid4()), **payload.model_dump(exclude={"consent_audio_analysis"}))  # make a session with a random id
        self.repo.save(session)  # save it
        return session  # give it back

    def summarize(self, session_id: str) -> SessionSummary:  # make the end summary
        # TODO: aggregate stored AnswerFeedback for the session.
        return SessionSummary(session_id=session_id, strengths=[], areas_to_improve=[], patterns=[])  # empty for now; the website makes the real report
