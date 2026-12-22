import json
import httpx
import pytest
from pydantic import ValidationError
from app.context_schemas import JobUnderstanding, Fact, Citation
from app.schemas import Provider, Setup, Settings, Question
from app.services import llm, interview
from app.services.reporting import outcome, study_plan
from app.services.session import Session


def test_gemini_schema_preserves_named_properties_and_local_bounds():
    original = JobUnderstanding.model_json_schema()
    schema = llm.provider_schema(original)
    assert "title" in schema["properties"]
    assert "required" in schema["properties"]
    assert set(schema["required"]) == set(schema["properties"])
    assert "maxItems" not in json.dumps(schema)
    assert original["properties"]["required"]["maxItems"] == 40
    with pytest.raises(ValidationError):
        Fact(name="x" * 221, evidence=[Citation(source_id="cv:1", quote="xx")])


@pytest.mark.anyio
async def test_gemini_supported_options_and_thought_exclusion(monkeypatch):
    seen = []

    async def request(c, method, path, payload):
        seen.append(payload)
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"text": "private thinking", "thought": True},
                            {"text": '{"ok":true}'},
                        ]
                    },
                    "finishReason": "STOP",
                }
            ]
        }

    monkeypatch.setattr(llm, "request", request)
    result, meta = await llm.complete(
        Provider(
            provider="gemini",
            model="gemini-3.5-flash-lite",
            send_temperature=True,
            response_format="json_schema",
            thinking_level="MINIMAL",
        ),
        "ping",
        {"type": "object", "properties": {"ok": {"type": "boolean"}}},
    )
    config = seen[0]["generationConfig"]
    assert (
        "temperature" not in config
        and config["thinkingConfig"]["thinkingLevel"] == "MINIMAL"
    )
    assert config["responseJsonSchema"]["properties"]["ok"]["type"] == "boolean"
    assert result == {"ok": True} and "thinking" not in str(meta)
    await llm.complete(
        Provider(
            provider="gemini",
            model="gemini-2.5-flash",
            response_format="text",
            send_temperature=False,
        ),
        "ping",
        {},
    )
    assert (
        "responseMimeType" not in seen[1]["generationConfig"]
        and "temperature" not in seen[1]["generationConfig"]
    )


@pytest.mark.parametrize(
    "status,kind", [(413, "payload_too_large"), (429, "rate_limit")]
)
@pytest.mark.anyio
async def test_quota_and_oversize_never_blindly_retry(monkeypatch, status, kind):
    calls = []

    async def endpoint(_):
        return "https://example.com", "example.com", "8.8.8.8"

    def respond(r):
        calls.append(r)
        return httpx.Response(
            status,
            headers={"retry-after": "60"},
            json={"error": "private provider payload"},
        )

    monkeypatch.setattr(llm, "endpoint", endpoint)
    monkeypatch.setattr(llm, "PinnedTransport", lambda *a: httpx.MockTransport(respond))
    with pytest.raises(llm.ProviderError) as error:
        await llm.request(Provider(), "POST", "/probe", {})
    assert error.value.kind == kind and len(calls) == 1
    assert "private provider payload" not in str(error.value)


@pytest.mark.anyio
async def test_pacing_accounts_for_same_private_key(monkeypatch):
    llm._PACING.clear()
    llm._PACING_LOCKS.clear()
    sleeps = []

    async def sleep(delay):
        sleeps.append(delay)

    monkeypatch.setattr(llm.asyncio, "sleep", sleep)
    monkeypatch.setattr(llm.time, "monotonic", lambda: 10)
    p = Provider(min_request_interval=12)
    await llm.pace(p, "example.com", "synthetic-secret")
    await llm.pace(p, "example.com", "synthetic-secret")
    assert sleeps == [12] and "synthetic-secret" not in str(llm._PACING)
    llm._PACING.clear()
    llm._PACING_LOCKS.clear()


@pytest.mark.anyio
async def test_validated_source_task_cache_avoids_repeating_calls(monkeypatch):
    from app.context_schemas import Profile

    s = Session(
        settings=Settings(shared=Provider(provider="gemini")),
        setup=Setup(external_text_consent=True),
    )
    calls = []

    async def complete(*a):
        calls.append(1)
        return Profile().model_dump(), {
            "provider": "gemini",
            "model": "fixture",
            "usage": {},
            "latency_ms": 1,
        }

    monkeypatch.setattr(interview, "complete", complete)
    first = await interview.structured(s, "profile", Profile, "source A")
    second = await interview.structured(s, "profile", Profile, "source A")
    assert first == second and len(calls) == 1 and len(s.calls) == 1
    await interview.structured(s, "profile", Profile, "source B")
    assert len(calls) == 2


def test_outcomes_are_explicit_and_missing_is_unscored():
    assert outcome({"evaluation": None, "evaluation_status": "skipped"}) == "skipped"

    def review(c, r, complete):
        return {
            "evaluation": {
                "dimensions": {
                    "correctness": c,
                    "relevance": r,
                    "completeness": complete,
                }
            }
        }

    assert outcome(review(9, 9, 8)) == "correct"
    assert outcome(review(6, 8, 4)) == "partial"
    assert outcome(review(2, 8, 8)) == "incorrect"
    assert study_plan([]) == []


def test_report_roadmap_and_topics_use_evaluated_content(session):
    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={"question_count": 2, "max_followups": 0},
    )
    c.post("/api/interview/start", headers=h)
    c.post(
        "/api/interview/answer",
        headers=h,
        json={
            "question_id": "q1",
            "answer": "Controlled synthetic response for report structure.",
            "request_id": "v3-roadmap-test",
        },
    )
    c.post(
        "/api/interview/answer",
        headers=h,
        json={
            "question_id": "q2",
            "status": "skipped",
            "request_id": "v3-roadmap-skip",
        },
    )
    report = c.post("/api/interview/finish", headers=h).json()
    assert len(report["roadmap_details"]) == 7 and report["outcomes"]["skipped"] == 1
    assert len({d["exercise"] for d in report["roadmap_details"]}) == 7
    assert all(
        d["completion_criterion"] and d["practice_question"]
        for d in report["roadmap_details"]
    )
    assert not any(x.startswith("Day ") for x in report["roadmap"])
    assert report["reviews"][1]["score"] is None
    from app.services.pdf import make_pdf
    import pymupdf

    pdf = pymupdf.open(stream=make_pdf(report), filetype="pdf")
    pages = [p.get_text() for p in pdf]
    assert sum("No evaluated response" in t for t in pages) <= 1
    assert len(pdf) < 8


@pytest.mark.anyio
async def test_project_mode_requires_documented_projects():
    from app.services.interview import blueprint, generate

    setup = Setup(
        interview_type="project-based", question_count=2, external_text_consent=True
    )
    assert all(category == "technical" for category, difficulty in blueprint(setup))
    with pytest.raises(llm.ProviderError, match="documented projects"):
        await generate(
            Session(settings=Settings(shared=Provider(provider="gemini")), setup=setup)
        )


def test_prose_job_sources_are_bounded_and_preserve_words():
    import re
    from app.services.documents import source_lines

    text = (
        "Required Python and FastAPI. Azure OR AWS is acceptable. Kubernetes is preferred, not required. "
        + ("Build reliable services with tests and observability. " * 10)
    )
    lines = source_lines(text, "jd")
    assert all(len(line.text) <= 240 for line in lines)
    assert (
        re.sub(r"\s+", " ", " ".join(line.text for line in lines)).strip()
        == re.sub(r"\s+", " ", text).strip()
    )
    assert any("Azure OR AWS" in line.text for line in lines)


def test_evaluation_wire_schema_names_every_dimension():
    from app.schemas import Evaluation, DIMENSIONS

    schema = Evaluation.model_json_schema()
    ref = schema["properties"]["dimensions"]["$ref"].split("/")[-1]
    assert set(schema["$defs"][ref]["required"]) == set(DIMENSIONS)
    assert schema["$defs"][ref]["additionalProperties"] is False


@pytest.mark.anyio
async def test_gemini_http400_invalid_key_is_authentication(monkeypatch):
    async def endpoint(_):
        return "https://example.com", "example.com", "8.8.8.8"

    monkeypatch.setattr(llm, "endpoint", endpoint)
    monkeypatch.setattr(
        llm,
        "PinnedTransport",
        lambda *a: httpx.MockTransport(
            lambda req: httpx.Response(
                400,
                json={
                    "error": {
                        "message": "sensitive provider payload",
                        "details": [{"reason": "API_KEY_INVALID"}],
                    }
                },
            )
        ),
    )
    with pytest.raises(llm.ProviderError) as error:
        await llm.request(Provider(), "POST", "/probe", {})
    assert error.value.kind == "authentication" and "sensitive" not in str(error.value)


@pytest.mark.anyio
async def test_task_budget_caps_and_explicit_override(monkeypatch):
    from app.context_schemas import JobUnderstanding

    budgets = []

    async def complete(c, *a):
        budgets.append(c.max_tokens)
        return JobUnderstanding(title="AI Engineer").model_dump(), {
            "provider": "gemini",
            "model": "fixture",
            "latency_ms": 0,
            "usage": {},
        }

    monkeypatch.setattr(interview, "complete", complete)
    s = Session(
        settings=Settings(shared=Provider(provider="gemini", max_tokens=6000)),
        setup=Setup(external_text_consent=True),
    )
    await interview.structured(s, "job", JobUnderstanding, "one job")
    s.settings.tasks["job"] = Provider(provider="gemini", max_tokens=4000)
    await interview.structured(s, "job", JobUnderstanding, "another job")
    assert budgets == [2400, 4000]


def test_daily_quota_failure_pauses_remaining_evaluations(session, monkeypatch):
    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={"question_count": 3, "max_followups": 0},
    )
    c.post("/api/interview/start", headers=h)
    for i in range(1, 4):
        c.post(
            "/api/interview/answer",
            headers=h,
            json={
                "question_id": f"q{i}",
                "answer": "Controlled quota test answer.",
                "request_id": f"quota-stop-{i}",
            },
        )
    calls = []

    async def exhausted(*args):
        calls.append(1)
        raise llm.ProviderError("Quota exhausted.", "rate_limit", 429, 60)

    monkeypatch.setattr(interview, "evaluate", exhausted)
    report = c.post("/api/interview/finish", headers=h).json()
    assert len(calls) == 1 and len(report["evaluation_failures"]) == 3
    assert all(review["score"] is None for review in report["reviews"])
    assert report["completion"]["answered_core"] == 3


@pytest.mark.anyio
async def test_cancel_retry_preserves_previous_report_and_cache(monkeypatch):
    import asyncio
    from app.main import app
    from app.services.session import SESSIONS
    import app.main as main

    original = main.build_report
    entered = asyncio.Event()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        token = (await c.post("/api/sessions")).json()["session_id"]
        headers = {"X-Session-ID": token}
        await c.post(
            "/api/interview/setup",
            headers=headers,
            json={"question_count": 1, "max_followups": 0},
        )
        await c.post("/api/interview/start", headers=headers)
        await c.post(
            "/api/interview/answer",
            headers=headers,
            json={
                "question_id": "q1",
                "answer": "Controlled evaluation cancellation test answer.",
                "request_id": "cancel-retry-1",
            },
        )

        async def fail(*a):
            raise llm.ProviderError("Temporary provider issue", "unavailable")

        monkeypatch.setattr(interview, "evaluate", fail)
        before = (await c.post("/api/interview/finish", headers=headers)).json()
        # A failed report may be repaired explicitly in Settings while successful history stays intact.
        assert (
            await c.put(
                "/api/settings",
                headers=headers,
                json={"shared": {"provider": "demo", "max_tokens": 1000}},
            )
        ).status_code == 200

        async def slow(s):
            entered.set()
            await asyncio.sleep(30)

        monkeypatch.setattr(main, "build_report", slow)
        pending = asyncio.create_task(
            c.post("/api/report/retry-evaluations", headers=headers)
        )
        await asyncio.wait_for(entered.wait(), 2)
        assert (await c.post("/api/operations/cancel", headers=headers)).json()[
            "cancel_requested"
        ]
        assert (await asyncio.wait_for(pending, 2)).status_code == 409
        assert SESSIONS[token].report == before and SESSIONS[token].state == "COMPLETED"
        SESSIONS.pop(token)


def test_profile_detail_dates_require_actual_citation():
    from app.context_schemas import Profile, Fact, Citation
    from app.services.documents import source_lines
    from app.services.context import validate_sources

    source = source_lines("Synthetic University BSc 2026")
    profile = Profile(
        education=[
            Fact(
                name="Synthetic University",
                detail="BSc completed in 2028",
                evidence=[
                    Citation(source_id=source[0].source_id, quote=source[0].text)
                ],
            )
        ]
    )
    with pytest.raises(ValueError, match="dates and quantities"):
        validate_sources(profile, source)
    profile.education[0].detail = "BSc 2026"
    validate_sources(profile, source)


def test_redaction_keeps_career_dates_and_retains_links_locally():
    from app.services.documents import redact, extract

    assert "2021 - 2026" in redact("Experience 2021 - 2026")
    assert "example.test" not in redact("Contact https://example.test/profile")
    result = extract(
        b"Synthetic profile\nAI Engineer\nProjects: https://example.test/project\nPython FastAPI",
        ".txt",
    )
    assert (
        result["local_metadata"]["professional_links"][0]["url"]
        == "https://example.test/project"
    )


@pytest.mark.anyio
async def test_generic_context_does_not_claim_remote_extraction(monkeypatch):
    from app.services.context import analyze

    s = Session(settings=Settings(shared=Provider(provider="gemini")))

    async def fail(*a):
        raise AssertionError("No source should trigger no remote extraction")

    monkeypatch.setattr(interview, "structured", fail)
    context = await analyze(s, Setup(job_description="", cv_text=""))
    assert context["mode"].startswith("generic role practice")


@pytest.mark.anyio
async def test_compatible_strict_schema_requires_named_optional_fields(monkeypatch):
    from app.context_schemas import JobUnderstanding

    payloads = []

    async def request(config, method, path, payload):
        payloads.append(payload)
        return {
            "choices": [
                {"message": {"content": '{"ok":true}'}, "finish_reason": "stop"}
            ]
        }

    monkeypatch.setattr(llm, "request", request)
    await llm.complete(
        Provider(provider="openai", response_format="json_schema"),
        "synthetic schema probe",
        JobUnderstanding.model_json_schema(),
    )
    schema = payloads[0]["response_format"]["json_schema"]["schema"]
    assert "title" in schema["properties"] and set(schema["required"]) == set(
        schema["properties"]
    )


def test_remote_sources_omit_contact_header_location():
    from app.services.documents import safe_sources, source_lines

    sources = source_lines(
        "Synthetic Name\nAI Engineer\nmail@example.test | +1 555 000 1234 | Synthetic City\nPython FastAPI"
    )
    text = " ".join(line.text for line in safe_sources(sources))
    assert "Synthetic City" not in text and "Python FastAPI" in text


def test_arabic_pdf_wrapping_retains_logical_sentence_order():
    from reportlab.lib.styles import getSampleStyleSheet
    from app.services.bidi_text import BidiText

    text = "أقسم المستندات إلى مقاطع ثم أحسب embeddings وأخزنها في فهرس متجهات مع المصدر والصلاحيات ثم أقيم الاسترجاع على بيانات موسومة."
    block = BidiText(text, getSampleStyleSheet()["BodyText"])
    block.wrap(125, 1000)
    assert len(block.lines) > 2
    assert " ".join(block.lines) == text
    assert block.lines[0].startswith("أقسم المستندات")
    assert block.direction == "R"


def test_arabic_pdf_page_splits_preserve_every_word():
    from reportlab.lib.styles import getSampleStyleSheet
    from app.services.bidi_text import BidiText

    text = " ".join(["الاسترجاع يعتمد على مقاطع موثقة ثم نختبر الدقة والسرعة."] * 12)
    block = BidiText(text, getSampleStyleSheet()["BodyText"])
    block.wrap(200, 1000)
    parts = block.split(200, 40)
    assert len(parts) == 2
    for part in parts:
        part.wrap(200, 1000)
    assert " ".join(parts[0].lines + parts[1].lines) == text


def test_unavailable_pdf_analytics_are_compact(session):
    import pymupdf
    from app.services.pdf import make_pdf

    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={"question_count": 1, "max_followups": 0},
    )
    c.post("/api/interview/start", headers=h)
    report = c.post("/api/interview/finish", headers=h).json()
    pdf = pymupdf.open(stream=make_pdf(report), filetype="pdf")
    assert len(pdf) <= 2
    text = " ".join(" ".join(page.get_text() for page in pdf).split())
    assert "no zero scores have been substituted" in text
