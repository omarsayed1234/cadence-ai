import asyncio, time, secrets, os
from dataclasses import dataclass, field
from ..schemas import State, Settings, Setup, Provider

ALLOWED = {
    State.SETUP: {State.DEVICE_CHECK},
    State.DEVICE_CHECK: {State.GENERATING},
    State.GENERATING: {State.ASKING},
    State.ASKING: {
        State.LISTENING,
        State.FOLLOW_UP,
        State.NEXT_QUESTION,
        State.EVALUATING,
    },
    State.LISTENING: {State.TRANSCRIBING, State.ASKING},
    State.TRANSCRIBING: {State.ASKING},
    State.FOLLOW_UP: {State.ASKING},
    State.NEXT_QUESTION: {State.ASKING, State.EVALUATING},
    State.EVALUATING: {State.COMPLETED},
    State.RECOVERABLE_FAILURE: {State.GENERATING, State.ASKING, State.EVALUATING},
    State.ERROR: {State.RECOVERABLE_FAILURE},
    State.COMPLETED: {State.EVALUATING},
}


@dataclass
class Session:
    settings: Settings = field(default_factory=Settings)
    setup: Setup = field(default_factory=Setup)
    analysis_cache: dict = field(default_factory=dict)
    context: dict | None = None
    cv_sources: list = field(default_factory=list)
    cv_text: str = ""
    evaluation_cache: dict = field(default_factory=dict)
    started_at: float | None = None
    ended_at: float | None = None
    pending_operation: str | None = None
    operation_task: object | None = None
    state: State = State.SETUP
    questions: list = field(default_factory=list)
    answers: list = field(default_factory=list)
    observations: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    runtime_notices: list = field(default_factory=list)
    history: list = field(default_factory=lambda: [State.SETUP])
    report: dict | None = None
    index: int = 0
    created: float = field(default_factory=time.time)
    touched: float = field(default_factory=time.time)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    requests: dict = field(default_factory=dict)
    smooth: list | None = None
    last_frame: float = 0

    def transition(self, target):
        if target not in (
            State.CANCELLED,
            State.RECOVERABLE_FAILURE,
            State.ERROR,
        ) and target not in ALLOWED.get(self.state, set()):
            raise ValueError(f"Invalid state transition {self.state} to {target}")
        self.state = target
        self.history.append(target)


SESSIONS = {}
TTL = 7200


def create():
    now = time.time()
    for k, v in list(SESSIONS.items()):
        if now - v.touched > TTL and not v.lock.locked():
            del SESSIONS[k]
    if len(SESSIONS) >= 100:
        raise ValueError("Session capacity reached. Clear an old session.")
    config = Settings(
        shared=Provider(
            provider=os.getenv("LLM_PROVIDER", "demo"),
            model=os.getenv("LLM_MODEL", "synthetic-coach-v1"),
            base_url=os.getenv("LLM_BASE_URL", ""),
            api_key=os.getenv("LLM_API_KEY", ""),
        )
    )
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = Session(settings=config)
    return token
