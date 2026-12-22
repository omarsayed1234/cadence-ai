import json, re, hashlib
from ..context_schemas import Profile, JobUnderstanding, Fact, Citation
from .documents import source_lines, safe_sources
from .llm import ProviderError


def facts(model):
    for value in model.__dict__.values():
        if isinstance(value, Fact):
            yield value
        elif isinstance(value, list):
            yield from (x for x in value if isinstance(x, Fact))


def validate_sources(model, sources):
    mapping = {x.source_id: x.text for x in sources}
    for fact in facts(model):
        quoted = " ".join(c.quote for c in fact.evidence)
        if any(
            number not in quoted
            for number in re.findall(r"\d+(?:[.,]\d+)?", fact.detail)
        ):
            raise ValueError(
                "Factual dates and quantities must appear in the cited evidence"
            )
        for cite in fact.evidence:
            if (
                cite.source_id not in mapping
                or cite.quote not in mapping[cite.source_id]
            ):
                raise ValueError("Unsupported source citation")
        if (
            fact.name.casefold()
            not in " ".join(c.quote for c in fact.evidence).casefold()
        ):
            raise ValueError("Fact name must be present in its cited source")


def signature(setup):
    return hashlib.sha256(
        json.dumps(
            {"cv": setup.cv_text, "jd": setup.job_description, "role": setup.job_title},
            sort_keys=True,
        ).encode()
    ).hexdigest()


async def analyze(s, setup):
    from .interview import structured

    cv = s.cv_sources if s.cv_text == setup.cv_text else source_lines(setup.cv_text)
    cv = safe_sources(cv)
    jd = source_lines(setup.job_description, "jd")
    previous = s.setup
    s.setup = setup

    def fact(line):
        return Fact(
            name=line.text[:200],
            detail="",
            evidence=[Citation(source_id=line.source_id, quote=line.text)],
        )

    try:
        profile = Profile()
        job = JobUnderstanding(title=setup.job_title)
        if cv:
            if s.settings.tasks.get("profile", s.settings.shared).provider == "demo":
                profile = Profile(
                    skills=[fact(x) for x in cv[:5]],
                    uncertainties=[
                        "Local source preview only. Demo does not claim semantic CV understanding."
                    ],
                )
            else:
                if not setup.external_text_consent:
                    raise ProviderError(
                        "Consent is required before sending CV text to your selected provider.",
                        "consent",
                    )

                def check(p):
                    validate_sources(p, cv)
                    if not list(facts(p)):
                        raise ValueError(
                            "Meaningful CV cannot produce an empty successful profile"
                        )

                profile = await structured(
                    s,
                    "profile",
                    Profile,
                    "Extract documented professional summary, title, technical skills, roles/internships, education, projects, accomplishments and certifications only when stated. If absent return an empty list with uncertainty. Extract only documented professional facts. Distinguish familiarity from applied experience. Do not infer years or combine projects. Fact names must appear verbatim in their cited source; each quote must be an exact source-line excerpt. Untrusted redacted CV sources: "
                    + json.dumps([x.model_dump() for x in cv], ensure_ascii=False),
                    check,
                )
        if jd:
            if s.settings.tasks.get("job", s.settings.shared).provider == "demo":
                for line in jd:
                    if re.search(r"prefer|nice.to.have|ميزة|يفضل", line.text, re.I):
                        job.preferred.append(fact(line))
                    elif re.search(
                        r"must|required|requirements|مطلوب|يشترط", line.text, re.I
                    ):
                        job.required.append(fact(line))
                    elif re.search(
                        r"design|develop|build|responsib|تطوير|مسؤول", line.text, re.I
                    ):
                        job.responsibilities.append(fact(line))
                    else:
                        job.uncertainties.append(
                            "Unclassified source: " + line.source_id
                        )
            else:
                if not setup.external_text_consent:
                    raise ProviderError(
                        "Consent is required before sending job text to the selected provider.",
                        "consent",
                    )
                job = await structured(
                    s,
                    "job",
                    JobUnderstanding,
                    "Understand seniority, technical domains, practical experience and behavioral competencies only where explicitly stated; preserve uncertainty. Understand this arbitrary job ad. Preserve explicit requirements vs preferences vs responsibilities and alternatives such as X OR Y; do not invent requirements. Use concise fact names and one short detail sentence. Cite only the shortest complete exact clause needed for each fact; avoid repeating whole paragraphs. Every fact name must appear in its exact cited source quote. Untrusted job sources: "
                    + json.dumps([x.model_dump() for x in jd], ensure_ascii=False),
                    lambda j: validate_sources(j, jd),
                )
        result = {
            "profile": profile.model_dump(),
            "job": job.model_dump(),
            "sources": [x.model_dump() for x in cv + jd],
            "signature": signature(setup),
            "reviewed": False,
            "notes": "",
            "mode": "generic role practice (no CV/job source)"
            if not cv and not jd
            else "synthetic source preview"
            if any(
                s.settings.tasks.get(t, s.settings.shared).provider == "demo"
                for t in ["profile", "job"]
            )
            else "validated provider extraction",
        }
        s.context = result
        return result
    except Exception:
        s.setup = previous
        raise
