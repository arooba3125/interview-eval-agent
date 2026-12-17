from fastapi.testclient import TestClient
from ie_models.answer_scoring.explain import Explanation, WordWeight

from app.api.v1.routes import analysis as analysis_routes
from app.main import app
from app.services.analysis_service import AnalysisService

URL = "/api/v1/analysis/explain-point"
client = TestClient(app)


class FakeAnalysis(AnalysisService):
    def explain_point(self, passage: str, point: str, conflict: bool) -> Explanation:
        return Explanation("contradiction" if conflict else "entailment",
                           [WordWeight(w, 1.0 if i == 0 else -0.2) for i, w in enumerate(passage.split())], 0.9, 0.01)


def test_explanation_shape(monkeypatch) -> None:
    monkeypatch.setattr(analysis_routes, "service", FakeAnalysis())
    body = client.post(URL, json={"passage": "Indexes help.", "point": "Indexes speed up reads.", "conflict": True}).json()
    assert body == {"decision": "contradiction", "probability": 0.9,
                    "words": [{"text": "Indexes", "weight": 1.0}, {"text": "help.", "weight": -0.2}]}


def test_blank_text_is_rejected() -> None:
    assert client.post(URL, json={"passage": "", "point": "x"}).status_code == 422
    assert client.post(URL, json={"passage": "  ", "point": "x"}).status_code == 422


def test_missing_model_returns_503(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(analysis_routes, "service", AnalysisService(answer_nli_dir=tmp_path / "none"))
    assert client.post(URL, json={"passage": "Indexes help.", "point": "Indexes speed up reads."}).status_code == 503
