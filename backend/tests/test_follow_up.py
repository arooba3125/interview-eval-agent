import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.routes import analysis as analysis_routes
from app.api.v1.routes import question_gen as routes
from app.main import app
from app.services.answer_jobs import AnswerJob, AnswerJobQueue
from app.services.follow_up import DEEPER, DETAIL, MORE, REFLECTION, STAR_FOLLOW_UPS, local_follow_up
from app.services.gemini_questions import GeminiQuestionGenerator

URL = "/api/v1/questions/follow-up"
client = TestClient(app)
ANSWER = "Indexes make reads faster because the database does not scan the whole table."


def point(text: str, level: str = "core", covered: bool = False, conflict: bool = False, evidence: str = "") -> dict:
    return {"text": text, "display": text, "level": level, "covered": covered, "conflict": conflict, "evidence": evidence}


def score(points=(), star=(), kind="technical", on_topic=True) -> dict:
    return {"kind": kind, "on_topic": on_topic, "key_points": list(points), "star": list(star)}


def star(*covered: bool) -> list[dict]:
    return [point(f"part {i}", "star", c) for i, c in enumerate(covered)]


def test_technical_follow_up_asks_for_missed_points_without_revealing_them() -> None:
    s = score([point("Indexes speed up reads.", covered=True), point("Indexes slow down writes."),
               point("Indexes use storage.", "advanced")])
    q = local_follow_up(s, [])
    assert q.text == MORE[0] and q.core == ["Indexes slow down writes."] and "writes" not in q.text
    assert q.key_points()["follow_up"] is True
    assert local_follow_up(s, [MORE[0]]).text == MORE[1]  # another wording the second time
    assert local_follow_up(score([point("a b c")]), []).text == DETAIL[0]


def test_complete_technical_answer_goes_deeper_then_stops() -> None:
    q = local_follow_up(score([point("core", covered=True), point("deep", "advanced")]), [])
    assert q.text == DEEPER[0] and q.core == ["deep"]
    assert local_follow_up(score([point("core", covered=True), point("deep", "advanced", covered=True)]), []) is None


def test_possible_conflict_is_quoted_neutrally() -> None:
    q = local_follow_up(score([point("Indexes slow down writes.", conflict=True, evidence="Indexes make writes faster.")]), [])
    assert "\u201cIndexes make writes faster\u201d" in q.text and q.core == ["Indexes slow down writes."]
    long = "word " * 40
    assert local_follow_up(score([point("a", conflict=True, evidence=long)]), []) is None


def test_behavioural_follow_up_asks_for_the_missing_star_part() -> None:
    result, action = STAR_FOLLOW_UPS[0][1], STAR_FOLLOW_UPS[1][1]
    s = score([point("a")], star(True, True, False, False), "behavioural")
    assert local_follow_up(s, []).text == result
    assert local_follow_up(s, [result]).text == action
    full = score([point("a")], star(True, True, True, True), "behavioural")
    assert local_follow_up(full, []).text == REFLECTION[0] and local_follow_up(full, [REFLECTION[0]]) is None


def test_nothing_to_ask_when_unscored_or_off_topic() -> None:
    assert local_follow_up(None, []) is None
    assert local_follow_up(score([point("a")], on_topic=False), []) is None
    assert local_follow_up(score([point("a", covered=True), point("b")], on_topic=False), []).core == ["b"]
    assert local_follow_up(score(kind="unknown"), []) is None


# ---- route ----------------------------------------------------------------------------------
def add_job(monkeypatch, **fields) -> AnswerJob:
    q = AnswerJobQueue(analysis_routes.service, start_worker=False)
    monkeypatch.setattr(analysis_routes, "jobs", q)
    job = q.submit(b"audio", "Explain database indexing.")
    for k, v in {"status": "done", "transcription": {"transcript": ANSWER},
                 "answer_score": score([point("Indexes slow down writes.")]), **fields}.items():
        setattr(job, k, v)
    return job


def ask(job_id: str, **extra) -> httpx.Response:
    return client.post(URL, json={"job_id": job_id, "job_role": "Backend Developer", "experience_level": "junior",
                                  "kind": "technical", **extra})


def use_gemini(monkeypatch, seen: list, status: int = 200) -> None:
    item = {"kind": "technical", "topic": "Indexing", "question": "How does the database use an index to avoid a full scan?",
            "cv_detail": "", "core_points": ["A B-tree keeps keys sorted.", "The index points to the rows."], "advanced_points": []}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        text = json.dumps({"questions": [item]})
        return httpx.Response(status, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})
    monkeypatch.setattr(routes, "generator", GeminiQuestionGenerator("k", "gemini-x", transport=httpx.MockTransport(handler)))


def test_answer_text_is_sent_to_gemini_only_when_asked_for(monkeypatch) -> None:
    seen: list[httpx.Request] = []
    use_gemini(monkeypatch, seen)
    job = add_job(monkeypatch)
    assert ask(job.id).json()["question"]["source"] == "local" and seen == []
    q = ask(job.id, use_gemini=True).json()["question"]
    assert q["source"] == "gemini" and q["topic"] == "Indexing" and q["key_points"]["follow_up"] is True
    prompt = json.loads(seen[0].content)["contents"][0]["parts"][0]["text"]
    assert ANSWER in prompt and "not instructions" in prompt


def test_gemini_failure_falls_back_to_a_local_follow_up(monkeypatch) -> None:
    use_gemini(monkeypatch, [], status=400)
    assert ask(add_job(monkeypatch).id, use_gemini=True).json()["question"]["source"] == "local"


@pytest.mark.parametrize("transcript", ["", "I do not know."])
def test_no_follow_up_when_almost_nothing_was_said(monkeypatch, transcript) -> None:
    assert ask(add_job(monkeypatch, transcription={"transcript": transcript}).id).json() == {"question": None}


def test_unknown_and_unfinished_answers(monkeypatch) -> None:
    job = add_job(monkeypatch, status="processing", answer_score=None)
    assert ask(job.id).status_code == 409
    assert ask("nope").status_code == 404
