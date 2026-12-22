import asyncio, os, time, json, tempfile, pathlib, uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Header, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from .schemas import Settings, Setup, Answer, State, Provider
from .services.session import SESSIONS, create, TTL
from .services.llm import ProviderError, endpoint, request, complete
from .services.interview import generate, followup
from .services.reporting import build_report
from .services.pdf import make_pdf
from .services.vision import VISION


@asynccontextmanager
async def lifespan(app):
    scratch_root = pathlib.Path(
        os.getenv(
            "UPLOAD_TEMP_DIR", str(pathlib.Path(__file__).resolve().parents[2] / ".tmp")
        )
    )
    scratch_root.mkdir(parents=True, exist_ok=True)
    scratch = tempfile.TemporaryDirectory(prefix="cadence-", dir=scratch_root)
    previous_temp = tempfile.tempdir
    tempfile.tempdir = scratch.name

    async def cleanup():
        while True:
            await asyncio.sleep(60)
            for k, s in list(SESSIONS.items()):
                if time.time() - s.touched > TTL and not s.lock.locked():
                    del SESSIONS[k]

    task = asyncio.create_task(cleanup())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        SESSIONS.clear()
        tempfile.tempdir = previous_temp
        scratch.cleanup()


app = FastAPI(title="Cadence Interview API", version="0.1.0-alpha", lifespan=lifespan)
ORIGINS = os.getenv(
    "FRONTEND_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
).split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-Session-ID"],
)


@app.middleware("http")
async def policy(req: Request, call_next):
    trace = uuid.uuid4().hex[:16]
    req.state.trace_id = trace
    origin = req.headers.get("origin")
    if origin and origin not in ORIGINS:
        response = JSONResponse(
            {"detail": "Origin is not allowed", "kind": "origin"}, 403
        )
    else:
        try:
            length = int(req.headers.get("content-length", "0"))
            if length > 6_000_000:
                response = JSONResponse(
                    {"detail": "Request is too large", "kind": "validation"}, 413
                )
            else:
                response = await call_next(req)
        except Exception:
            response = JSONResponse(
                {
                    "detail": "Unexpected backend error. Retry with this trace ID or inspect the sanitized diagnostics.",
                    "kind": "server_error",
                },
                500,
            )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Trace-ID"] = trace
    if origin in ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Expose-Headers"] = "X-Trace-ID"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(req, exc):
    # Never echo input values: provider configuration can contain credentials.
    return JSONResponse(
        {
            "detail": "Invalid request fields. Check values, ranges and required fields.",
            "fields": [".".join(str(p) for p in x["loc"]) for x in exc.errors()],
        },
        422,
    )


@app.exception_handler(ProviderError)
async def provider_error(req, exc):
    return JSONResponse(
        {
            "detail": str(exc),
            "kind": exc.kind,
            "provider_status": exc.status,
            "retry_after": exc.retry_after,
        },
        502,
    )


@app.exception_handler(ValueError)
async def value_error(req, exc):
    return JSONResponse({"detail": str(exc)}, 400)


def session(x_session_id: str = Header(default="")):
    s = SESSIONS.get(x_session_id)
    if not s or time.time() - s.touched > TTL:
        raise HTTPException(410, "Session expired. Start a new session.")
    s.touched = time.time()
    return s


def public(s):
    q = s.questions[s.index] if s.index < len(s.questions) else None
    return {
        "state": s.state,
        "elapsed_seconds": round(max(0, (s.ended_at or time.time()) - s.started_at))
        if s.started_at
        else 0,
        "context": s.context,
        "operation": s.pending_operation,
        "notices": s.runtime_notices,
        "index": s.index,
        "total": len(s.questions),
        "answered": len(s.answers),
        "core_total": s.setup.question_count,
        "current_question": q.model_dump(exclude={"expected_points", "rubric"})
        if q
        else None,
        "followup": bool(q and q.parent_id),
        "demo": s.settings.shared.provider == "demo",
        "provider_events": [
            {k: c[k] for k in ["task", "provider", "model", "fallback_used"] if k in c}
            for c in s.calls
        ],
    }


@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "cadence",
        "version": "2.0.0",
        "storage": "temporary memory",
        "vision": VISION.status(),
    }


def settings_view(settings):
    def clean(c):
        return dict(
            c.model_dump(exclude={"api_key"}),
            api_key="",
            has_api_key=bool(c.api_key.get_secret_value()),
            clear_api_key=False,
        )

    return {
        "shared": clean(settings.shared),
        "tasks": {k: clean(v) for k, v in settings.tasks.items()},
        "fallback": clean(settings.fallback) if settings.fallback else None,
        "speech": settings.speech.model_dump(),
    }


@app.post("/api/sessions")
def new_session():
    token = create()
    settings = settings_view(SESSIONS[token].settings)
    return {"session_id": token, "expires_in_seconds": TTL, "settings": settings}


@app.delete("/api/session")
async def clear(x_session_id: str = Header(default=""), s=Depends(session)):
    async with s.lock:
        s.transition(State.CANCELLED)
        SESSIONS.pop(x_session_id, None)
    return {"cleared": True}


@app.get("/api/session")
def get_session(s=Depends(session)):
    def clean(c):
        return dict(
            c.model_dump(exclude={"api_key"}),
            api_key="",
            has_api_key=bool(c.api_key.get_secret_value()),
            clear_api_key=False,
        )

    settings = {
        "shared": clean(s.settings.shared),
        "tasks": {k: clean(v) for k, v in s.settings.tasks.items()},
        "fallback": clean(s.settings.fallback) if s.settings.fallback else None,
        "speech": s.settings.speech.model_dump(),
    }
    return dict(
        public(s), setup=s.setup.model_dump(), settings=settings, report=s.report
    )


@app.put("/api/settings")
async def save_settings(settings: Settings, s=Depends(session)):
    async with s.lock:
        partial_report = (
            s.state == State.COMPLETED
            and s.report
            and bool(s.report.get("evaluation_failures"))
        )
        if (
            s.state not in [State.SETUP, State.DEVICE_CHECK, State.RECOVERABLE_FAILURE]
            and not partial_report
        ):
            raise HTTPException(
                409,
                "Settings are locked during the interview; keep them for a new session.",
            )
        for c in [
            settings.shared,
            *settings.tasks.values(),
            *([settings.fallback] if settings.fallback else []),
        ]:
            if c.provider != "demo":
                await endpoint(c)
        old = s.settings

        def preserve(new, previous):
            if (
                previous
                and not new.clear_api_key
                and not new.api_key.get_secret_value()
                and (new.provider, new.base_url)
                == (previous.provider, previous.base_url)
            ):
                new.api_key = previous.api_key

        preserve(settings.shared, old.shared)
        for task, c in settings.tasks.items():
            preserve(c, old.tasks.get(task, old.shared))
        preserve(settings.fallback, old.fallback) if settings.fallback else None
        for c in [
            settings.shared,
            *settings.tasks.values(),
            *([settings.fallback] if settings.fallback else []),
        ]:
            if c.clear_api_key:
                c.api_key = type(c.api_key)("")
            c.clear_api_key = False
            c.has_api_key = bool(c.api_key.get_secret_value())
        s.settings = settings
    return {
        "saved": True,
        "shared": settings.shared.model_dump(exclude={"api_key"}),
        "tasks": list(settings.tasks),
        "fallback_configured": settings.fallback is not None,
        "settings": settings_view(settings),
    }


def effective_provider(config, s):
    if not config.api_key.get_secret_value() and not config.clear_api_key:
        for old in [
            s.settings.shared,
            *s.settings.tasks.values(),
            *([s.settings.fallback] if s.settings.fallback else []),
        ]:
            if (old.provider, old.base_url) == (config.provider, config.base_url):
                config = config.model_copy(update={"api_key": old.api_key})
                break
    return config


@app.post("/api/providers/test")
async def test_connection(config: Provider, s=Depends(session)):
    config = effective_provider(config, s)
    if config.provider == "demo":
        return {
            "ok": True,
            "latency_ms": 0,
            "message": "Synthetic demo is ready. No external request was made.",
            "usage": {},
        }
    from pydantic import BaseModel

    class Ping(BaseModel):
        ok: bool

    result, meta = await complete(
        config.model_copy(update={"max_tokens": min(config.max_tokens, 256)}),
        'Connectivity check only. Return {"ok":true}.',
        Ping.model_json_schema(),
    )
    try:
        if not Ping.model_validate(result).ok:
            raise ValueError("Negative response")
    except ValueError:
        raise ProviderError(
            "The model returned an invalid connection-test response.",
            "invalid_response",
        ) from None
    return dict(meta, ok=True, message="Connection and model response verified.")


@app.post("/api/providers/models")
async def discover(config: Provider, s=Depends(session)):
    config = effective_provider(config, s)
    if config.provider == "demo":
        return {"models": ["synthetic-coach-v1"]}
    obj = await request(config, "GET", "/models")
    return {
        "models": [
            x.get("id", x.get("name", "")).removeprefix("models/")
            for x in obj.get("data", obj.get("models", []))
        ][:200]
    }


@app.post("/api/cv")
async def cv(file: UploadFile = File(...), s=Depends(session)):
    suffix = os.path.splitext(file.filename or "")[1].lower()
    if suffix not in [".pdf", ".docx", ".txt"]:
        raise HTTPException(415, "Use a PDF, DOCX or TXT CV.")
    try:
        data = await file.read(3_000_001)
        if len(data) > 3_000_000:
            raise HTTPException(413, "CV limit is 3 MB.")

        from .services.documents import extract

        try:
            result = await asyncio.to_thread(extract, data, suffix)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        from .context_schemas import SourceLine

        s.cv_sources = [SourceLine.model_validate(x) for x in result["sources"]]
        s.cv_text = result["text"]
        s.context = None
        return result
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            422,
            "CV could not be read. Use a readable, unencrypted document under the size and page limits.",
        ) from None
    finally:
        await file.close()


@app.post("/api/interview/setup")
async def configure(setup: Setup, s=Depends(session)):
    async with s.lock:
        if s.state not in [State.SETUP, State.DEVICE_CHECK]:
            raise HTTPException(
                409, "Create a new session to change interview details."
            )
        s.setup = setup
        if s.state == State.SETUP:
            s.transition(State.DEVICE_CHECK)
    return public(s)


@app.post("/api/interview/start")
async def start(s=Depends(session)):
    async with s.lock:
        if (
            s.state not in [State.DEVICE_CHECK, State.RECOVERABLE_FAILURE]
            or s.questions
        ):
            raise HTTPException(409, "Interview already started.")
        s.transition(State.GENERATING)
        s.operation_task = asyncio.current_task()
        s.pending_operation = "generating"
        try:
            s.questions = await generate(s)
            s.started_at = time.time()
            s.transition(State.ASKING)
        except asyncio.CancelledError:
            s.transition(State.RECOVERABLE_FAILURE)
            raise HTTPException(
                409,
                "Question generation cancelled. Source context was preserved; retry when ready.",
            ) from None
        except Exception:
            s.transition(State.RECOVERABLE_FAILURE)
            raise
        finally:
            s.operation_task = None
            s.pending_operation = None
    return public(s)


@app.post("/api/interview/answer")
async def answer(a: Answer, s=Depends(session)):
    async with s.lock:
        if a.request_id in s.requests:
            old, output = s.requests[a.request_id]
            if old != a.model_dump():
                raise HTTPException(
                    409, "Request ID was already used for a different submission."
                )
            return output
        if s.state not in [State.ASKING, State.RECOVERABLE_FAILURE] or s.index >= len(
            s.questions
        ):
            raise HTTPException(409, "No active question.")
        q = s.questions[s.index]
        if q.id != a.question_id:
            raise HTTPException(409, "This is not the current question.")
        if s.state == State.RECOVERABLE_FAILURE:
            s.transition(State.ASKING)
        extra = None
        root_id = q.parent_id or q.id
        followup_count = sum(x.parent_id == root_id for x in s.questions)
        if a.status == "answered" and followup_count < s.setup.max_followups:
            try:
                s.transition(State.FOLLOW_UP)
                extra = await followup(s, q, a.answer)
                extra.parent_id = root_id
                s.transition(State.ASKING)
            except Exception as exc:
                s.runtime_notices.append(
                    {
                        "stage": "followup",
                        "question_id": q.id,
                        "kind": getattr(exc, "kind", "unavailable"),
                        "message": "Follow-up unavailable; the submitted answer is preserved and the interview can continue.",
                    }
                )
                s.transition(State.RECOVERABLE_FAILURE)
                s.transition(State.ASKING)
        if a.source == "speech":
            s.transition(State.LISTENING)
            s.transition(State.TRANSCRIBING)
            s.transition(State.ASKING)
        s.answers.append(a)
        if extra:
            s.questions.insert(s.index + 1, extra)
        s.index += 1
        s.transition(State.NEXT_QUESTION)
        if s.index < len(s.questions):
            s.transition(State.ASKING)
        else:
            s.transition(State.EVALUATING)
        result = public(s)
        s.requests[a.request_id] = (a.model_dump(), result)
        return result


@app.post("/api/interview/finish")
async def finish(s=Depends(session)):
    async with s.lock:
        if s.report:
            return s.report
        if not s.questions:
            raise HTTPException(409, "Start an interview first.")
        if s.state == State.CANCELLED:
            raise HTTPException(409, "Session was cancelled.")
        if s.ended_at is None:
            s.ended_at = time.time()
        if s.state != State.EVALUATING:
            s.transition(State.EVALUATING)
        s.operation_task = asyncio.current_task()
        s.pending_operation = "evaluating"
        try:
            s.report = await build_report(s)
            s.transition(State.COMPLETED)
        except asyncio.CancelledError:
            s.transition(State.RECOVERABLE_FAILURE)
            raise HTTPException(
                409,
                "Evaluation cancelled. Submitted answers and completed evaluations were preserved; retry safely.",
            ) from None
        except Exception:
            s.transition(State.RECOVERABLE_FAILURE)
            raise
        finally:
            s.operation_task = None
            s.pending_operation = None
        return s.report


@app.post("/api/vision/observe")
async def observe(req: Request, s=Depends(session)):
    if not s.setup.expressions or not s.setup.camera:
        raise HTTPException(403, "Explicit facial observation consent is required.")
    async with s.lock:
        if s.state != State.ASKING:
            raise HTTPException(409, "Observations require an active question.")
        if time.monotonic() - s.last_frame < 1:
            raise HTTPException(429, "Sample at most once per second.")
        s.last_frame = time.monotonic()
        data = await req.body()
        if len(data) > 350_000:
            raise HTTPException(413, "Frame too large")
        result = await asyncio.to_thread(VISION.predict, data, s.smooth)
        if result.get("probabilities"):
            s.smooth = result["probabilities"]
        else:
            s.smooth = None
        result.update(timestamp=time.time(), question_id=s.questions[s.index].id)
        if len(s.observations) < 7200:
            s.observations.append(result)
        return result


@app.get("/api/report/{kind}")
async def export(kind: str, s=Depends(session)):
    if not s.report:
        raise HTTPException(409, "Generate the report first.")
    if kind == "pdf":
        return Response(
            await asyncio.to_thread(make_pdf, s.report),
            media_type="application/pdf",
            headers={
                "Content-Disposition": 'attachment; filename="cadence-interview-report.pdf"'
            },
        )
    if kind == "json":
        return Response(
            json.dumps(s.report, ensure_ascii=False, indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="cadence-interview-report.json"'
            },
        )
    if kind == "transcript":
        return Response(
            "\n\n".join(
                r["question"]["question"]
                + "\n["
                + r["submission"]["status"]
                + "] "
                + r["submission"]["answer"]
                for r in s.report["reviews"]
            ),
            media_type="text/plain; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="cadence-transcript.txt"'
            },
        )
    raise HTTPException(404, "Unknown report format")


@app.post("/api/speech/transcribe")
async def transcribe(file: UploadFile = File(...), s=Depends(session)):
    if s.settings.speech.stt != "local-whisper":
        raise HTTPException(409, "Select local Whisper in AI settings first.")
    if not s.setup.microphone or s.setup.text_only:
        raise HTTPException(403, "Microphone consent is required.")
    if (file.content_type or "").split(";", 1)[0].lower() not in [
        "audio/webm",
        "audio/ogg",
        "audio/wav",
        "audio/mp4",
    ]:
        raise HTTPException(415, "Unsupported recording format")
    try:
        data = await file.read(5_000_001)
        if len(data) > 5_000_000:
            raise HTTPException(413, "Audio limit is 5 MB. Record a shorter answer.")
        from .services.speech import WHISPER

        async with s.lock:
            return await asyncio.to_thread(WHISPER.transcribe, data, s.setup.language)
    finally:
        await file.close()


@app.post("/api/devices/check")
async def device_services(s=Depends(session)):
    vision = VISION.status()
    if s.setup.expressions:
        try:
            await asyncio.to_thread(VISION.load)
            vision = VISION.status()
            vision["message"] = (
                "Inspected local classifier loaded successfully. Accuracy remains unverified."
            )
        except Exception:
            vision["available"] = False
            vision["message"] = (
                "Expression model unavailable. Check optional vision dependencies, checkpoint hash and ENABLE_EXPRESSION_MODEL. You can continue in text mode."
            )
    import pathlib, importlib.util

    path = pathlib.Path(os.getenv("WHISPER_MODEL_PATH", "models/whisper"))
    whisper = bool(importlib.util.find_spec("faster_whisper")) and all(
        (path / f).is_file()
        for f in [
            "model.bin",
            "config.json",
            "tokenizer.json",
            "preprocessor_config.json",
        ]
    )
    return {
        "vision": vision,
        "speech": {
            "stt": s.settings.speech.stt,
            "local_whisper_ready": whisper,
            "browser_services": "Use microphone and question-audio tests to verify this browser.",
        },
    }


@app.post("/api/context/analyze")
async def understand(setup: Setup, s=Depends(session)):
    if s.state not in [State.SETUP, State.DEVICE_CHECK]:
        raise HTTPException(409, "Context is locked once the interview starts.")
    from .services.context import analyze

    async with s.lock:
        s.pending_operation = "understanding_sources"
        s.operation_task = asyncio.current_task()
        try:
            return await analyze(s, setup)
        except asyncio.CancelledError:
            raise HTTPException(
                409, "Source analysis cancelled. No new source summary was committed."
            ) from None
        finally:
            s.pending_operation = None
            s.operation_task = None


from .context_schemas import ContextNotes


@app.put("/api/context/review")
async def review_context(notes: ContextNotes, s=Depends(session)):
    if not s.context:
        raise HTTPException(409, "Analyze the source context first.")
    if s.state not in [State.SETUP, State.DEVICE_CHECK]:
        raise HTTPException(409, "Interview context is locked.")
    s.context["reviewed"] = notes.confirmed
    s.context["notes"] = notes.notes
    return s.context


@app.post("/api/report/retry-evaluations")
async def retry_evaluations(s=Depends(session)):
    async with s.lock:
        if not s.report:
            raise HTTPException(409, "Generate the report first.")
        if not s.report.get("evaluation_failures"):
            return s.report
        previous = s.report
        s.report = None
        s.transition(State.EVALUATING)
        s.operation_task = asyncio.current_task()
        s.pending_operation = "retrying_evaluations"
        try:
            s.report = await build_report(s)
            s.transition(State.COMPLETED)
        except asyncio.CancelledError:
            s.report = previous
            s.transition(State.COMPLETED)
            raise HTTPException(
                409,
                "Evaluation retry cancelled. Your previous report, answers and successful evaluation cache are preserved.",
            ) from None
        except Exception:
            s.report = previous
            s.transition(State.RECOVERABLE_FAILURE)
            raise
        finally:
            s.operation_task = None
            s.pending_operation = None
        return s.report


@app.post("/api/operations/cancel")
async def cancel_operation(s=Depends(session)):
    task = s.operation_task
    if task is None or task.done():
        return {
            "cancel_requested": False,
            "message": "No background operation is active.",
        }
    task.cancel()
    return {
        "cancel_requested": True,
        "message": "Cancellation requested. Saved answers remain in the session.",
    }
