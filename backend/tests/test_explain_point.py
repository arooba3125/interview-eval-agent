from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server
from ie_models.answer_scoring.explain import Explanation, WordWeight  # load Explanation, WordWeight from our own "explain" file

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.main import app  # load app from our own "main" file
from app.services.analysis_service import AnalysisService  # load AnalysisService from our own "analysis_service" file

URL = "/api/v1/analysis/explain-point"  # the address being tested
client = TestClient(app)  # a fake browser that talks to our server in the tests


class FakeAnalysis(AnalysisService):  # a stand-in that works without the real model
    def explain_point(self, passage: str, point: str, conflict: bool) -> Explanation:  # fake explanation
        return Explanation("contradiction" if conflict else "entailment",  # choose the decision from the input
                           [WordWeight(w, 1.0 if i == 0 else -0.2) for i, w in enumerate(passage.split())], 0.9, 0.01)  # give the first word the full weight


def test_explanation_shape(monkeypatch) -> None:  # test: explanation shape
    monkeypatch.setattr(analysis_routes, "service", FakeAnalysis())  # use the fake service instead of the real models
    body = client.post(URL, json={"passage": "Indexes help.", "point": "Indexes speed up reads.", "conflict": True}).json()  # send a passage and a key point
    assert body == {"decision": "contradiction", "probability": 0.9,  # check that body equals {"decision": "contradiction"
                    "words": [{"text": "Indexes", "weight": 1.0}, {"text": "help.", "weight": -0.2}]}  # both words with their weights


def test_blank_text_is_rejected() -> None:  # test: blank text is rejected
    assert client.post(URL, json={"passage": "", "point": "x"}).status_code == 422  # check that client.post(URL
    assert client.post(URL, json={"passage": "  ", "point": "x"}).status_code == 422  # check that client.post(URL


def test_missing_model_returns_503(monkeypatch, tmp_path) -> None:  # test: missing model returns 503
    monkeypatch.setattr(analysis_routes, "service", AnalysisService(answer_nli_dir=tmp_path / "none"))  # use a service without a model
    assert client.post(URL, json={"passage": "Indexes help.", "point": "Indexes speed up reads."}).status_code == 503  # check that client.post(URL
