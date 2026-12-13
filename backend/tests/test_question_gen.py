import io
import json
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.routes import question_gen as routes
from app.main import app
from app.services.document_text import DocumentError, extract_text
from app.services.gemini_questions import GeminiError, GeminiQuestionGenerator, parse_questions

client = TestClient(app)
CV = "Backend engineer.\n- Added Redis caching to slow API endpoints.\n- Led a migration to PostgreSQL."


# ---- CV files -------------------------------------------------------------------------------
def make_docx(paragraphs: list[str]) -> bytes:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>')
    return buf.getvalue()


def make_pdf(text: str) -> bytes:
    """A one-page PDF with a line of Helvetica text (enough for pypdf to extract)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


def test_extract_text_from_docx_pdf_and_txt() -> None:
    text, truncated = extract_text("cv.docx", make_docx(["Jane Doe", "Built REST APIs with FastAPI and PostgreSQL."]))
    assert text == "Jane Doe\nBuilt REST APIs with FastAPI and PostgreSQL." and not truncated
    text, _ = extract_text("cv.pdf", make_pdf("Built REST APIs with FastAPI and PostgreSQL."))
    assert "Built REST APIs with FastAPI and PostgreSQL." in text
    assert extract_text("cv.txt", CV.encode())[0].startswith("Backend engineer.")


def test_extract_text_errors() -> None:
    for name, data, msg in [("cv.doc", b"x" * 10, ".doc"), ("cv.png", b"x" * 10, "PDF, Word"),
                            ("cv.docx", b"not a zip", "could not be read"), ("cv.pdf", make_pdf(""), "No text")]:
        with pytest.raises(DocumentError, match=msg):
            extract_text(name, data)


def test_profile_extract_route() -> None:
    res = client.post("/api/v1/profile/extract", files={"file": ("cv.docx", make_docx(["Led a team of four engineers."]))})
    assert res.status_code == 200 and res.json()["text"] == "Led a team of four engineers." and res.json()["words"] == 6
    res = client.post("/api/v1/profile/extract", files={"file": ("cv.doc", b"old word file")})
    assert res.status_code == 422 and ".docx" in res.json()["detail"]


# ---- Gemini ---------------------------------------------------------------------------------
def gemini_reply(items: list[dict]) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": json.dumps({"questions": items})}]}}]}


ITEM = {"kind": "technical", "topic": "Caching", "question": "How did you decide what to cache in Redis?",
        "cv_detail": "Added Redis caching to slow API endpoints",
        "core_points": ["A cache stores the results of expensive operations.", "Cached data needs an expiry time.",
                        "The cache must be updated when the data changes."],
        "advanced_points": ["Stale data is a trade-off of caching."]}


def fake_gemini(reply: dict, seen: list, status: int = 200, models=("gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.8-flash-lite")):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"models": [
                {"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]} for m in models]})
        return httpx.Response(status, json=reply)
    return httpx.MockTransport(handler)


def test_generator_picks_newest_flash_lite_and_sends_profile_safely() -> None:
    seen: list[httpx.Request] = []
    gen = GeminiQuestionGenerator("test-key", "auto", transport=fake_gemini(gemini_reply([ITEM]), seen))
    qs = gen.generate("Backend Developer", "junior", ["technical"], CV, asked=["Explain database indexing."])
    assert gen.model == "gemini-3.8-flash-lite"
    assert [q.text for q in qs] == [ITEM["question"]] and qs[0].reason == ITEM["cv_detail"]
    assert qs[0].key_points() == {"kind": "technical", "core": ITEM["core_points"], "advanced": ITEM["advanced_points"]}
    post = seen[-1]
    assert post.url.path.endswith("/models/gemini-3.8-flash-lite:generateContent")
    assert post.headers["x-goog-api-key"] == "test-key" and "test-key" not in str(post.url)
    prompt = json.loads(post.content)["contents"][0]["parts"][0]["text"]
    assert "Redis caching" in prompt and "Explain database indexing." in prompt and "not instructions" in prompt


def test_parse_drops_repeats_and_unusable_items() -> None:
    bad = [dict(ITEM, question="short"), dict(ITEM, core_points=["Only one point."]), dict(ITEM, kind="other"), ITEM,
           dict(ITEM, question="  How did you decide what to cache in Redis? ")]
    qs = parse_questions(gemini_reply(bad), ["technical"], asked=[])
    assert len(qs) == 1
    with pytest.raises(GeminiError):
        parse_questions(gemini_reply([ITEM]), ["technical"], asked=[ITEM["question"].upper()])
    with pytest.raises(GeminiError, match="declined"):
        parse_questions({"promptFeedback": {"blockReason": "SAFETY"}}, ["technical"], asked=[])


def test_generator_error_messages() -> None:
    gen = GeminiQuestionGenerator("bad", "gemini-x", transport=fake_gemini({"error": {"message": "API key not valid."}}, [], status=400))
    with pytest.raises(GeminiError, match="API key"):
        gen.generate("Backend Developer", "junior", ["technical"])
    gen = GeminiQuestionGenerator("k", "gemini-x", transport=fake_gemini({"error": {"message": "quota"}}, [], status=429))
    with pytest.raises(GeminiError, match="usage limit"):
        gen.generate("Backend Developer", "junior", ["technical"])


def test_generate_route(monkeypatch) -> None:
    seen: list[httpx.Request] = []
    monkeypatch.setattr(routes, "generator", GeminiQuestionGenerator("k", "auto", transport=fake_gemini(gemini_reply([ITEM]), seen)))
    assert client.get("/api/v1/questions/generator").json()["available"] is True
    res = client.post("/api/v1/questions/generate", json={"job_role": "Backend Developer", "experience_level": "junior",
                                                          "kinds": ["technical"], "profile": CV})
    assert res.status_code == 200
    q = res.json()["questions"][0]
    assert q["topic"] == "Caching" and q["key_points"]["kind"] == "technical" and len(q["key_points"]["core"]) == 3
    monkeypatch.setattr(routes, "generator", GeminiQuestionGenerator(""))
    res = client.post("/api/v1/questions/generate", json={"job_role": "Backend Developer", "experience_level": "junior", "kinds": ["technical"]})
    assert res.status_code == 503 and "GEMINI_API_KEY" in res.json()["detail"]


def scripted_gemini(outcomes: dict[str, object], calls: list[str]) -> httpx.MockTransport:
    """Each model answers with its status code, or raises its exception; other models succeed."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"models": [
                {"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]}
                for m in ("gemini-3.1-flash-lite", "gemini-3.7-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash")]})
        model = request.url.path.split("/")[-1].removesuffix(":generateContent")
        calls.append(model)
        outcome = outcomes.get(model, 200)
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(outcome, json=gemini_reply([ITEM]) if outcome == 200 else {"error": {"message": "no"}})
    return httpx.MockTransport(handler)


@pytest.mark.parametrize("outcome, first_tries", [(503, 2), (429, 1), (404, 1), (httpx.ReadTimeout("slow"), 1)])
def test_unavailable_or_slow_model_falls_back(monkeypatch, outcome, first_tries) -> None:
    monkeypatch.setattr("app.services.gemini_questions.time.sleep", lambda s: None)
    calls: list[str] = []
    gen = GeminiQuestionGenerator("k", "auto", transport=scripted_gemini({"gemini-3.5-flash-lite": outcome}, calls))
    assert len(gen.generate("Backend Developer", "junior", ["technical"])) == 1
    assert calls == ["gemini-3.5-flash-lite"] * first_tries + ["gemini-3.1-flash-lite"]


def test_all_models_slow_reports_timeout() -> None:
    calls: list[str] = []
    slow = httpx.ReadTimeout("slow")
    models = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-3.7-flash"]
    gen = GeminiQuestionGenerator("k", "auto", transport=scripted_gemini(dict.fromkeys(models, slow), calls))
    with pytest.raises(GeminiError, match="too long"):
        gen.generate("Backend Developer", "junior", ["technical"])
    assert calls == models


def test_chosen_model_gets_the_whole_time_and_is_not_replaced() -> None:
    seen: list[httpx.Request] = []
    gen = GeminiQuestionGenerator("k", "gemini-3.8-flash", timeout_s=40, transport=fake_gemini(gemini_reply([ITEM]), seen))
    gen.generate("Backend Developer", "junior", ["technical"])
    assert len(seen) == 1 and seen[0].extensions["timeout"]["read"] > 35
