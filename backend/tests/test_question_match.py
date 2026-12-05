from fastapi.testclient import TestClient
from ie_models.answer_scoring import QuestionMatch

from app.api.v1.routes import analysis as analysis_routes
from app.main import app
from app.services.analysis_service import AnswerScoringUnavailableError, EmptyProfileError

client = TestClient(app)
QUESTIONS = [{"id": "0", "text": "Explain database indexing.", "topic": "Databases"},
             {"id": "1", "text": "What causes re-renders in React?", "topic": "Rendering"}]
PROFILE = "Tuned PostgreSQL indexes for a busy API."


class FakeService:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    def match_questions(self, profile, questions):
        self.calls.append((profile, questions))
        if self.error:
            raise self.error
        return [QuestionMatch("0", 0.71, PROFILE), QuestionMatch("1", 0.41, "")]


def test_question_match_ranks_questions(monkeypatch) -> None:
    svc = FakeService()
    monkeypatch.setattr(analysis_routes, "service", svc)
    res = client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": QUESTIONS})
    assert res.status_code == 200
    body = res.json()
    assert [m["id"] for m in body["matches"]] == ["0", "1"]
    assert body["matches"][0]["evidence"] == PROFILE and "not stored" in body["notice"]
    assert svc.calls == [(PROFILE, [("0", "Explain database indexing.", "Databases"), ("1", "What causes re-renders in React?", "Rendering")])]


def test_question_match_validation_and_errors(monkeypatch) -> None:
    monkeypatch.setattr(analysis_routes, "service", FakeService())
    assert client.post("/api/v1/analysis/question-match", json={"profile": "too short", "questions": QUESTIONS}).status_code == 422
    assert client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": []}).status_code == 422
    monkeypatch.setattr(analysis_routes, "service", FakeService(EmptyProfileError("No usable text.")))
    res = client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": QUESTIONS})
    assert res.status_code == 422 and res.json()["detail"] == "No usable text."
    monkeypatch.setattr(analysis_routes, "service", FakeService(AnswerScoringUnavailableError("missing model")))
    res = client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": QUESTIONS})
    assert res.status_code == 503
