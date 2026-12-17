from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server
from ie_models.answer_scoring import QuestionMatch  # load QuestionMatch from our own "answer_scoring" file

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.main import app  # load app from our own "main" file
from app.services.analysis_service import AnswerScoringUnavailableError, EmptyProfileError  # load AnswerScoringUnavailableError, EmptyProfileError from our own "analysis_service" file

client = TestClient(app)  # a fake browser that talks to our server in the tests
QUESTIONS = [{"id": "0", "text": "Explain database indexing.", "topic": "Databases"},  # an example question about databases
             {"id": "1", "text": "What causes re-renders in React?", "topic": "Rendering"}]  # an example question about React
PROFILE = "Tuned PostgreSQL indexes for a busy API."  # an example CV (Curriculum Vitae) line


class FakeService:  # a stand-in that works without the real model
    def __init__(self, error=None):  # choose an error to raise
        self.error, self.calls = error, []  # keep the error and a list of calls

    def match_questions(self, profile, questions):  # fake matching
        self.calls.append((profile, questions))  # remember the inputs
        if self.error:  # should it fail?
            raise self.error  # raise the chosen error
        return [QuestionMatch("0", 0.71, PROFILE), QuestionMatch("1", 0.41, "")]  # the first question fits better


def test_question_match_ranks_questions(monkeypatch) -> None:  # test: question match ranks questions
    svc = FakeService()  # the fake service
    monkeypatch.setattr(analysis_routes, "service", svc)  # replace the real service
    res = client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": QUESTIONS})  # send the CV and the questions
    assert res.status_code == 200  # check that res.status_code equals 200
    body = res.json()  # read the reply
    assert [m["id"] for m in body["matches"]] == ["0", "1"]  # check that [m["id"] for m in body["matches"]] equals ["0"
    assert body["matches"][0]["evidence"] == PROFILE and "not stored" in body["notice"]  # check that the result is as expected
    assert svc.calls == [(PROFILE, [("0", "Explain database indexing.", "Databases"), ("1", "What causes re-renders in React?", "Rendering")])]  # check that svc.calls equals [(PROFILE


def test_question_match_validation_and_errors(monkeypatch) -> None:  # test: question match validation and errors
    monkeypatch.setattr(analysis_routes, "service", FakeService())  # use the fake service
    assert client.post("/api/v1/analysis/question-match", json={"profile": "too short", "questions": QUESTIONS}).status_code == 422  # check that client.post("/api/v1/analysis/question-match"
    assert client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": []}).status_code == 422  # check that client.post("/api/v1/analysis/question-match"
    monkeypatch.setattr(analysis_routes, "service", FakeService(EmptyProfileError("No usable text.")))  # a service that finds no usable text
    res = client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": QUESTIONS})  # send a request
    assert res.status_code == 422 and res.json()["detail"] == "No usable text."  # check that the result is as expected
    monkeypatch.setattr(analysis_routes, "service", FakeService(AnswerScoringUnavailableError("missing model")))  # a service whose model is missing
    res = client.post("/api/v1/analysis/question-match", json={"profile": PROFILE, "questions": QUESTIONS})  # send a request
    assert res.status_code == 503  # check that res.status_code equals 503
