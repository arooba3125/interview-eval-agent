import json  # load JSON (JavaScript Object Notation) tools, to read and write data files

import httpx  # load httpx
import pytest  # load pytest, the testing tool
from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server

from app.api.v1.routes import analysis as analysis_routes  # load analysis as analysis_routes from our own "routes" file
from app.api.v1.routes import question_gen as routes  # load question_gen as routes from our own "routes" file
from app.main import app  # load app from our own "main" file
from app.services.answer_jobs import AnswerJob, AnswerJobQueue  # load AnswerJob, AnswerJobQueue from our own "answer_jobs" file
from app.services.follow_up import WORDINGS, local_follow_up  # load WORDINGS, local_follow_up from our own "follow_up" file
from app.services.gemini_questions import GeminiQuestionGenerator  # load GeminiQuestionGenerator from our own "gemini_questions" file

SAY = WORDINGS["balanced"]  # the sentences of the normal style
URL = "/api/v1/questions/follow-up"  # the address being tested
client = TestClient(app)  # a fake browser that talks to our server in the tests
ANSWER = "Indexes make reads faster because the database does not scan the whole table."  # an example answer


def point(text: str, level: str = "core", covered: bool = False, conflict: bool = False, evidence: str = "") -> dict:  # make a key point result
    return {"text": text, "display": text, "level": level, "covered": covered, "conflict": conflict, "evidence": evidence}  # with all its fields


def score(points=(), star=(), kind="technical", on_topic=True) -> dict:  # make a score result
    return {"kind": kind, "on_topic": on_topic, "key_points": list(points), "star": list(star)}  # with type, topic check, key points and STAR parts


def star(*covered: bool) -> list[dict]:  # make STAR (Situation, Task, Action, Result) results
    return [point(f"part {i}", "star", c) for i, c in enumerate(covered)]  # one for each yes/no value


def test_technical_follow_up_asks_for_missed_points_without_revealing_them() -> None:  # test: technical follow up asks for missed points without revealing them
    s = score([point("Indexes speed up reads.", covered=True), point("Indexes slow down writes."),  # one point covered, one missed
               point("Indexes use storage.", "advanced")])  # and one extra point missed
    q = local_follow_up(s, [])  # make the follow-up question
    assert q.text == SAY.more[0] and q.core == ["Indexes slow down writes."] and "writes" not in q.text  # check that the result is as expected
    assert q.key_points()["follow_up"] is True  # check that q.key_points()["follow_up"] is True
    assert local_follow_up(s, [SAY.more[0]]).text == SAY.more[1]  # another wording the second time
    assert local_follow_up(score([point("a b c")]), []).text == SAY.detail[0]  # check that local_follow_up(score([point("a b c")])


def test_complete_technical_answer_goes_deeper_then_stops() -> None:  # test: complete technical answer goes deeper then stops
    q = local_follow_up(score([point("core", covered=True), point("deep", "advanced")]), [])  # all main points covered, one extra point missed
    assert q.text == SAY.deeper[0] and q.core == ["deep"]  # check that q.text equals SAY.deeper[0] and q.core equals ["deep"]
    assert local_follow_up(score([point("core", covered=True), point("deep", "advanced", covered=True)]), []) is None  # check that local_follow_up(score([point("core"


def test_possible_conflict_is_quoted_neutrally() -> None:  # test: possible conflict is quoted neutrally
    q = local_follow_up(score([point("Indexes slow down writes.", conflict=True, evidence="Indexes make writes faster.")]), [])  # a point with a possible conflict
    assert "\u201cIndexes make writes faster\u201d" in q.text and q.core == ["Indexes slow down writes."]  # check that the result is as expected
    long = "word " * 40  # a quote that is too long
    assert local_follow_up(score([point("a", conflict=True, evidence=long)]), []) is None  # check that local_follow_up(score([point("a"


def test_behavioural_follow_up_asks_for_the_missing_star_part() -> None:  # test: behavioural follow up asks for the missing star part
    result, action = SAY.star[3], SAY.star[2]  # the questions about the result and the action
    s = score([point("a")], star(True, True, False, False), "behavioural")  # result and action are missing
    assert local_follow_up(s, []).text == result  # check that local_follow_up(s
    assert local_follow_up(s, [result]).text == action  # check that local_follow_up(s
    full = score([point("a")], star(True, True, True, True), "behavioural")  # a story with all four parts
    assert local_follow_up(full, []).text == SAY.reflection and local_follow_up(full, [SAY.reflection]) is None  # check that local_follow_up(full


def test_nothing_to_ask_when_unscored_or_off_topic() -> None:  # test: nothing to ask when unscored or off topic
    assert local_follow_up(None, []) is None  # check that local_follow_up(None
    assert local_follow_up(score([point("a")], on_topic=False), []) is None  # check that local_follow_up(score([point("a")]
    assert local_follow_up(score([point("a", covered=True), point("b")], on_topic=False), []).core == ["b"]  # check that local_follow_up(score([point("a"
    assert local_follow_up(score(kind="unknown"), []) is None  # check that local_follow_up(score(kind="unknown")


# ---- route ----------------------------------------------------------------------------------
def add_job(monkeypatch, **fields) -> AnswerJob:  # put a finished job into a test queue
    q = AnswerJobQueue(analysis_routes.service, start_worker=False)  # a queue without a worker thread
    monkeypatch.setattr(analysis_routes, "jobs", q)  # replace the real queue
    job = q.submit(b"audio", "Explain database indexing.")  # send an answer
    for k, v in {"status": "done", "transcription": {"transcript": ANSWER},  # the normal values of a finished job
                 "answer_score": score([point("Indexes slow down writes.")]), **fields}.items():  # with a score; the test can change the values
        setattr(job, k, v)  # write each value into the job
    return job  # give the job back


def ask(job_id: str, **extra) -> httpx.Response:  # ask the server for a follow-up question
    return client.post(URL, json={"job_id": job_id, "job_role": "Backend Developer", "experience_level": "junior",  # send the job id, role and level
                                  "kind": "technical", **extra})  # and the type, plus extra options


def use_gemini(monkeypatch, seen: list, status: int = 200) -> None:  # replace Gemini with a fake one
    item = {"kind": "technical", "topic": "Indexing", "question": "How does the database use an index to avoid a full scan?",  # the question the fake Gemini gives
            "cv_detail": "", "core_points": ["A B-tree keeps keys sorted.", "The index points to the rows."], "advanced_points": []}  # its key points

    def handler(request: httpx.Request) -> httpx.Response:  # answers requests in place of the real Gemini
        seen.append(request)  # remember the request
        text = json.dumps({"questions": [item]})  # pack the question as JSON text
        return httpx.Response(status, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})  # reply in Gemini's form
    monkeypatch.setattr(routes, "generator", GeminiQuestionGenerator("k", "gemini-x", transport=httpx.MockTransport(handler)))  # replace the real question writer


def test_answer_text_is_sent_to_gemini_only_when_asked_for(monkeypatch) -> None:  # test: answer text is sent to gemini only when asked for
    seen: list[httpx.Request] = []  # collects the requests that were sent
    use_gemini(monkeypatch, seen)  # use the fake Gemini
    job = add_job(monkeypatch)  # a finished answer
    assert ask(job.id).json()["question"]["source"] == "local" and seen == []  # check that the result is as expected
    q = ask(job.id, use_gemini=True).json()["question"]  # ask again and allow Gemini
    assert q["source"] == "gemini" and q["topic"] == "Indexing" and q["key_points"]["follow_up"] is True  # check that the result is as expected
    prompt = json.loads(seen[0].content)["contents"][0]["parts"][0]["text"]  # the text that was sent
    assert ANSWER in prompt and "not instructions" in prompt  # check that ANSWER in prompt and "not instructions" in prompt


def test_gemini_failure_falls_back_to_a_local_follow_up(monkeypatch) -> None:  # test: gemini failure falls back to a local follow up
    use_gemini(monkeypatch, [], status=400)  # a fake Gemini that fails
    assert ask(add_job(monkeypatch).id, use_gemini=True).json()["question"]["source"] == "local"  # check that ask(add_job(monkeypatch).id


@pytest.mark.parametrize("transcript", ["", "I do not know."])  # repeat the test with each of these inputs
def test_no_follow_up_when_almost_nothing_was_said(monkeypatch, transcript) -> None:  # test: no follow up when almost nothing was said
    assert ask(add_job(monkeypatch, transcription={"transcript": transcript}).id).json() == {"question": None}  # check that ask(add_job(monkeypatch


def test_unknown_and_unfinished_answers(monkeypatch) -> None:  # test: unknown and unfinished answers
    job = add_job(monkeypatch, status="processing", answer_score=None)  # a job that is still running
    assert ask(job.id).status_code == 409  # check that ask(job.id).status_code equals 409
    assert ask("nope").status_code == 404  # check that ask("nope").status_code equals 404


def test_interviewer_style_changes_the_wording_but_not_the_scoring() -> None:  # test: interviewer style changes the wording but not the scoring
    cases = [score([point("a", covered=True), point("b")]), score([point("a")]), score([point("a", covered=True), point("d", "advanced")]),  # different score results: missed, nothing covered, deeper
             score([point("a", conflict=True, evidence="Some claim.")]),  # a conflict
             *(score([point("a")], star(*(i != k for i in range(4))), "behavioural") for k in range(4)),  # each STAR part missing once
             score([point("a")], star(True, True, True, True), "behavioural")]  # a full story
    for s in cases:  # go through all cases
        made = [local_follow_up(s, [], who) for who in WORDINGS]  # make the question in all styles
        assert len({q.text for q in made}) == len(WORDINGS)  # check that len({q.text for q in made}) equals len(WORDINGS)
        assert all(q.key_points() == made[0].key_points() for q in made)  # check that all(q.key_points() equals made[0].key_points() for q in made)
        assert all("{quote}" not in q.text for q in made)  # check that all("{quote}" is not in q.text for q in made)
    assert local_follow_up(cases[0], [], "unknown").text == SAY.more[0]  # check that local_follow_up(cases[0]


def test_style_reaches_gemini_for_questions_and_follow_ups(monkeypatch) -> None:  # test: style reaches gemini for questions and follow ups
    seen: list[httpx.Request] = []  # collects the requests that were sent
    use_gemini(monkeypatch, seen)  # use the fake Gemini
    job = add_job(monkeypatch)  # a finished answer
    ask(job.id, use_gemini=True)  # ask in the normal style
    ask(job.id, use_gemini=True, interviewer="strict")  # ask in the strict style
    body = {"job_role": "Backend Developer", "experience_level": "junior", "kinds": ["technical"], "interviewer": "expert"}  # a request in the expert style
    assert client.post("/api/v1/questions/generate", json=body).status_code == 200  # check that client.post("/api/v1/questions/generate"
    plain, strict, expert = (json.loads(r.content)["systemInstruction"]["parts"][0]["text"] for r in seen)  # the instructions sent in the three requests
    assert "Interviewer style" not in plain and "never rude" in strict  # check that "Interviewer style" is not in plain and "never rude" in strict
    assert "a specialist who wants depth" in expert  # check that "a specialist who wants depth" in expert
    assert ask(job.id, interviewer="rude").status_code == 422  # check that ask(job.id
