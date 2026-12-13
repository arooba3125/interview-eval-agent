import json
from fastapi.testclient import TestClient
from ie_models.common.types import AnswerScore, DeliveryMetric, DeliveryReport, KeyPointResult, Transcript

from app.api.v1.routes import analysis as analysis_routes
from app.main import app
from app.services.analysis_service import AnalysisService, AnswerScoringUnavailableError, InvalidAudioError
from app.services.answer_jobs import AnswerJobQueue

URL = "/api/v1/analysis/answers"
Q = "Explain database indexing and when an index can hurt performance."
client = TestClient(app)


class FakeService(AnalysisService):
    def __init__(self, text: str = "Indexes speed up reads but slow down writes.", score_fails: bool = False):
        super().__init__()
        self.text, self.score_fails, self.questions, self.rubrics = text, score_fails, [], []

    def transcribe(self, audio_bytes: bytes):
        if audio_bytes == b"bad":
            raise InvalidAudioError("The recording could not be decoded.")
        words = [(w, i * 0.3, i * 0.3 + 0.25) for i, w in enumerate(self.text.split())]
        delivery = DeliveryReport(metrics=[DeliveryMetric("filler_words", "measured", 1, "count", "1 filler word.")],
                                  speaking_s=3.0, mean_word_confidence=0.9)
        return Transcript(text=self.text, words=words, duration_s=3.5, language="en", model="fake"), delivery

    def score_answer(self, question: str, transcript: str, rubric=None) -> AnswerScore:
        self.questions.append(question)
        self.rubrics.append(rubric)
        if self.score_fails:
            raise AnswerScoringUnavailableError("models missing")
        return AnswerScore(kind="technical", relevance=0.9, on_topic=True, completeness=0.5, depth=0.0, correctness=1.0,
                           knowledge_level="intermediate",
                           key_points=[KeyPointResult("Indexes speed up reads.", "core", True, 0.97, 0.01, False, "It speeds up reads.")],
                           suggestions=[], model="fake")

    def analyze_text_emotion(self, transcript: str):
        from app.services.analysis_service import TextEmotionUnavailableError
        raise TextEmotionUnavailableError("emotion model missing")


def use(monkeypatch, service) -> AnswerJobQueue:
    q = AnswerJobQueue(service, start_worker=False)
    monkeypatch.setattr(analysis_routes, "jobs", q)
    return q


def submit(data: bytes = b"audio", question: str = Q):
    return client.post(URL, files={"audio": ("answer.webm", data, "audio/webm")}, data={"question": question})


def test_answer_is_queued_then_analysed(monkeypatch) -> None:
    svc = FakeService()
    q = use(monkeypatch, svc)
    first, second = submit(), submit()
    assert first.status_code == 202 and first.json()["status"] == "queued"
    assert second.json()["answers_ahead"] == 1
    job_id = first.json()["job_id"]
    assert client.get(f"{URL}/{job_id}").json()["transcription"] is None
    q.run_pending()
    body = client.get(f"{URL}/{job_id}").json()
    assert body["status"] == "done" and body["step"] is None
    assert body["transcription"]["transcript"].startswith("Indexes speed up reads")
    assert body["transcription"]["delivery"]["metrics"][0]["signal"] == "filler_words"
    assert body["answer_score"]["completeness"] == 0.5 and svc.questions == [Q, Q]
    assert body["text_emotion"] is None and "emotion model missing" in body["errors"]["text_emotion"]
    assert q._jobs[job_id].audio is None  # the recording is dropped after transcription


def test_failed_steps_are_reported_not_fatal(monkeypatch) -> None:
    q = use(monkeypatch, FakeService(score_fails=True))
    bad, ok = submit(b"bad"), submit()
    q.run_pending()
    b = client.get(f"{URL}/{bad.json()['job_id']}").json()
    assert b["status"] == "error" and "could not be decoded" in b["errors"]["transcription"]
    o = client.get(f"{URL}/{ok.json()['job_id']}").json()
    assert o["status"] == "done" and o["answer_score"] is None and "models missing" in o["errors"]["answer_score"]


def test_silent_answer_skips_scoring(monkeypatch) -> None:
    q = use(monkeypatch, FakeService(text=""))
    job_id = submit().json()["job_id"]
    q.run_pending()
    body = client.get(f"{URL}/{job_id}").json()
    assert body["status"] == "done" and "No speech" in body["errors"]["answer_score"]


def test_validation_and_unknown_job(monkeypatch) -> None:
    use(monkeypatch, FakeService())
    assert submit(b"").status_code == 422
    assert client.post(URL, files={"audio": ("a.webm", b"x", "audio/webm")}).status_code == 422  # no question
    assert client.get(f"{URL}/nope").status_code == 404


def test_worker_thread_processes_jobs(monkeypatch) -> None:
    import time
    q = AnswerJobQueue(FakeService())
    job = q.submit(b"audio", Q)
    for _ in range(100):
        if q.get(job.id)[0].status == "done":
            break
        time.sleep(0.02)
    assert q.get(job.id)[0].status == "done"


def test_warm_up_loads_each_model_and_tolerates_failures() -> None:
    svc = FakeService()
    calls = []
    svc.transcribe = lambda audio: calls.append(("stt", len(audio))) or FakeService().transcribe(audio)
    AnswerJobQueue(svc, start_worker=False).warm_up()  # text emotion raises in FakeService: only logged
    assert calls and calls[0][0] == "stt" and calls[0][1] > 32000 and svc.questions


def test_generated_question_key_points_are_used_for_scoring(monkeypatch) -> None:
    svc = FakeService()
    q = use(monkeypatch, svc)
    points = {"kind": "technical", "core": ["A cache stores results.", "Cached data expires."], "advanced": []}
    res = client.post(URL, files={"audio": ("answer.webm", b"audio", "audio/webm")},
                      data={"question": "How did you use Redis?", "key_points": json.dumps(points)})
    assert res.status_code == 202
    q.run_pending()
    assert svc.rubrics == [{**points, "follow_up": False}]
    bad = client.post(URL, files={"audio": ("answer.webm", b"audio", "audio/webm")},
                      data={"question": "How did you use Redis?", "key_points": '{"kind": "technical", "core": []}'})
    assert bad.status_code == 422
