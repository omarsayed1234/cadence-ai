import json, math, io, socket
import pytest
from pydantic import ValidationError
from app.schemas import Setup, Provider, Evaluation, DIMENSIONS, State, Settings
from app.services.interview import allocate, blueprint, score, WEIGHTS, speech_metrics
from app.services.llm import endpoint, ProviderError
from app.services.session import Session


@pytest.mark.parametrize("n", range(1, 21))
def test_integer_distribution(n):
    result = allocate(
        n, {"technical": 40, "behavioral": 25, "problem-solving": 20, "situational": 15}
    )
    assert sum(result.values()) == n
    assert result == allocate(
        n, {"technical": 40, "behavioral": 25, "problem-solving": 20, "situational": 15}
    )
    assert len(blueprint(Setup(question_count=n))) == n


@pytest.mark.parametrize(
    "values",
    [
        {"timeout": 0},
        {"temperature": 8},
        {"max_tokens": 0},
        {"provider": "unknown"},
        {"model": "../../bad?x"},
    ],
)
def test_provider_config(values):
    with pytest.raises(ValidationError):
        Provider(**values)


def test_nonfinite_scores():
    with pytest.raises(ValidationError):
        Evaluation(
            question_id="q",
            dimensions={k: float("nan") for k in DIMENSIONS},
            strengths=[],
            missing_concepts=[],
            inaccuracies=[],
            suggestions=[],
            evidence=[],
            stronger_answer="",
            learning_topics=[],
            uncertainty="high",
        )


def test_state_machine():
    s = Session()
    with pytest.raises(ValueError):
        s.transition(State.COMPLETED)
    s.transition(State.DEVICE_CHECK)
    s.transition(State.GENERATING)
    s.transition(State.ASKING)
    s.transition(State.RECOVERABLE_FAILURE)
    s.transition(State.ASKING)
    assert s.history[-1] == State.ASKING


@pytest.mark.anyio
@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest",
        "https://127.0.0.1",
        "https://10.0.0.1",
        "https://[::1]",
        "https://user:secret@example.com/v1",
        "https://example.com/v1?api_key=secret",
    ],
)
async def test_ssrf(url):
    with pytest.raises(ProviderError):
        await endpoint(Provider(provider="custom", base_url=url))


@pytest.mark.anyio
async def test_explicit_loopback(monkeypatch):
    monkeypatch.setenv("ALLOW_LOCAL_PROVIDERS", "true")
    base, host, ip = await endpoint(Provider(provider="ollama"))
    assert ip == "127.0.0.1"


@pytest.mark.anyio
async def test_dns_rebinding_blocks_all_answers(monkeypatch):
    def fake(*args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    with pytest.raises(ProviderError):
        await endpoint(Provider(provider="custom", base_url="https://example.com"))


def start(c, h, **setup):
    assert c.post("/api/interview/setup", headers=h, json=setup).status_code == 200
    response = c.post("/api/interview/start", headers=h)
    assert response.status_code == 200
    return response.json()


def submit(
    c,
    h,
    state,
    status="answered",
    answer="I measured latency, compared alternatives, and validated the result.",
    rid="request-0001",
):
    return c.post(
        "/api/interview/answer",
        headers=h,
        json={
            "question_id": state["current_question"]["id"],
            "status": status,
            "answer": answer,
            "request_id": rid,
        },
    )


def test_complete_demo_exports(session):
    c, h, s = session
    state = start(c, h, question_count=2, max_followups=1)
    assert (
        "rubric" not in state["current_question"]
        and "expected_points" not in state["current_question"]
    )
    i = 0
    while state["current_question"]:
        i += 1
        response = submit(c, h, state, rid=f"request-{i:04d}")
        assert response.status_code == 200
        state = response.json()
    report = c.post("/api/interview/finish", headers=h).json()
    assert report["schema_version"] == "1.0.0" and report["synthetic_demo"]
    assert len(report["reviews"]) == 4 and report["completed_count"] == 2
    expected = sum(report["parent_scores"].values()) / 2 * 10
    assert report["readiness_score"] == pytest.approx(expected, abs=0.01)
    assert "api_key" not in json.dumps(report)
    assert c.get("/api/report/json", headers=h).json() == report
    pdf = c.get("/api/report/pdf", headers=h)
    assert pdf.content.startswith(b"%PDF")
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf.content))
    assert len(reader.pages) >= 6
    text = " ".join(p.extract_text() for p in reader.pages)
    assert "SYNTHETIC DEMONSTRATION" in text and "System design" in text
    assert c.get("/api/report/transcript", headers=h).status_code == 200
    assert c.post("/api/interview/finish", headers=h).json() == report


@pytest.mark.parametrize("status", ["skipped", "no_answer", "transcription_failed"])
def test_missing_is_unavailable(session, status):
    c, h, s = session
    state = start(c, h, question_count=1)
    assert submit(c, h, state, status, "").status_code == 200
    r = c.post("/api/interview/finish", headers=h).json()
    assert r["readiness_score"] is None and r["completed_count"] == 0
    assert r["reviews"][0]["score"] is None


def test_duplicate_and_stale_submission(session):
    c, h, s = session
    state = start(c, h, question_count=2, max_followups=0)
    a = submit(c, h, state)
    b = submit(c, h, state)
    assert a.json() == b.json() and len(s.answers) == 1
    assert submit(c, h, state, rid="different-request").status_code == 409
    assert submit(c, h, state, answer="Different text").status_code == 409


def test_expression_separation(session):
    c, h, s = session
    state = start(c, h, question_count=1, max_followups=0)
    submit(c, h, state)
    s.observations = [
        {
            "state": "valid",
            "label": "anger",
            "confidence": 0.99,
            "timestamp": 1,
            "question_id": "q1",
        }
    ] * 4
    r = c.post("/api/interview/finish", headers=h).json()
    assert r["expressions"] is None
    assert r["readiness_score"] == pytest.approx(
        sum((6 + (i % 3)) * WEIGHTS[k] for i, k in enumerate(DIMENSIONS)) * 10
    )


def test_frame_requires_consent(session):
    c, h, s = session
    assert c.post("/api/vision/observe", headers=h, content=b"fake").status_code == 403


def test_secret_redaction_and_clear(session):
    c, h, s = session
    secret = "secret-for-test-only"
    r = c.put("/api/settings", headers=h, json={"shared": {"api_key": secret}})
    assert r.status_code == 200 and secret not in r.text
    r = c.put(
        "/api/settings",
        headers=h,
        json={"shared": {"api_key": secret, "timeout": "INVALID"}},
    )
    assert secret not in r.text
    assert c.delete("/api/session", headers=h).status_code == 200
    assert c.get("/api/session", headers=h).status_code == 410


def test_provider_test_demo(session):
    c, h, s = session
    assert c.post("/api/providers/test", headers=h, json={}).json()["ok"]
    assert c.post("/api/providers/models", headers=h, json={}).json()["models"]


def test_recovery_keeps_answers(session, monkeypatch):
    c, h, s = session
    state = start(c, h, question_count=1, max_followups=0)
    submit(c, h, state)

    async def fail(_):
        raise ProviderError("Provider request timed out.", "timeout")

    import app.main as main

    original = main.build_report
    monkeypatch.setattr(main, "build_report", fail)
    assert c.post("/api/interview/finish", headers=h).status_code == 502
    assert len(s.answers) == 1 and s.state == State.RECOVERABLE_FAILURE
    monkeypatch.setattr(main, "build_report", original)
    assert c.post("/api/interview/finish", headers=h).status_code == 200


def test_upload_restrictions(session):
    c, h, s = session
    assert (
        c.post("/api/cv", headers=h, files={"file": ("bad.exe", b"bad")}).status_code
        == 415
    )
    assert (
        c.post(
            "/api/cv", headers=h, files={"file": ("cv.txt", b"Synthetic skills")}
        ).json()["text"]
        == "Synthetic skills"
    )
    assert (
        c.post(
            "/api/cv", headers=h, files={"file": ("cv.txt", b"x" * 3_000_001)}
        ).status_code
        == 413
    )


def test_hostile_origin(client):
    assert (
        client.post(
            "/api/sessions", headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )


def test_device_service_checks_and_text_recovery(session):
    c, h, s = session
    c.post(
        "/api/interview/setup",
        headers=h,
        json={
            "question_count": 1,
            "text_only": False,
            "camera": True,
            "expressions": True,
        },
    )
    result = c.post("/api/devices/check", headers=h)
    assert result.status_code == 200 and result.json()["vision"]["available"] is False
    assert (
        c.post(
            "/api/interview/setup",
            headers=h,
            json={"question_count": 1, "text_only": True},
        ).status_code
        == 200
    )
    assert s.setup.expressions is False and s.state == State.DEVICE_CHECK
    assert c.post("/api/interview/start", headers=h).status_code == 200


def test_local_speech_accepts_browser_codec_mimetype(session):
    c, h, s = session
    c.put("/api/settings", headers=h, json={"speech": {"stt": "local-whisper"}})
    c.post(
        "/api/interview/setup", headers=h, json={"microphone": True, "text_only": False}
    )
    result = c.post(
        "/api/speech/transcribe",
        headers=h,
        files={"file": ("answer.webm", b"synthetic-audio", "audio/webm;codecs=opus")},
    )
    assert result.status_code == 400 and "not installed" in result.json()["detail"]
