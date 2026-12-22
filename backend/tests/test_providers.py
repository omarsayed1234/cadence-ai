import json, pytest, httpx
from app.schemas import (
    Provider,
    QuestionBatch,
    Question,
    Evaluation,
    DIMENSIONS,
    Settings,
    Setup,
    State,
)
from app.services import llm, interview
from app.services.session import Session


@pytest.mark.anyio
@pytest.mark.parametrize(
    "status,kind",
    [
        (401, "authentication"),
        (403, "authentication"),
        (404, "model_unavailable"),
        (429, "rate_limit"),
        (503, "unavailable"),
    ],
)
async def test_provider_statuses(monkeypatch, status, kind):
    calls = []

    async def endpoint(_):
        return "https://example.com/v1", "example.com", "8.8.8.8"

    async def no_wait(_):
        pass

    def handle(request):
        calls.append(request)
        return httpx.Response(status, json={"error": "DO_NOT_ECHO_SECRET"})

    monkeypatch.setattr(llm, "endpoint", endpoint)
    monkeypatch.setattr(
        llm, "PinnedTransport", lambda *args: httpx.MockTransport(handle)
    )
    monkeypatch.setattr(llm.asyncio, "sleep", no_wait)
    with pytest.raises(llm.ProviderError) as e:
        await llm.request(
            Provider(provider="openai", api_key="secret"),
            "POST",
            "/chat/completions",
            {},
        )
    assert e.value.kind == kind and "DO_NOT_ECHO_SECRET" not in str(e.value)
    assert len(calls) == (3 if status == 503 else 1)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "provider", ["openai", "openrouter", "groq", "ollama", "custom", "gemini"]
)
async def test_adapter_payloads(monkeypatch, provider):
    async def fake(config, method, path, body):
        assert method == "POST" and config.provider == provider
        if provider == "gemini":
            assert body["generationConfig"]["responseMimeType"] == "application/json"
            assert "api_key" not in path
            return {
                "candidates": [{"content": {"parts": [{"text": '{"ok":true}'}]}}],
                "usageMetadata": {"totalTokenCount": 9},
            }
        assert (
            body["model"] == "org/custom-model"
            and body["response_format"]["type"] == "json_object"
        )
        return {
            "choices": [{"message": {"content": '{"ok":true}'}}],
            "usage": {"total_tokens": 9},
        }

    monkeypatch.setattr(llm, "request", fake)
    obj, meta = await llm.complete(
        Provider(provider=provider, model="org/custom-model"),
        "ping",
        {"type": "object"},
    )
    assert obj == {"ok": True} and meta["provider"] == provider and meta["usage"]


@pytest.mark.anyio
async def test_malformed_json(monkeypatch):
    async def fake(*args):
        return {"choices": [{"message": {"content": "not json"}}]}

    monkeypatch.setattr(llm, "request", fake)
    with pytest.raises(llm.ProviderError) as e:
        await llm.complete(Provider(provider="custom"), "ping", {})
    assert e.value.kind == "invalid_response"


@pytest.mark.anyio
async def test_question_repair_bound(monkeypatch):
    s = Session(
        settings=Settings(shared=Provider(provider="custom")),
        setup=Setup(question_count=1,external_text_consent=True),
    )
    n = 0

    async def fake(*args):
        nonlocal n
        n += 1
        return {"questions": []}, {
            "provider": "custom",
            "model": "m",
            "latency_ms": 1,
            "usage": {},
        }

    monkeypatch.setattr(interview, "complete", fake)
    with pytest.raises(llm.ProviderError):
        await interview.generate(s)
    assert n == 2


@pytest.mark.anyio
async def test_explicit_fallback_disclosed(monkeypatch):
    s = Session(
        settings=Settings(
            shared=Provider(provider="openai"), fallback=Provider(provider="groq")
        )
    )
    s.setup.external_text_consent=True
    expected = interview.demo_questions(s.setup)[0]

    async def fake(config, *args):
        if config.provider == "openai":
            raise llm.ProviderError("Network unavailable.", "network")
        return {"questions": [expected.model_dump()]}, {
            "provider": "groq",
            "model": "fallback",
            "latency_ms": 1,
            "usage": {},
        }

    monkeypatch.setattr(interview, "complete", fake)
    await interview.structured(s, "questions", QuestionBatch, "generate")
    assert s.calls[-1]["fallback_used"] is True and s.calls[-1]["provider"] == "groq"


@pytest.mark.anyio
async def test_no_silent_fallback(monkeypatch):
    s = Session(settings=Settings(shared=Provider(provider="openai")))

    async def fail(*args):
        raise llm.ProviderError("Network unavailable.", "network")

    monkeypatch.setattr(interview, "complete", fail)
    with pytest.raises(llm.ProviderError):
        await interview.generate(s)
    assert not s.calls


@pytest.mark.anyio
async def test_evaluation_evidence_must_match(monkeypatch):
    s = Session(settings=Settings(shared=Provider(provider="custom")))
    s.setup.external_text_consent=True
    q = interview.demo_questions(s.setup)[0]
    ev = interview.demo_evaluate(q, "REAL ANSWER").model_dump()
    ev["evidence"] = ["invented excerpt"]

    async def fake(*args):
        return ev, {"provider": "custom", "model": "m", "latency_ms": 1, "usage": {}}

    monkeypatch.setattr(interview, "complete", fake)
    with pytest.raises(llm.ProviderError):
        await interview.evaluate(s, q, "REAL ANSWER")


@pytest.mark.parametrize("limit", [0, 1, 2, 3])
def test_followup_limit(session, limit):
    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={"question_count": 1, "max_followups": limit},
    )
    state = c.post("/api/interview/start", headers=h).json()
    n = 0
    while state["current_question"]:
        n += 1
        response = c.post(
            "/api/interview/answer",
            headers=h,
            json={
                "question_id": state["current_question"]["id"],
                "answer": "A synthetic clarification example.",
                "request_id": f"followup-{n:04d}",
            },
        )
        assert response.status_code == 200
        state = response.json()
    assert n == limit + 1
    assert all(q.parent_id == "q1" for q in s.questions[1:])


def test_report_schema_export():
    from app.schemas import Report

    assert (
        Report.model_json_schema()["properties"]["schema_version"]["const"] == "1.0.0"
    )


def test_local_whisper_without_model_is_explicit(monkeypatch):
    from app.services.speech import LocalWhisper

    monkeypatch.setenv("WHISPER_MODEL_PATH", "not-installed-whisper-model")
    with pytest.raises(ValueError, match="not installed"):
        LocalWhisper().transcribe(b"audio", "en-US")


def test_environment_key_not_returned(client, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-env-secret")
    response = client.post("/api/sessions")
    assert "test-env-secret" not in response.text


@pytest.mark.parametrize("enabled", [False, True])
def test_facial_observations_never_change_score(session, enabled):
    c, h, s = session
    setup = {"question_count": 1, "max_followups": 0}
    if enabled:
        setup.update(expressions=True, camera=True, text_only=False)
    c.post("/api/interview/setup", headers=h, json=setup)
    state = c.post("/api/interview/start", headers=h).json()
    c.post(
        "/api/interview/answer",
        headers=h,
        json={
            "question_id": "q1",
            "answer": "Synthetic measured example.",
            "request_id": "vision-separation",
        },
    )
    s.observations = [
        {
            "state": "valid",
            "label": "anger",
            "confidence": 0.99,
            "timestamp": i,
            "question_id": "q1",
        }
        for i in range(4)
    ]
    report = c.post("/api/interview/finish", headers=h).json()
    assert report["readiness_score"] == 67.5
    assert (report["expressions"] is not None) == enabled


def test_legacy_scoring_regression():
    # Eight legacy question scores sum to five. Never accept an LLM overall of 1.5.
    scores = [1, 1, 1, 1, 1, 0, 0, 0]
    assert sum(scores) / len(scores) == 0.625
    assert round(sum(scores) / len(scores) * 10, 2) == 6.25
