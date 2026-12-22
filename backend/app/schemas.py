from enum import StrEnum
from typing_extensions import TypedDict
from typing import Literal
from pydantic import BaseModel, Field, SecretStr, ConfigDict, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Provider(Strict):
    provider: Literal[
        "demo", "gemini", "openai", "openrouter", "groq", "ollama", "custom"
    ] = "demo"
    model: str = Field(
        default="synthetic-coach-v1",
        min_length=1,
        max_length=160,
        pattern=r"^[\w./:@+\-]+$",
    )
    base_url: str = Field(default="", max_length=500)
    api_key: SecretStr = SecretStr("")
    temperature: float = Field(default=0.4, ge=0, le=2)
    max_tokens: int = Field(default=6000, ge=128, le=32000)
    timeout: float = Field(default=45, ge=2, le=120)
    min_request_interval: float = Field(default=0, ge=0, le=120)
    thinking_level: Literal["auto", "MINIMAL", "LOW", "MEDIUM", "HIGH"] = "auto"
    response_format: Literal["json_object", "json_schema", "text"] = "json_object"
    token_parameter: Literal["auto", "max_tokens", "max_completion_tokens"] = "auto"
    send_temperature: bool = True
    clear_api_key: bool = False
    has_api_key: bool = False


class SpeechSettings(Strict):
    stt: Literal["browser", "local-whisper"] = "browser"
    tts_voice: str = Field(default="", max_length=200)


class Settings(Strict):
    speech: SpeechSettings = Field(default_factory=SpeechSettings)
    shared: Provider = Field(default_factory=Provider)
    tasks: dict[
        Literal["questions", "followup", "evaluation", "report", "profile", "job"],
        Provider,
    ] = Field(default_factory=dict)
    fallback: Provider | None = None


class Setup(Strict):
    candidate_name: str = Field(
        default="Practice candidate", min_length=1, max_length=80
    )
    job_title: str = Field(default="AI Engineer", min_length=2, max_length=120)
    job_description: str = Field(default="", max_length=18000)
    cv_text: str = Field(default="", max_length=18000)
    experience: Literal["Intern", "Junior", "Mid-Level", "Senior"] = "Mid-Level"
    language: Literal["en-US", "ar-EG"] = "en-US"
    question_count: int = Field(default=8, ge=1, le=20)
    difficulty: Literal["balanced", "easy", "medium", "hard"] = "balanced"
    interview_type: Literal[
        "mixed",
        "technical",
        "behavioral",
        "problem-solving",
        "situational",
        "project-based",
        "custom",
    ] = "mixed"
    distribution: dict[str, float] = Field(
        default_factory=lambda: {
            "technical": 40,
            "behavioral": 25,
            "problem-solving": 20,
            "situational": 15,
        }
    )
    duration_minutes: int = Field(default=20, ge=5, le=120)
    max_followups: int = Field(default=1, ge=0, le=3)
    microphone: bool = False
    camera: bool = False
    expressions: bool = False
    speech_analytics: bool = True
    text_only: bool = True
    external_text_consent: bool = False
    reviewed_context: bool = False

    @model_validator(mode="after")
    def valid_distribution(self):
        import math

        if (
            set(self.distribution)
            != {"technical", "behavioral", "problem-solving", "situational"}
            or any(not math.isfinite(v) or v < 0 for v in self.distribution.values())
            or sum(self.distribution.values()) <= 0
        ):
            raise ValueError(
                "Provide nonnegative category weights with a positive total"
            )
        if self.expressions and (not self.camera or self.text_only):
            raise ValueError(
                "Expression observations require camera consent and non-text mode"
            )
        return self


Category = Literal["technical", "behavioral", "problem-solving", "situational"]
Difficulty = Literal["easy", "medium", "hard"]


class Question(Strict):
    id: str = Field(min_length=1, max_length=50)
    category: Category
    difficulty: Difficulty
    question: str = Field(min_length=10, max_length=2000)
    competency: str = Field(min_length=2, max_length=160)
    expected_points: list[str] = Field(min_length=1, max_length=12)
    rubric: str = Field(min_length=10, max_length=2000)
    suggested_seconds: int = Field(default=120, ge=15, le=600)
    parent_id: str | None = None
    source_ids: list[str] = Field(default_factory=list, max_length=15)


class QuestionBatch(Strict):
    questions: list[Question]


DIMENSIONS = [
    "correctness",
    "relevance",
    "completeness",
    "reasoning",
    "examples",
    "structure",
    "competency_coverage",
]


class DimensionScores(TypedDict):
    __pydantic_config__ = {"extra": "forbid"}
    correctness: float
    relevance: float
    completeness: float
    reasoning: float
    examples: float
    structure: float
    competency_coverage: float


class Evaluation(Strict):
    rationale: str = Field(default="", max_length=2400)
    correct_concepts: list[str] = Field(default_factory=list, max_length=20)
    question_id: str
    dimensions: DimensionScores
    strengths: list[str]
    missing_concepts: list[str]
    inaccuracies: list[str]
    suggestions: list[str]
    evidence: list[str]
    stronger_answer: str
    learning_topics: list[str]
    uncertainty: Literal["low", "medium", "high"]

    @model_validator(mode="after")
    def valid_scores(self):
        import math

        if set(self.dimensions) != set(DIMENSIONS) or any(
            not math.isfinite(v) or not 0 <= v <= 10 for v in self.dimensions.values()
        ):
            raise ValueError(
                "Seven rubric dimensions must be finite scores between 0 and 10"
            )
        return self


class Narrative(Strict):
    summary: str = Field(min_length=10, max_length=4000)
    priorities: list[str] = Field(max_length=12)
    roadmap: list[str] = Field(min_length=7, max_length=7)


class Answer(Strict):
    question_id: str
    answer: str = Field(default="", max_length=20000)
    status: Literal["answered", "skipped", "no_answer", "transcription_failed"] = (
        "answered"
    )
    duration_seconds: float | None = Field(default=None, ge=0, le=7200)
    source: Literal["text", "speech"] = "text"
    request_id: str = Field(min_length=8, max_length=80)

    @model_validator(mode="after")
    def consistent(self):
        if self.status == "answered" and not self.answer.strip():
            raise ValueError("Answered submissions require text")
        if self.status != "answered" and self.answer.strip():
            raise ValueError("Only answered submissions can contain text")
        return self


class State(StrEnum):
    SETUP = "SETUP"
    DEVICE_CHECK = "DEVICE_CHECK"
    GENERATING = "GENERATING"
    ASKING = "ASKING"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    FOLLOW_UP = "FOLLOW_UP"
    NEXT_QUESTION = "NEXT_QUESTION"
    EVALUATING = "EVALUATING"
    COMPLETED = "COMPLETED"
    ERROR = "ERROR"
    CANCELLED = "CANCELLED"
    RECOVERABLE_FAILURE = "RECOVERABLE_FAILURE"


class Review(Strict):
    question: Question
    submission: dict
    evaluation: Evaluation | None
    score: float | None = Field(ge=0, le=10)
    speech: dict | None
    evaluation_status: str = "evaluated"
    evaluation_error: dict | None = None
    outcome: str = "unavailable"


class Report(Strict):
    schema_version: Literal["1.0.0"]
    synthetic_demo: bool
    created_at: str
    candidate: str
    role: str
    experience: str
    interview_type: str
    language: str
    duration_seconds: int
    question_count: int
    completed_count: int
    readiness_score: float | None = Field(ge=0, le=100)
    parent_scores: dict[str, float]
    dimensions: dict[str, float | None]
    categories: dict[str, float | None]
    difficulties: dict[str, float | None]
    summary: str
    strengths: list[str]
    priorities: list[str]
    roadmap: list[str]
    reviews: list[Review]
    expressions: dict | None
    skill_gaps: list[dict]
    transparency: dict
    evaluated_count: int = 0
    completion: dict = Field(default_factory=dict)
    difficulty: str = "balanced"
    evaluation_failures: list[dict] = Field(default_factory=list)
    outcomes: dict[str, int] = Field(default_factory=dict)
    topics: dict[str, float | None] = Field(default_factory=dict)
    roadmap_details: list[dict] = Field(default_factory=list)
