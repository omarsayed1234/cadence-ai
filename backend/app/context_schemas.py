from typing import Literal
from pydantic import Field
from .schemas import Strict


class SourceLine(Strict):
    source_id: str
    page: int = Field(ge=1, le=30)
    text: str = Field(min_length=1, max_length=3000)


class Citation(Strict):
    source_id: str
    quote: str = Field(min_length=2, max_length=1500)


class Fact(Strict):
    name: str = Field(min_length=1, max_length=220)
    detail: str = Field(default="", max_length=1800)
    application: Literal["documented", "familiarity", "uncertain"] = "documented"
    evidence: list[Citation] = Field(min_length=1, max_length=8)


class Profile(Strict):
    professional_title: Fact | None = None
    summary: list[Fact] = Field(default_factory=list, max_length=8)
    certifications: list[Fact] = Field(default_factory=list, max_length=25)
    skills: list[Fact] = Field(default_factory=list, max_length=80)
    roles: list[Fact] = Field(default_factory=list, max_length=30)
    education: list[Fact] = Field(default_factory=list, max_length=15)
    projects: list[Fact] = Field(default_factory=list, max_length=40)
    accomplishments: list[Fact] = Field(default_factory=list, max_length=30)
    uncertainties: list[str] = Field(default_factory=list, max_length=20)


class JobUnderstanding(Strict):
    title: str = Field(min_length=2, max_length=150)
    seniority: Fact | None = None
    domains: list[Fact] = Field(default_factory=list, max_length=20)
    practical_experience: list[Fact] = Field(default_factory=list, max_length=25)
    behavioral_competencies: list[Fact] = Field(default_factory=list, max_length=20)
    required: list[Fact] = Field(default_factory=list, max_length=40)
    preferred: list[Fact] = Field(default_factory=list, max_length=40)
    responsibilities: list[Fact] = Field(default_factory=list, max_length=40)
    alternatives: list[Fact] = Field(default_factory=list, max_length=30)
    uncertainties: list[str] = Field(default_factory=list, max_length=30)


class ContextNotes(Strict):
    notes: str = Field(default="", max_length=2000)
    confirmed: bool = True
