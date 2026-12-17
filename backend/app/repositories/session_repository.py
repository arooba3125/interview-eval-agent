"""Session storage. In-memory for now; swap for the SQLAlchemy tables in app/db later."""
from app.schemas.session import SessionRead  # load SessionRead from our own "session" file

_SESSIONS: dict[str, SessionRead] = {}  # sessions kept in memory: id to session


class SessionRepository:  # saves and finds interview sessions
    def save(self, session: SessionRead) -> None:  # save one session
        _SESSIONS[session.id] = session  # store it under its id

    def get(self, session_id: str) -> SessionRead | None:  # find one session
        return _SESSIONS.get(session_id)  # return it, or nothing if unknown
