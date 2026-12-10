from fastapi.testclient import TestClient
from ie_models.common.types import AnswerScore, KeyPointResult

from app.api.v1.routes import analysis as analysis_routes
from app.main import app
from app.services.analysis_service import AnalysisService

URL = "/api/v1/analysis/answer-score"
client = TestClient(app)
Q = "Explain database indexing and when an index can hurt performance."


class FakeAnalysis(AnalysisService):
    def score_answer(self, question: str, transcript: str, rubric=None) -> AnswerScore:
        return AnswerScore(
            kind="technical", relevance=0.9, on_topic=True, completeness=0.5, depth=0.0, correctness=1.0,
            knowledge_level="intermediate",
            key_points=[KeyPointResult("Indexes speed up reads.", "core", True, 0.97, 0.01, False, "It speeds up reads.")],
            suggestions=["Consider covering: Indexes slow down writes."], model="fake",
        )


def missing_models(tmp_path) -> AnalysisService:
    return AnalysisService(answer_encoder_dir=tmp_path / "no-encoder", answer_nli_dir=tmp_path / "no-nli")


def test_score_shape(monkeypatch) -> None:
    monkeypatch.setattr(analysis_routes, "service", FakeAnalysis())
    body = client.post(URL, json={"question": Q, "transcript": "It speeds up reads."}).json()
    assert body["analysis_type"] == "answer_score"
    assert body["knowledge_level"] == "intermediate"
    assert body["key_points"][0] == {"text": "Indexes speed up reads.", "display": "Indexes speed up reads.",
                                     "level": "core", "covered": True,
                                     "conflict": False, "entailment": 0.97, "contradiction": 0.01,
                                     "evidence": "It speeds up reads."}
    assert body["suggestions"] and "estimate" in body["notice"]


def test_empty_transcript_is_rejected(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(analysis_routes, "service", missing_models(tmp_path))
    response = client.post(URL, json={"question": Q, "transcript": "  "})
    assert response.status_code == 422
    assert "empty" in response.json()["detail"].lower()


def test_missing_question_is_rejected() -> None:
    assert client.post(URL, json={"transcript": "An answer."}).status_code == 422


def test_missing_models_return_503(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(analysis_routes, "service", missing_models(tmp_path))
    response = client.post(URL, json={"question": Q, "transcript": "Indexes speed up reads."})
    assert response.status_code == 503
    assert "not found" in response.json()["detail"]
