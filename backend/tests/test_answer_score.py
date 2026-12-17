from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server
from ie_models.common.types import AnswerScore, KeyPointResult  # load AnswerScore, KeyPointResult from our own "types" file

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.main import app  # load app from our own "main" file
from app.services.analysis_service import AnalysisService  # load AnalysisService from our own "analysis_service" file

URL = "/api/v1/analysis/answer-score"  # the address being tested
client = TestClient(app)  # a fake browser that talks to our server in the tests
Q = "Explain database indexing and when an index can hurt performance."  # an example question


class FakeAnalysis(AnalysisService):  # a stand-in that works without the real models
    def score_answer(self, question: str, transcript: str, rubric=None) -> AnswerScore:  # fake answer scoring
        return AnswerScore(  # give back a made-up score
            kind="technical", relevance=0.9, on_topic=True, completeness=0.5, depth=0.0, correctness=1.0,  # made-up numbers
            knowledge_level="intermediate",  # made-up level
            key_points=[KeyPointResult("Indexes speed up reads.", "core", True, 0.97, 0.01, False, "It speeds up reads.")],  # one made-up key point
            suggestions=["Consider covering: Indexes slow down writes."], model="fake",  # one made-up tip
        )  # end of the returned result


def missing_models(tmp_path) -> AnalysisService:  # a service whose model folders do not exist
    return AnalysisService(answer_encoder_dir=tmp_path / "no-encoder", answer_nli_dir=tmp_path / "no-nli")  # point to empty folders


def test_score_shape(monkeypatch) -> None:  # test: score shape
    monkeypatch.setattr(analysis_routes, "service", FakeAnalysis())  # use the fake service instead of the real models
    body = client.post(URL, json={"question": Q, "transcript": "It speeds up reads."}).json()  # send a question and an answer
    assert body["analysis_type"] == "answer_score"  # check that body["analysis_type"] equals "answer_score"
    assert body["knowledge_level"] == "intermediate"  # check that body["knowledge_level"] equals "intermediate"
    assert body["key_points"][0] == {"text": "Indexes speed up reads.", "display": "Indexes speed up reads.",  # check that body["key_points"][0] equals {"text": "Indexes speed up reads."
                                     "level": "core", "covered": True,  # a main point that was covered
                                     "conflict": False, "entailment": 0.97, "contradiction": 0.01,  # no conflict, with its two chances
                                     "evidence": "It speeds up reads."}  # the proof sentence
    assert body["suggestions"] and "estimate" in body["notice"]  # check that body["suggestions"] and "estimate" in body["notice"]


def test_empty_transcript_is_rejected(monkeypatch, tmp_path) -> None:  # test: empty transcript is rejected
    monkeypatch.setattr(analysis_routes, "service", missing_models(tmp_path))  # use the service without models
    response = client.post(URL, json={"question": Q, "transcript": "  "})  # send an empty answer
    assert response.status_code == 422  # check that response.status_code equals 422
    assert "empty" in response.json()["detail"].lower()  # check that "empty" in response.json()["detail"].lower()


def test_missing_question_is_rejected() -> None:  # test: missing question is rejected
    assert client.post(URL, json={"transcript": "An answer."}).status_code == 422  # check that client.post(URL


def test_missing_models_return_503(monkeypatch, tmp_path) -> None:  # test: missing models return 503
    monkeypatch.setattr(analysis_routes, "service", missing_models(tmp_path))  # use the service without models
    response = client.post(URL, json={"question": Q, "transcript": "Indexes speed up reads."})  # send a normal answer
    assert response.status_code == 503  # check that response.status_code equals 503
    assert "not found" in response.json()["detail"]  # check that "not found" in response.json()["detail"]
