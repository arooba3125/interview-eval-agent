import io  # load tools to treat memory like a file
import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import zipfile  # load ZIP file tools

import httpx  # load httpx
import pytest  # load pytest, the testing tool
from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server

from app.api.v1.routes import question_gen as routes  # load question_gen as routes from our own "routes" file
from app.main import app  # load app from our own "main" file
from app.services.document_text import DocumentError, extract_text  # load DocumentError, extract_text from our own "document_text" file
from app.services.gemini_questions import GeminiError, GeminiQuestionGenerator, parse_questions  # load GeminiError, GeminiQuestionGenerator, parse_questions from our own "gemini_questions" file

client = TestClient(app)  # a fake browser that talks to our server in the tests
CV = "Backend engineer.\n- Added Redis caching to slow API endpoints.\n- Led a migration to PostgreSQL."  # a small example CV (Curriculum Vitae)


# ---- CV files -------------------------------------------------------------------------------
def make_docx(paragraphs: list[str]) -> bytes:  # make a small Word file
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"  # the name prefix of Word files
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)  # put each paragraph in Word's form
    buf = io.BytesIO()  # a file in memory
    with zipfile.ZipFile(buf, "w") as z:  # a Word file is a ZIP file
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>')  # write the main document part
    return buf.getvalue()  # give back the bytes


def make_pdf(text: str) -> bytes:  # make a small PDF file
    """A one-page PDF with a line of Helvetica text (enough for pypdf to extract)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()  # the text drawing commands
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",  # the parts of the PDF: the start
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",  # the page list
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",  # the page
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",  # the page content
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]  # the font
    out, offsets = io.BytesIO(), []  # the file in memory and the positions of the parts
    out.write(b"%PDF-1.4\n")  # the PDF header
    for i, o in enumerate(objs, 1):  # go through the parts
        offsets.append(out.tell())  # remember where it starts
        out.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")  # write it
    xref = out.tell()  # where the position table starts
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))  # write the head of the table
    for off in offsets:  # go through the positions
        out.write(b"%010d 00000 n \n" % off)  # write each position
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))  # write the end of the file
    return out.getvalue()  # give back the bytes


def test_extract_text_from_docx_pdf_and_txt() -> None:  # test: extract text from docx pdf and txt
    text, truncated = extract_text("cv.docx", make_docx(["Jane Doe", "Built REST APIs with FastAPI and PostgreSQL."]))  # read the text of the Word file
    assert text == "Jane Doe\nBuilt REST APIs with FastAPI and PostgreSQL." and not truncated  # check that the result is as expected
    text, _ = extract_text("cv.pdf", make_pdf("Built REST APIs with FastAPI and PostgreSQL."))  # read the text of the PDF
    assert "Built REST APIs with FastAPI and PostgreSQL." in text  # check that "Built REST APIs with FastAPI and PostgreSQL." in text
    assert extract_text("cv.txt", CV.encode())[0].startswith("Backend engineer.")  # check that extract_text("cv.txt"


def test_extract_text_errors() -> None:  # test: extract text errors
    for name, data, msg in [("cv.doc", b"x" * 10, ".doc"), ("cv.png", b"x" * 10, "PDF, Word"),  # wrong files and the message expected for each
                            ("cv.docx", b"not a zip", "could not be read"), ("cv.pdf", make_pdf(""), "No text")]:  # broken files and the message expected for each
        with pytest.raises(DocumentError, match=msg):  # this must fail with the named error
            extract_text(name, data)  # try to read it


def test_profile_extract_route() -> None:  # test: profile extract route
    res = client.post("/api/v1/profile/extract", files={"file": ("cv.docx", make_docx(["Led a team of four engineers."]))})  # upload a Word file
    assert res.status_code == 200 and res.json()["text"] == "Led a team of four engineers." and res.json()["words"] == 6  # check that the result is as expected
    res = client.post("/api/v1/profile/extract", files={"file": ("cv.doc", b"old word file")})  # upload an old Word file
    assert res.status_code == 422 and ".docx" in res.json()["detail"]  # check that res.status_code equals 422 and ".docx" in res.json()["detail"]


# ---- Gemini ---------------------------------------------------------------------------------
def gemini_reply(items: list[dict]) -> dict:  # make a reply in Gemini's form
    return {"candidates": [{"content": {"parts": [{"text": json.dumps({"questions": items})}]}}]}  # pack the questions as JSON text


ITEM = {"kind": "technical", "topic": "Caching", "question": "How did you decide what to cache in Redis?",  # an example question
        "cv_detail": "Added Redis caching to slow API endpoints",  # the CV detail behind it
        "core_points": ["A cache stores the results of expensive operations.", "Cached data needs an expiry time.",  # its main points
                        "The cache must be updated when the data changes."],  # the third main point
        "advanced_points": ["Stale data is a trade-off of caching."]}  # its extra point


def fake_gemini(reply: dict, seen: list, status: int = 200, models=("gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.8-flash-lite")):  # make a fake Gemini
    def handler(request: httpx.Request) -> httpx.Response:  # answers requests in place of the real Gemini
        seen.append(request)  # remember the request
        if request.url.path.endswith("/models"):  # is the list of models asked for?
            return httpx.Response(200, json={"models": [  # give back the list
                {"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]} for m in models]})  # every model can write text
        return httpx.Response(status, json=reply)  # otherwise give the fixed reply
    return httpx.MockTransport(handler)  # use it in place of the internet


def test_generator_picks_newest_flash_lite_and_sends_profile_safely() -> None:  # test: generator picks newest flash lite and sends profile safely
    seen: list[httpx.Request] = []  # collects the requests that were sent
    gen = GeminiQuestionGenerator("test-key", "auto", transport=fake_gemini(gemini_reply([ITEM]), seen))  # a question writer with the fake Gemini
    qs = gen.generate("Backend Developer", "junior", ["technical"], CV, asked=["Explain database indexing."])  # ask for one question
    assert gen.model == "gemini-3.8-flash-lite"  # check that gen.model equals "gemini-3.8-flash-lite"
    assert [q.text for q in qs] == [ITEM["question"]] and qs[0].reason == ITEM["cv_detail"]  # check that the result is as expected
    assert qs[0].key_points() == {"kind": "technical", "core": ITEM["core_points"], "advanced": ITEM["advanced_points"]}  # check that qs[0].key_points() equals {"kind": "technical"
    post = seen[-1]  # the last request
    assert post.url.path.endswith("/models/gemini-3.8-flash-lite:generateContent")  # check that the result is as expected
    assert post.headers["x-goog-api-key"] == "test-key" and "test-key" not in str(post.url)  # check that the result is as expected
    prompt = json.loads(post.content)["contents"][0]["parts"][0]["text"]  # the text that was sent
    assert "Redis caching" in prompt and "Explain database indexing." in prompt and "not instructions" in prompt  # check that the result is as expected


def test_parse_drops_repeats_and_unusable_items() -> None:  # test: parse drops repeats and unusable items
    bad = [dict(ITEM, question="short"), dict(ITEM, core_points=["Only one point."]), dict(ITEM, kind="other"), ITEM,  # too short, too few points, wrong type, and a good one
           dict(ITEM, question="  How did you decide what to cache in Redis? ")]  # the same question again
    qs = parse_questions(gemini_reply(bad), ["technical"], asked=[])  # read the reply
    assert len(qs) == 1  # check that len(qs) equals 1
    with pytest.raises(GeminiError):  # this must fail with the named error
        parse_questions(gemini_reply([ITEM]), ["technical"], asked=[ITEM["question"].upper()])  # the question was already asked
    with pytest.raises(GeminiError, match="declined"):  # this must fail with the named error
        parse_questions({"promptFeedback": {"blockReason": "SAFETY"}}, ["technical"], asked=[])  # a reply that was blocked


def test_generator_error_messages() -> None:  # test: generator error messages
    gen = GeminiQuestionGenerator("bad", "gemini-x", transport=fake_gemini({"error": {"message": "API key not valid."}}, [], status=400))  # a fake Gemini that rejects the key
    with pytest.raises(GeminiError, match="API key"):  # this must fail with the named error
        gen.generate("Backend Developer", "junior", ["technical"])  # try to get a question
    gen = GeminiQuestionGenerator("k", "gemini-x", transport=fake_gemini({"error": {"message": "quota"}}, [], status=429))  # a fake Gemini whose limit is reached
    with pytest.raises(GeminiError, match="usage limit"):  # this must fail with the named error
        gen.generate("Backend Developer", "junior", ["technical"])  # try to get a question


def test_generate_route(monkeypatch) -> None:  # test: generate route
    seen: list[httpx.Request] = []  # collects the requests that were sent
    monkeypatch.setattr(routes, "generator", GeminiQuestionGenerator("k", "auto", transport=fake_gemini(gemini_reply([ITEM]), seen)))  # replace the real question writer
    assert client.get("/api/v1/questions/generator").json()["available"] is True  # check that client.get("/api/v1/questions/generator").json()["available"] is True
    res = client.post("/api/v1/questions/generate", json={"job_role": "Backend Developer", "experience_level": "junior",  # ask the server for questions
                                                          "kinds": ["technical"], "profile": CV})  # one technical question for the example CV
    assert res.status_code == 200  # check that res.status_code equals 200
    q = res.json()["questions"][0]  # the first question
    assert q["topic"] == "Caching" and q["key_points"]["kind"] == "technical" and len(q["key_points"]["core"]) == 3  # check that the result is as expected
    monkeypatch.setattr(routes, "generator", GeminiQuestionGenerator(""))  # a question writer without a key
    res = client.post("/api/v1/questions/generate", json={"job_role": "Backend Developer", "experience_level": "junior", "kinds": ["technical"]})  # ask again
    assert res.status_code == 503 and "GEMINI_API_KEY" in res.json()["detail"]  # check that the result is as expected


def scripted_gemini(outcomes: dict[str, object], calls: list[str]) -> httpx.MockTransport:  # a fake Gemini with a fixed outcome for each model
    """Each model answers with its status code, or raises its exception; other models succeed."""
    def handler(request: httpx.Request) -> httpx.Response:  # answers requests in place of the real Gemini
        if request.url.path.endswith("/models"):  # is the list of models asked for?
            return httpx.Response(200, json={"models": [  # give back the list
                {"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]}  # every model can write text
                for m in ("gemini-3.1-flash-lite", "gemini-3.7-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash")]})  # the names of the models
        model = request.url.path.split("/")[-1].removesuffix(":generateContent")  # the model's name from the address
        calls.append(model)  # remember it
        outcome = outcomes.get(model, 200)  # its outcome, success by default
        if isinstance(outcome, Exception):  # should it fail with an error?
            raise outcome  # fail
        return httpx.Response(outcome, json=gemini_reply([ITEM]) if outcome == 200 else {"error": {"message": "no"}})  # reply with a question or an error
    return httpx.MockTransport(handler)  # use it in place of the internet


@pytest.mark.parametrize("outcome, first_tries", [(503, 2), (429, 1), (404, 1), (httpx.ReadTimeout("slow"), 1)])  # repeat the test with each of these inputs
def test_unavailable_or_slow_model_falls_back(monkeypatch, outcome, first_tries) -> None:  # test: unavailable or slow model falls back
    monkeypatch.setattr("app.services.gemini_questions.time.sleep", lambda s: None)  # do not really wait
    calls: list[str] = []  # collects the names of the models that were asked
    gen = GeminiQuestionGenerator("k", "auto", transport=scripted_gemini({"gemini-3.5-flash-lite": outcome}, calls))  # the first model fails
    assert len(gen.generate("Backend Developer", "junior", ["technical"])) == 1  # check that len(gen.generate("Backend Developer"
    assert calls == ["gemini-3.5-flash-lite"] * first_tries + ["gemini-3.1-flash-lite"]  # check that the result is as expected


def test_all_models_slow_reports_timeout() -> None:  # test: all models slow reports timeout
    calls: list[str] = []  # collects the names of the models that were asked
    slow = httpx.ReadTimeout("slow")  # the "too slow" error
    models = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-3.7-flash"]  # the models in the expected order
    gen = GeminiQuestionGenerator("k", "auto", transport=scripted_gemini(dict.fromkeys(models, slow), calls))  # all of them are too slow
    with pytest.raises(GeminiError, match="too long"):  # this must fail with the named error
        gen.generate("Backend Developer", "junior", ["technical"])  # try to get a question
    assert calls == models  # check that calls equals models


def test_chosen_model_gets_the_whole_time_and_is_not_replaced() -> None:  # test: chosen model gets the whole time and is not replaced
    seen: list[httpx.Request] = []  # collects the requests that were sent
    gen = GeminiQuestionGenerator("k", "gemini-3.8-flash", timeout_s=40, transport=fake_gemini(gemini_reply([ITEM]), seen))  # one fixed model with 40 seconds
    gen.generate("Backend Developer", "junior", ["technical"])  # ask for one question
    assert len(seen) == 1 and seen[0].extensions["timeout"]["read"] > 35  # check that len(seen) equals 1 and seen[0].extensions["timeout"]["read"] > 35
