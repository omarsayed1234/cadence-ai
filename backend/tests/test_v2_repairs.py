import asyncio, json, io
from pathlib import Path
import pytest, httpx
from app.schemas import Setup, Provider, Settings, Question, Evaluation, DIMENSIONS
from app.context_schemas import Profile, Fact, Citation
from app.services.session import Session
from app.services import llm, interview
from app.services.documents import extract, source_lines
from app.services.context import validate_sources


@pytest.mark.anyio
async def test_tls_sni_regression_uses_text():
    from anyio._core._sockets import idna2008_resolve

    seen = {}

    class Boundary(httpx.AsyncBaseTransport):
        async def handle_async_request(self, r):
            seen.update(
                sni=r.extensions["sni_hostname"],
                host=r.headers["host"],
                pinned=r.url.host,
            )
            assert idna2008_resolve(seen["sni"]) == b"provider.example"
            return httpx.Response(200, json={"ok": True})

    t = llm.PinnedTransport("provider.example", "8.8.8.8")
    await t.inner.aclose()
    t.inner = Boundary()
    async with httpx.AsyncClient(transport=t) as c:
        assert (await c.get("https://provider.example/v1/test")).json()["ok"]
    assert seen == {
        "sni": "provider.example",
        "host": "provider.example",
        "pinned": "8.8.8.8",
    }


def test_unexpected_error_is_safe_and_browser_readable(session, monkeypatch):
    c, h, s = session

    async def explode(*args):
        raise RuntimeError("sensitive-test-marker")

    import app.main as main

    monkeypatch.setattr(main, "complete", explode)
    r = c.post(
        "/api/providers/test",
        headers=dict(h, Origin="http://127.0.0.1:3000"),
        json={"provider": "custom"},
    )
    assert r.status_code == 500 and r.json()["kind"] == "server_error"
    assert r.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"
    assert r.headers["x-trace-id"] and "sensitive-test-marker" not in r.text


@pytest.mark.parametrize(
    "status,kind",
    [
        (400, "unsupported_parameter"),
        (404, "model_unavailable"),
        (429, "rate_limit"),
        (503, "unavailable"),
    ],
)
@pytest.mark.anyio
async def test_error_boundaries(monkeypatch, status, kind):
    async def e(_):
        return "https://example.com", "example.com", "8.8.8.8"

    monkeypatch.setattr(llm, "endpoint", e)
    calls = []

    def handle(r):
        calls.append(r)
        return httpx.Response(
            status,
            headers={"retry-after": "30"},
            json={"error": {"message": "private-payload"}},
        )

    monkeypatch.setattr(llm, "PinnedTransport", lambda *a: httpx.MockTransport(handle))
    with pytest.raises(llm.ProviderError) as ex:
        await llm.request(Provider(provider="groq"), "POST", "/chat/completions", {})
    assert (
        ex.value.kind == kind
        and ex.value.status == status
        and "private-payload" not in str(ex.value)
    )
    if status == 429:
        assert len(calls) == 1 and ex.value.retry_after == 30


@pytest.mark.anyio
async def test_token_format_options_and_no_reasoning_exposure(monkeypatch):
    payloads = []

    async def fake(c, m, p, b):
        payloads.append(b)
        return {
            "choices": [
                {
                    "message": {
                        "content": '{"ok":true}',
                        "reasoning": "hidden-private-reasoning",
                    },
                    "finish_reason": "stop",
                }
            ]
        }

    monkeypatch.setattr(llm, "request", fake)
    out, meta = await llm.complete(
        Provider(provider="groq", response_format="text", send_temperature=False),
        "ping",
        {},
    )
    assert (
        "max_completion_tokens" in payloads[0]
        and "response_format" not in payloads[0]
        and "temperature" not in payloads[0]
    )
    assert "reasoning" not in json.dumps(out) + json.dumps(meta)


@pytest.mark.anyio
async def test_truncated_output_is_not_json_repair_success(monkeypatch):
    async def fake(*a):
        return {
            "choices": [{"message": {"content": '{"ok":'}, "finish_reason": "length"}]
        }

    monkeypatch.setattr(llm, "request", fake)
    with pytest.raises(llm.ProviderError, match="truncated"):
        await llm.complete(Provider(provider="groq"), "ping", {})


def test_saved_key_write_only_and_explicit_clear(session):
    c, h, s = session
    c.put(
        "/api/settings",
        headers=h,
        json={"shared": {"api_key": "fixture-private-marker"}},
    )
    saved = c.get("/api/session", headers=h)
    assert (
        "fixture-private-marker" not in saved.text
        and saved.json()["settings"]["shared"]["has_api_key"]
    )
    c.put("/api/settings", headers=h, json={"shared": {"api_key": ""}})
    assert s.settings.shared.api_key.get_secret_value() == "fixture-private-marker"
    c.put("/api/settings", headers=h, json={"shared": {"clear_api_key": True}})
    assert not s.settings.shared.api_key.get_secret_value()
    assert not c.get("/api/session", headers=h).json()["settings"]["shared"][
        "has_api_key"
    ]


def test_context_consent_and_unknown_citations(session):
    c, h, s = session
    sources = source_lines("AI Engineer\nPython FastAPI project")
    bad = Profile(
        skills=[
            Fact(
                name="Fabricated",
                evidence=[Citation(source_id="cv:p1:l2", quote="not stated")],
            )
        ]
    )
    with pytest.raises(ValueError):
        validate_sources(bad, sources)
    c.put("/api/settings", headers=h, json={"shared": {"provider": "demo"}})
    r = c.post(
        "/api/context/analyze",
        headers=h,
        json={
            "cv_text": "AI Engineer\nPython FastAPI project",
            "job_description": "Must use FastAPI. Python preferred.",
        },
    )
    assert r.status_code == 200 and r.json()["sources"]
    assert c.put(
        "/api/context/review",
        headers=h,
        json={"notes": "Practice the documented project", "confirmed": True},
    ).json()["reviewed"]


@pytest.mark.anyio
async def test_external_text_requires_consent():
    s = Session(settings=Settings(shared=Provider(provider="groq")))
    with pytest.raises(llm.ProviderError) as e:
        await interview.structured(s, "profile", Profile, "extract")
    assert e.value.kind == "consent"


def test_layout_pdf_dedup_and_unreadable_page():
    import pymupdf

    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((50, 70), "AI Engineer / Synthetic profile")
    p.insert_text((50, 100), "PROJECT NOVA: retrieval with FastAPI and pgvector.")
    p.insert_text((50, 100), "PROJECT NOVA: retrieval with FastAPI and pgvector.")
    p = d.new_page()
    p.insert_text((50, 70), "EDUCATION: Synthetic university. SKILLS: Python and SQL.")
    r = extract(d.tobytes(), ".pdf")
    assert (
        len(r["pages"]) == 2
        and r["text"].count("PROJECT NOVA") == 1
        and "EDUCATION" in r["text"]
    )
    d.new_page()
    with pytest.raises(ValueError, match="Page 3"):
        extract(d.tobytes(), ".pdf")


def test_report_partial_failure_and_retry_uses_cache(session, monkeypatch):
    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={"question_count": 2, "max_followups": 0},
    )
    c.post("/api/interview/start", headers=h)
    for i in [1, 2]:
        c.post(
            "/api/interview/answer",
            headers=h,
            json={
                "question_id": f"q{i}",
                "answer": f"Synthetic answer {i}",
                "request_id": f"partial-fixture-{i}",
            },
        )
    calls = []
    import app.services.interview as service

    original = service.evaluate

    async def evaluator(session, q, a):
        calls.append(q.id)
        if q.id == "q2" and calls.count("q2") == 1:
            raise llm.ProviderError("Temporarily unavailable", "unavailable")
        return await original(session, q, a)

    monkeypatch.setattr(service, "evaluate", evaluator)
    r = c.post("/api/interview/finish", headers=h).json()
    assert (
        len(r["evaluation_failures"]) == 1
        and r["completion"]["answered_core"] == 2
        and r["evaluated_count"] == 1
    )
    assert (
        r["reviews"][1]["submission"]["answer"] == "Synthetic answer 2"
        and r["reviews"][1]["score"] is None
    )
    r = c.post("/api/report/retry-evaluations", headers=h).json()
    assert (
        r["evaluated_count"] == 2
        and not r["evaluation_failures"]
        and calls.count("q1") == 1
    )
    assert (
        r["transparency"]["report_narrative"]
        == "validated_snapshot_no_additional_model_call"
    )


def test_early_finish_records_unsubmitted_and_timer(session):
    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={"question_count": 3, "max_followups": 0},
    )
    c.post("/api/interview/start", headers=h)
    s.started_at -= 40
    assert c.get("/api/session", headers=h).json()["elapsed_seconds"] >= 40
    r = c.post("/api/interview/finish", headers=h).json()
    assert (
        r["readiness_score"] is None
        and len(r["reviews"]) == 3
        and r["completion"]["unsubmitted_core"] == 3
    )
    assert all(x["evaluation_status"] == "not_submitted" for x in r["reviews"])


@pytest.mark.anyio
async def test_cancel_generation_is_recoverable(monkeypatch):
    from app.main import app
    import app.main as main
    from app.services.session import SESSIONS

    entered = asyncio.Event()
    original = main.generate

    async def slow(s):
        entered.set()
        await asyncio.sleep(30)

    monkeypatch.setattr(main, "generate", slow)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        token = (await c.post("/api/sessions")).json()["session_id"]
        headers = {"X-Session-ID": token}
        await c.post(
            "/api/interview/setup", headers=headers, json={"question_count": 1}
        )
        pending = asyncio.create_task(c.post("/api/interview/start", headers=headers))
        await asyncio.wait_for(entered.wait(), 2)
        assert (await c.post("/api/operations/cancel", headers=headers)).json()[
            "cancel_requested"
        ]
        r = await asyncio.wait_for(pending, 2)
        assert r.status_code == 409 and SESSIONS[token].state == "RECOVERABLE_FAILURE"
        monkeypatch.setattr(main, "generate", original)
        assert (await c.post("/api/interview/start", headers=headers)).json()[
            "state"
        ] == "ASKING"
        SESSIONS.pop(token)


@pytest.mark.anyio
async def test_incorrect_embedding_cannot_pass_as_high_correctness(monkeypatch):
    s = Session(
        settings=Settings(shared=Provider(provider="custom")),
        setup=Setup(external_text_consent=True),
    )
    q = Question(
        id="q1",
        category="technical",
        difficulty="medium",
        question="Explain embedding representations and their limitations.",
        competency="Embeddings",
        expected_points=["representation", "limitations"],
        rubric="Assess actual correctness, relevance and limitations.",
    )
    answer = "An embedding encrypts original text and can recover the original sentence exactly."
    bad = interview.demo_evaluate(q, answer).model_dump()
    bad["dimensions"]["correctness"] = 9
    bad["inaccuracies"] = []
    calls = []

    async def model(*args):
        calls.append(1)
        return bad, {
            "provider": "custom",
            "model": "fixture",
            "latency_ms": 1,
            "usage": {},
        }

    monkeypatch.setattr(interview, "complete", model)
    with pytest.raises(llm.ProviderError):
        await interview.evaluate(s, q, answer)
    assert len(calls) == 2


def test_followup_dimension_denominators_match_final_score(session, monkeypatch):
    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={"question_count": 2, "max_followups": 1},
    )
    c.post("/api/interview/start", headers=h)
    while s.index < len(s.questions):
        q = s.questions[s.index]
        c.post(
            "/api/interview/answer",
            headers=h,
            json={
                "question_id": q.id,
                "answer": "Synthetic demonstrated answer",
                "request_id": "dimension-" + q.id,
            },
        )
    original = interview.evaluate

    async def evaluate(session, q, a):
        ev = await original(session, q, a)
        ev.dimensions = {
            k: (2 if q.id == "q1" else 8 if q.parent_id == "q1" else 10)
            for k in DIMENSIONS
        }
        return ev

    monkeypatch.setattr(interview, "evaluate", evaluate)
    report = c.post("/api/interview/finish", headers=h).json()
    assert report["readiness_score"] == 75
    assert all(v == 75 for v in report["dimensions"].values())


def test_source_minimization_excludes_unnecessary_personal_traits():
    from app.services.documents import safe_sources

    result = safe_sources(
        source_lines(
            "Synthetic Name\nAI Engineer\nMilitary Service: private\nDate of Birth: private\nPython FastAPI\nmail@example.test +1 555 000 1234"
        )
    )
    text = " ".join(x.text for x in result)
    assert (
        "Synthetic Name" not in text
        and "private" not in text
        and "mail@example" not in text
    )
    assert "AI Engineer" in text and "Python FastAPI" in text
