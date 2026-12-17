from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server
from ie_models.common.types import GazeFrame, GazeResult  # load GazeFrame, GazeResult from our own "types" file

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.core.config import settings  # load settings from our own "config" file
from app.main import app  # load app from our own "main" file
from app.services.analysis_service import AnalysisService  # load AnalysisService from our own "analysis_service" file

URL = "/api/v1/analysis/gaze"  # the address being tested
client = TestClient(app)  # a fake browser that talks to our server in the tests


def post_frames(*frames: bytes):  # send pictures to the server
    return client.post(URL, files=[("frames", (f"f{i}.jpg", f, "image/jpeg")) for i, f in enumerate(frames)])  # each one as a "frames" field


class FakeGaze(AnalysisService):  # a stand-in that works without the real models
    def estimate_gaze(self, frames: list[bytes]) -> GazeResult:  # fake gaze result
        per_frame = [GazeFrame(True, "toward_screen", 2.0, -8.0, 0.9) for _ in frames]  # every picture looks at the screen
        return GazeResult("toward_screen", 0.9, 2.0, -8.0, per_frame, True, "fake")  # the overall result is the same


class NoFace(AnalysisService):  # a stand-in that finds no face
    def estimate_gaze(self, frames: list[bytes]) -> GazeResult:  # fake gaze result
        return GazeResult(None, 0.0, frames=[GazeFrame(False) for _ in frames], face_detected=False, model="fake")  # no direction and no face


def test_missing_frames_rejected() -> None:  # test: missing frames rejected
    assert client.post(URL).status_code == 422  # check that client.post(URL).status_code equals 422


def test_missing_model_returns_503(monkeypatch, tmp_path) -> None:  # test: missing model returns 503
    monkeypatch.setattr(  # replace the service
        analysis_routes, "service", AnalysisService(gaze_model_dir=tmp_path / "none", face_landmarker_path=tmp_path / "x")  # with one whose model folders do not exist
    )  # end of the monkeypatch.setattr call
    response = post_frames(b"\xff\xd8 not really a jpeg")  # send something that only looks like a picture
    assert response.status_code == 503  # check that response.status_code equals 503
    assert "not found" in response.json()["detail"]  # check that "not found" in response.json()["detail"]


def test_too_many_frames_rejected(monkeypatch, tmp_path) -> None:  # test: too many frames rejected
    monkeypatch.setattr(analysis_routes, "service", AnalysisService(gaze_model_dir=tmp_path / "none"))  # a service without a model
    response = post_frames(*[b"x"] * 6)  # send six pictures
    assert response.status_code == 422  # check that response.status_code equals 422
    assert "at most 5" in response.json()["detail"]  # check that "at most 5" in response.json()["detail"]


def test_oversized_frame_returns_413(monkeypatch) -> None:  # test: oversized frame returns 413
    monkeypatch.setattr(settings, "max_frame_upload_kb", 1)  # set the size limit to 1 kilobyte
    monkeypatch.setattr(analysis_routes, "service", FakeGaze())  # use the fake gaze service instead of the real model
    assert post_frames(b"x" * 2048).status_code == 413  # check that post_frames(b"x" * 2048).status_code equals 413


def test_response_is_an_observation_not_an_assessment(monkeypatch) -> None:  # test: response is an observation not an assessment
    monkeypatch.setattr(analysis_routes, "service", FakeGaze())  # use the fake gaze service instead of the real model
    body = post_frames(b"a", b"b", b"c").json()  # send three pictures
    assert body["analysis_type"] == "approximate_gaze_direction"  # check that body["analysis_type"] equals "approximate_gaze_direction"
    assert body["direction"] == "toward_screen"  # check that body["direction"] equals "toward_screen"
    assert body["confidence"] == 0.9  # check that body["confidence"] equals 0.9
    assert body["frames_received"] == 3  # check that body["frames_received"] equals 3
    assert body["processed_locally"] is True  # check that body["processed_locally"] is True
    assert body["frames_stored"] is False  # check that body["frames_stored"] is False
    assert "not a psychological or candidate assessment" in body["notice"]  # check that "not a psychological or candidate assessment" in body["notice"]
    assert "CC BY-NC-SA 4.0" in body["license"]  # check that "CC BY-NC-SA 4.0" in body["license"]


def test_no_face_is_not_an_error(monkeypatch) -> None:  # test: no face is not an error
    monkeypatch.setattr(analysis_routes, "service", NoFace())  # use the service that finds no face
    body = post_frames(b"a").json()  # send one picture
    assert body["direction"] is None  # check that body["direction"] is empty
    assert body["face_detected"] is False  # check that body["face_detected"] is False
