import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server
from ie_models.common.types import AnswerScore, DeliveryMetric, DeliveryReport, KeyPointResult, Transcript  # load these names from our own "types" file

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.main import app  # load app from our own "main" file
from app.services.analysis_service import AnalysisService, AnswerScoringUnavailableError, InvalidAudioError  # load AnalysisService, AnswerScoringUnavailableError, InvalidAudioError from our own "analysis_service" file
from app.services.answer_jobs import AnswerJobQueue  # load AnswerJobQueue from our own "answer_jobs" file

URL = "/api/v1/analysis/answers"  # the address being tested
Q = "Explain database indexing and when an index can hurt performance."  # an example question
client = TestClient(app)  # a fake browser that talks to our server in the tests


class FakeService(AnalysisService):  # a stand-in that works without the real models
    def __init__(self, text: str = "Indexes speed up reads but slow down writes.", score_fails: bool = False):  # choose the fake answer text and if scoring should fail
        super().__init__()  # do the normal set-up first
        self.text, self.score_fails, self.questions, self.rubrics = text, score_fails, [], []  # keep the options and lists of what was asked

    def transcribe(self, audio_bytes: bytes):  # fake speech-to-text
        if audio_bytes == b"bad":  # treat the sound "bad" as broken
            raise InvalidAudioError("The recording could not be decoded.")  # stop with this error: invalid audio
        words = [(w, i * 0.3, i * 0.3 + 0.25) for i, w in enumerate(self.text.split())]  # give every word a made-up time
        delivery = DeliveryReport(metrics=[DeliveryMetric("filler_words", "measured", 1, "count", "1 filler word.")],  # a made-up filler word measurement
                                  speaking_s=3.0, mean_word_confidence=0.9)  # a made-up speaking time and confidence
        return Transcript(text=self.text, words=words, duration_s=3.5, language="en", model="fake"), delivery  # give back the fake text and measurements

    def score_answer(self, question: str, transcript: str, rubric=None) -> AnswerScore:  # fake answer scoring
        self.questions.append(question)  # remember the question
        self.rubrics.append(rubric)  # remember the key points
        if self.score_fails:  # should scoring fail in this test?
            raise AnswerScoringUnavailableError("models missing")  # stop with this error: answer scoring unavailable
        return AnswerScore(kind="technical", relevance=0.9, on_topic=True, completeness=0.5, depth=0.0, correctness=1.0,  # give back a made-up score
                           knowledge_level="intermediate",  # made-up level
                           key_points=[KeyPointResult("Indexes speed up reads.", "core", True, 0.97, 0.01, False, "It speeds up reads.")],  # one made-up key point
                           suggestions=[], model="fake")  # no tips

    def analyze_text_emotion(self, transcript: str):  # fake emotion model that is always missing
        from app.services.analysis_service import TextEmotionUnavailableError  # load TextEmotionUnavailableError from our own "analysis_service" file
        raise TextEmotionUnavailableError("emotion model missing")  # stop with this error: text emotion unavailable


def use(monkeypatch, service) -> AnswerJobQueue:  # use a queue with the given fake service
    q = AnswerJobQueue(service, start_worker=False)  # make a queue without a worker thread
    monkeypatch.setattr(analysis_routes, "jobs", q)  # replace the real queue
    return q  # give the queue back


def submit(data: bytes = b"audio", question: str = Q):  # send a fake recording
    return client.post(URL, files={"audio": ("answer.webm", data, "audio/webm")}, data={"question": question})  # send it like a browser would


def test_answer_is_queued_then_analysed(monkeypatch) -> None:  # test: answer is queued then analysed
    svc = FakeService()  # the fake service
    q = use(monkeypatch, svc)  # the test queue
    first, second = submit(), submit()  # send two answers
    assert first.status_code == 202 and first.json()["status"] == "queued"  # check that the result is as expected
    assert second.json()["answers_ahead"] == 1  # check that second.json()["answers_ahead"] equals 1
    job_id = first.json()["job_id"]  # the id of the first answer
    assert client.get(f"{URL}/{job_id}").json()["transcription"] is None  # check that client.get(f"{URL}/{job_id}").json()["transcription"] is empty
    q.run_pending()  # do the waiting analysis now
    body = client.get(f"{URL}/{job_id}").json()  # read the finished result
    assert body["status"] == "done" and body["step"] is None  # check that body["status"] equals "done" and body["step"] is empty
    assert body["transcription"]["transcript"].startswith("Indexes speed up reads")  # check that the result is as expected
    assert body["transcription"]["delivery"]["metrics"][0]["signal"] == "filler_words"  # check that the result is as expected
    assert body["answer_score"]["completeness"] == 0.5 and svc.questions == [Q, Q]  # check that the result is as expected
    assert body["text_emotion"] is None and "emotion model missing" in body["errors"]["text_emotion"]  # check that the result is as expected
    assert q._jobs[job_id].audio is None  # the recording is dropped after transcription


def test_failed_steps_are_reported_not_fatal(monkeypatch) -> None:  # test: failed steps are reported not fatal
    q = use(monkeypatch, FakeService(score_fails=True))  # a queue whose scoring fails
    bad, ok = submit(b"bad"), submit()  # send one broken and one good recording
    q.run_pending()  # do the waiting analysis now
    b = client.get(f"{URL}/{bad.json()['job_id']}").json()  # read the result of the broken one
    assert b["status"] == "error" and "could not be decoded" in b["errors"]["transcription"]  # check that the result is as expected
    o = client.get(f"{URL}/{ok.json()['job_id']}").json()  # read the result of the good one
    assert o["status"] == "done" and o["answer_score"] is None and "models missing" in o["errors"]["answer_score"]  # check that the result is as expected


def test_silent_answer_skips_scoring(monkeypatch) -> None:  # test: silent answer skips scoring
    q = use(monkeypatch, FakeService(text=""))  # a queue that hears no speech
    job_id = submit().json()["job_id"]  # send an answer and keep its id
    q.run_pending()  # do the waiting analysis now
    body = client.get(f"{URL}/{job_id}").json()  # read the result
    assert body["status"] == "done" and "No speech" in body["errors"]["answer_score"]  # check that the result is as expected


def test_validation_and_unknown_job(monkeypatch) -> None:  # test: validation and unknown job
    use(monkeypatch, FakeService())  # use the fake service
    assert submit(b"").status_code == 422  # check that submit(b"").status_code equals 422
    assert client.post(URL, files={"audio": ("a.webm", b"x", "audio/webm")}).status_code == 422  # no question
    assert client.get(f"{URL}/nope").status_code == 404  # check that client.get(f"{URL}/nope").status_code equals 404


def test_worker_thread_processes_jobs(monkeypatch) -> None:  # test: worker thread processes jobs
    import time  # load time tools, to measure how long things take
    q = AnswerJobQueue(FakeService())  # a queue with a real worker thread
    job = q.submit(b"audio", Q)  # send an answer
    for _ in range(100):  # wait at most 100 short times
        if q.get(job.id)[0].status == "done":  # is the job finished?
            break  # stop the loop
        time.sleep(0.02)  # wait 0.02 seconds
    assert q.get(job.id)[0].status == "done"  # check that q.get(job.id)[0].status equals "done"


def test_warm_up_loads_each_model_and_tolerates_failures() -> None:  # test: warm up loads each model and tolerates failures
    svc = FakeService()  # the fake service
    calls = []  # collects the calls
    svc.transcribe = lambda audio: calls.append(("stt", len(audio))) or FakeService().transcribe(audio)  # note every speech-to-text call
    AnswerJobQueue(svc, start_worker=False).warm_up()  # text emotion raises in FakeService: only logged
    assert calls and calls[0][0] == "stt" and calls[0][1] > 32000 and svc.questions  # check that the result is as expected


def test_generated_question_key_points_are_used_for_scoring(monkeypatch) -> None:  # test: generated question key points are used for scoring
    svc = FakeService()  # the fake service
    q = use(monkeypatch, svc)  # the test queue
    points = {"kind": "technical", "core": ["A cache stores results.", "Cached data expires."], "advanced": []}  # made-up key points
    res = client.post(URL, files={"audio": ("answer.webm", b"audio", "audio/webm")},  # send an answer
                      data={"question": "How did you use Redis?", "key_points": json.dumps(points)})  # together with the key points
    assert res.status_code == 202  # check that res.status_code equals 202
    q.run_pending()  # do the waiting analysis now
    assert svc.rubrics == [{**points, "follow_up": False}]  # check that svc.rubrics equals [{**points
    bad = client.post(URL, files={"audio": ("answer.webm", b"audio", "audio/webm")},  # send an answer again
                      data={"question": "How did you use Redis?", "key_points": '{"kind": "technical", "core": []}'})  # with key points that are not valid
    assert bad.status_code == 422  # check that bad.status_code equals 422
