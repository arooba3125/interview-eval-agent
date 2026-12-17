from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server
from ie_models.common.types import TextEmotionResult  # load TextEmotionResult from our own "types" file

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.main import app  # load app from our own "main" file
from app.services.analysis_service import AnalysisService  # load AnalysisService from our own "analysis_service" file

URL = "/api/v1/analysis/text-emotion"  # the address being tested
client = TestClient(app)  # a fake browser that talks to our server in the tests


class FakeAnalysis(AnalysisService):  # a stand-in that works without the real models
    def analyze_text_emotion(self, transcript: str) -> TextEmotionResult:  # fake emotion result
        return TextEmotionResult(  # give back made-up values
            labels=["gratitude"],  # the emotion that was found
            scores={"gratitude": 0.91, "neutral": 0.12},  # made-up scores
            top_label="gratitude",  # the strongest emotion
            top_score=0.91,  # copy the 91
            threshold=0.3,  # copy the 3
            model="fake",  # a made-up model name
        )  # end of the returned result


def test_empty_transcript_is_rejected(monkeypatch, tmp_path) -> None:  # test: empty transcript is rejected
    monkeypatch.setattr(analysis_routes, "service", AnalysisService(tmp_path / "no-model"))  # a service without a model
    response = client.post(URL, json={"transcript": "   \n "})  # send only spaces
    assert response.status_code == 422  # check that response.status_code equals 422
    assert "empty" in response.json()["detail"].lower()  # check that "empty" in response.json()["detail"].lower()


def test_missing_transcript_field_is_rejected() -> None:  # test: missing transcript field is rejected
    assert client.post(URL, json={}).status_code == 422  # check that client.post(URL


def test_missing_model_returns_503(monkeypatch, tmp_path) -> None:  # test: missing model returns 503
    monkeypatch.setattr(analysis_routes, "service", AnalysisService(tmp_path / "no-model"))  # a service without a model
    response = client.post(URL, json={"transcript": "Thanks for having me."})  # send a normal answer
    assert response.status_code == 503  # check that response.status_code equals 503
    assert "not found" in response.json()["detail"]  # check that "not found" in response.json()["detail"]


def test_response_is_labelled_experimental(monkeypatch) -> None:  # test: response is labelled experimental
    monkeypatch.setattr(analysis_routes, "service", FakeAnalysis())  # use the fake service instead of the real models
    body = client.post(URL, json={"transcript": "Thanks for having me."}).json()  # send a normal answer
    assert body["analysis_type"] == "experimental_text_emotion"  # check that body["analysis_type"] equals "experimental_text_emotion"
    assert body["experimental"] is True  # check that body["experimental"] is True
    assert "not a measure" in body["notice"]  # check that "not a measure" in body["notice"]
    assert body["detected_labels"] == ["gratitude"]  # check that body["detected_labels"] equals ["gratitude"]
    assert body["top_label"] == {"label": "gratitude", "score": 0.91}  # check that body["top_label"] equals {"label": "gratitude"
    assert body["scores"]["neutral"] == 0.12  # check that body["scores"]["neutral"] equals 0.12
