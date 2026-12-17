from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server
from ie_models.common.types import DeliveryMetric, DeliveryReport, Transcript  # load DeliveryMetric, DeliveryReport, Transcript from our own "types" file

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.core.config import settings  # load settings from our own "config" file
from app.main import app  # load app from our own "main" file
from app.services.analysis_service import AnalysisService  # load AnalysisService from our own "analysis_service" file

URL = "/api/v1/analysis/transcribe"  # the address being tested
client = TestClient(app)  # a fake browser that talks to our server in the tests


def upload(data: bytes, name: str = "answer.webm", mime: str = "audio/webm"):  # send a recording
    return client.post(URL, files={"audio": (name, data, mime)})  # like a browser would


NA = "Could not calculate: no speech was recognised in the recording."  # the message when nothing could be measured


class FakeSpeech(AnalysisService):  # a stand-in that works without the real model
    def transcribe(self, audio_bytes: bytes):  # fake speech-to-text
        transcript = Transcript(  # a made-up text
            text="I compare impact against effort.",  # the words said
            words=[("I", 0.0, 0.2), ("compare", 0.2, 0.6)],  # two words with their times
            duration_s=3.5,  # copy the 5
            language="en",  # English
            model="fake",  # a made-up model name
        )  # end of transcript
        delivery = DeliveryReport(  # made-up measurements
            metrics=[  # the list of measurements
                DeliveryMetric("speaking_pace", "measured", 140, "words/min", "About 140 words per minute."),  # speaking speed
                DeliveryMetric("long_pauses", "measured", 1, "pauses of 3 s or more", "1 gap.", {"longest_s": 3.4}),  # long pauses
                DeliveryMetric("filler_words", "measured", 2, "count", "2 filler words.", {"by_word": {"um": 2}}),  # filler words
                DeliveryMetric("volume", "not_available", note="Could not calculate: too short."),  # volume could not be measured
            ],  # end of this part
            speaking_s=20.0,  # copy the 0
            mean_word_confidence=0.9,  # copy the 9
        )  # end of delivery
        return transcript, delivery  # give back both


class SilentSpeech(AnalysisService):  # a stand-in that hears nothing
    def transcribe(self, audio_bytes: bytes):  # fake speech-to-text
        signals = ("speaking_pace", "long_pauses", "filler_words", "volume")  # the four measurements
        return Transcript(text="", duration_s=4.0, model="fake"), DeliveryReport(  # an empty text
            metrics=[DeliveryMetric(s, "not_available", note=NA) for s in signals]  # and no measured values
        )  # end of the returned result


def test_missing_file_is_rejected() -> None:  # test: missing file is rejected
    assert client.post(URL).status_code == 422  # check that client.post(URL).status_code equals 422


def test_empty_recording_is_rejected(monkeypatch, tmp_path) -> None:  # test: empty recording is rejected
    monkeypatch.setattr(analysis_routes, "service", AnalysisService(speech_model_dir=tmp_path / "no-model"))  # a service without a model
    response = upload(b"")  # send an empty file
    assert response.status_code == 422  # check that response.status_code equals 422
    assert "empty" in response.json()["detail"].lower()  # check that "empty" in response.json()["detail"].lower()


def test_undecodable_audio_is_rejected(monkeypatch) -> None:  # test: undecodable audio is rejected
    # Uses the real decoder (PyAV) but fails before the model is needed.
    response = upload(b"this is not audio at all" * 10)  # send something that is not sound
    assert response.status_code in (422, 503)  # check that response.status_code in (422
    if response.status_code == 422:  # was the file rejected?
        assert "decoded" in response.json()["detail"]  # check that "decoded" in response.json()["detail"]


def test_missing_model_returns_503(monkeypatch, tmp_path) -> None:  # test: missing model returns 503
    monkeypatch.setattr(analysis_routes, "service", AnalysisService(speech_model_dir=tmp_path / "no-model"))  # a service without a model
    response = upload(b"\x1aE\xdf\xa3 not really webm")  # send something that only looks like a recording
    assert response.status_code == 503  # check that response.status_code equals 503
    assert "not found" in response.json()["detail"]  # check that "not found" in response.json()["detail"]


def test_too_large_recording_returns_413(monkeypatch) -> None:  # test: too large recording returns 413
    monkeypatch.setattr(settings, "max_audio_upload_mb", 0)  # set the size limit to zero
    monkeypatch.setattr(analysis_routes, "service", FakeSpeech())  # use the fake speech service instead of the real model
    assert upload(b"x").status_code == 413  # check that upload(b"x").status_code equals 413


def test_transcript_response(monkeypatch) -> None:  # test: transcript response
    monkeypatch.setattr(analysis_routes, "service", FakeSpeech())  # use the fake speech service instead of the real model
    body = upload(b"fake audio").json()  # send a fake recording
    assert body["transcript"] == "I compare impact against effort."  # check that body["transcript"] equals "I compare impact against effort."
    assert body["speech_detected"] is True  # check that body["speech_detected"] is True
    assert body["processed_locally"] is True  # check that body["processed_locally"] is True
    assert body["duration_s"] == 3.5  # check that body["duration_s"] equals 3.5
    assert body["words"][1] == {"word": "compare", "start_s": 0.2, "end_s": 0.6}  # check that body["words"][1] equals {"word": "compare"
    assert "does not assess" in body["notice"]  # check that "does not assess" in body["notice"]


def test_no_speech_is_not_an_error(monkeypatch) -> None:  # test: no speech is not an error
    monkeypatch.setattr(analysis_routes, "service", SilentSpeech())  # use the fake service that hears nothing
    body = upload(b"fake audio").json()  # send a fake recording
    assert body["transcript"] == ""  # check that body["transcript"] equals ""
    assert body["speech_detected"] is False  # check that body["speech_detected"] is False


def test_delivery_measurements_returned(monkeypatch) -> None:  # test: delivery measurements returned
    monkeypatch.setattr(analysis_routes, "service", FakeSpeech())  # use the fake speech service instead of the real model
    delivery = upload(b"fake audio").json()["delivery"]  # send a recording and keep the measurements
    assert delivery["analysis_type"] == "measured_delivery"  # check that delivery["analysis_type"] equals "measured_delivery"
    by_signal = {m["signal"]: m for m in delivery["metrics"]}  # find each measurement by its name
    assert by_signal["speaking_pace"] == {  # check that by_signal["speaking_pace"] equals {
        "signal": "speaking_pace", "status": "measured", "value": 140, "unit": "words/min",  # the speaking speed value
        "note": "About 140 words per minute.", "details": {},  # its explanation and extra numbers
    }  # end of this part
    assert by_signal["filler_words"]["details"] == {"by_word": {"um": 2}}  # check that by_signal["filler_words"]["details"] equals {"by_word": {"um": 2}}
    # Never a made-up value when it could not be calculated.
    assert by_signal["volume"]["status"] == "not_available"  # check that by_signal["volume"]["status"] equals "not_available"
    assert by_signal["volume"]["value"] is None  # check that by_signal["volume"]["value"] is empty
    assert "do not indicate confidence" in delivery["notice"]  # check that "do not indicate confidence" in delivery["notice"]


def test_no_speech_gives_no_values(monkeypatch) -> None:  # test: no speech gives no values
    monkeypatch.setattr(analysis_routes, "service", SilentSpeech())  # use the fake service that hears nothing
    metrics = upload(b"fake audio").json()["delivery"]["metrics"]  # send a recording and keep the measurements
    assert {m["status"] for m in metrics} == {"not_available"}  # check that {m["status"] for m in metrics} equals {"not_available"}
    assert all(m["value"] is None for m in metrics)  # check that all(m["value"] is empty for m in metrics)


def test_filler_model_is_optional(tmp_path) -> None:  # test: filler model is optional
    import numpy as np  # load NumPy, for fast maths on lists of numbers

    from app.services.analysis_service import AnalysisService  # load AnalysisService from our own "analysis_service" file

    service = AnalysisService(filler_model_dir=tmp_path / "missing")  # a service without the filler model
    assert service._filler_events(np.zeros(16000, np.float32)) is None  # falls back to the transcript count
    (tmp_path / "broken").mkdir()  # make a folder
    (tmp_path / "broken" / "model.safetensors").write_bytes(b"not a model")  # put a broken model file in it
    assert AnalysisService(filler_model_dir=tmp_path / "broken")._filler_events(np.zeros(16000, np.float32)) is None  # check that the result is as expected
