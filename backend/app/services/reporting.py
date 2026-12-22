import time
from collections import defaultdict, Counter
from datetime import datetime, timezone
from statistics import mean
from ..schemas import Report
from .interview import score, WEIGHTS


def outcome(review):
    ev = review.get("evaluation")
    if not ev:
        return review.get("evaluation_status", "unavailable")
    dims = ev["dimensions"]
    if dims["correctness"] < 3 or dims["relevance"] < 3:
        return "incorrect"
    if dims["correctness"] < 7 or dims["completeness"] < 6:
        return "partial"
    return "correct"


def study_plan(reviews):
    available = sorted(
        (r for r in reviews if r.get("evaluation")), key=lambda r: r["score"]
    )
    if not available:
        return []
    actions = [
        (
            "Explain the core concept",
            "Write a concise explanation, then compare it with the corrections in this report.",
            "State three accurate points and correct one identified gap.",
        ),
        (
            "Apply the concept",
            "Build a minimal example or a small worked design that demonstrates the concept.",
            "Show one working example and one failing edge case.",
        ),
        (
            "Compare engineering choices",
            "Write a decision table comparing two approaches, assumptions and failure modes.",
            "Explain two trade-offs and choose an approach for a stated constraint.",
        ),
        (
            "Debug a failure",
            "Create or describe a failing case, collect evidence and isolate the cause before proposing a fix.",
            "Provide a reproducible failure, diagnosis and verification step.",
        ),
        (
            "Validate the approach",
            "Design a small test set or experiment with normal, boundary and adversarial inputs.",
            "Define one measurable metric, baseline and pass criterion.",
        ),
        (
            "Defend the decision",
            "Answer the practice question aloud or in writing; handle a follow-up about limitations.",
            "Give a two-minute explanation with one concrete example and one limitation.",
        ),
        (
            "Measure improvement",
            "Re-answer the weakest original question without reading the model example, then compare the evidence.",
            "Identify at least one corrected misconception and one remaining uncertainty.",
        ),
    ]
    result = []
    for i, (objective, exercise, criterion) in enumerate(actions):
        review = available[i % len(available)]
        ev = review["evaluation"]
        q = review["question"]
        topic = (ev["learning_topics"] or [q["competency"]])[0]
        result.append(
            {
                "day": i + 1,
                "topic": topic,
                "objective": objective + ": " + topic,
                "concepts": list(
                    dict.fromkeys(
                        ev["missing_concepts"]
                        + ev["inaccuracies"]
                        + q["expected_points"]
                    )
                )[:3],
                "exercise": exercise,
                "practice_question": q["question"],
                "completion_criterion": criterion,
            }
        )
    return result


async def build_report(s):
    start = time.perf_counter()
    reviews = []
    from .interview import evaluate, speech_metrics

    failures = []
    quota_exhausted = False
    for item in s.answers:
        q = next(q for q in s.questions if q.id == item.question_id)
        ev = None
        error = None
        if item.status == "answered":
            import hashlib

            key = q.id + ":" + hashlib.sha256(item.answer.encode()).hexdigest()
            ev = s.evaluation_cache.get(key)
            if ev is None:
                try:
                    if quota_exhausted:
                        from .llm import ProviderError

                        raise ProviderError(
                            "Evaluation paused until provider quota resets.",
                            "rate_limit",
                        )
                    ev = await evaluate(s, q, item.answer)
                    s.evaluation_cache[key] = ev
                except Exception as exc:
                    quota_exhausted = (
                        quota_exhausted or getattr(exc, "kind", None) == "rate_limit"
                    )
                    error = {
                        "question_id": q.id,
                        "kind": getattr(exc, "kind", "evaluation_failed"),
                        "message": "Evaluation unavailable. Retry this report; your exact answer has been preserved.",
                    }
                    failures.append(error)
        reviews.append(
            {
                "question": q.model_dump(),
                "evaluation_status": "evaluated"
                if ev
                else "evaluation_failed"
                if error
                else item.status,
                "evaluation_error": error,
                "submission": item.model_dump(exclude={"request_id"}),
                "evaluation": ev.model_dump() if ev else None,
                "score": score(ev) if ev else None,
                "speech": speech_metrics(item, s.setup.language)
                if s.setup.speech_analytics
                else None,
            }
        )
    evaluated = [r for r in reviews if r["score"] is not None]
    # Follow-ups enrich the parent score instead of changing the weight of a parent question.
    grouped = defaultdict(list)
    for r in evaluated:
        grouped[r["question"]["parent_id"] or r["question"]["id"]].append(r["score"])
    parent_scores = {k: round(mean(v), 4) for k, v in grouped.items()}
    overall = round(mean(parent_scores.values()) * 10, 2) if parent_scores else None
    dimensions = {}
    for dimension in WEIGHTS:
        by_core = defaultdict(list)
        for review in evaluated:
            by_core[review["question"]["parent_id"] or review["question"]["id"]].append(
                review["evaluation"]["dimensions"][dimension]
            )
        dimensions[dimension] = (
            round(mean(mean(vals) for vals in by_core.values()) * 10, 2)
            if by_core
            else None
        )

    def breakdown(field):
        result = {}
        keys = (
            ["technical", "behavioral", "problem-solving", "situational"]
            if field == "category"
            else ["easy", "medium", "hard"]
        )
        for key in keys:
            vals = [
                parent_scores[q.id]
                for q in s.questions
                if not q.parent_id
                and q.id in parent_scores
                and getattr(q, field) == key
            ]
            result[key] = round(mean(vals) * 10, 2) if vals else None
        return result

    gaps = list(
        dict.fromkeys(g for r in evaluated for g in r["evaluation"]["missing_concepts"])
    )
    strengths = list(
        dict.fromkeys(g for r in evaluated for g in r["evaluation"]["strengths"])
    )
    topics = list(
        dict.fromkeys(g for r in evaluated for g in r["evaluation"]["learning_topics"])
    )
    summary = (
        f"Reviewed {len(evaluated)} answered prompts across {len(parent_scores)} core questions. "
        + (
            "Focus your next practice on " + "; ".join(gaps[:3]) + "."
            if gaps
            else "Use the question reviews to choose a concrete next practice target."
            if evaluated
            else "No answer-quality assessment or personal learning plan is available until an answer is evaluated."
        )
    )
    # Reports are a deterministic snapshot of validated question evaluations.
    narrative_status = "validated_snapshot_no_additional_model_call"
    for q in s.questions:
        if not any(a.question_id == q.id for a in s.answers):
            reviews.append(
                {
                    "question": q.model_dump(),
                    "submission": {
                        "question_id": q.id,
                        "answer": "",
                        "status": "not_submitted",
                        "source": "text",
                        "duration_seconds": None,
                    },
                    "evaluation": None,
                    "score": None,
                    "speech": None,
                    "evaluation_status": "not_submitted",
                    "evaluation_error": None,
                }
            )
    core = {q.id for q in s.questions if not q.parent_id}
    core_answers = [a for a in s.answers if a.question_id in core]
    completion = {
        "scheduled_core": s.setup.question_count,
        "submitted_core": len(core_answers),
        "answered_core": sum(a.status == "answered" for a in core_answers),
        "evaluated_core": len(parent_scores),
        "skipped_core": sum(a.status == "skipped" for a in core_answers),
        "no_answer_core": sum(a.status == "no_answer" for a in core_answers),
        "not_captured_core": sum(
            a.status == "transcription_failed" for a in core_answers
        ),
        "unsubmitted_core": s.setup.question_count - len(core_answers),
        "failed_evaluations": len(failures),
        "submitted_followups": sum(a.question_id not in core for a in s.answers),
    }
    for review in reviews:
        review["outcome"] = outcome(review)
    outcomes = dict(Counter(review["outcome"] for review in reviews))
    topic_groups = defaultdict(list)
    for question in s.questions:
        if not question.parent_id and question.id in parent_scores:
            topic_groups[question.competency].append(parent_scores[question.id] * 10)
    topics = {
        question.competency: (
            round(mean(topic_groups[question.competency]), 2)
            if topic_groups[question.competency]
            else None
        )
        for question in s.questions
        if not question.parent_id
    }
    roadmap_details = study_plan(reviews)
    observations = s.observations
    valid = [o for o in observations if o.get("state") == "valid"]
    expressions = None
    if s.setup.expressions and len(valid) >= 3:
        expressions = {
            "experimental": True,
            "valid_count": len(valid),
            "total_count": len(observations),
            "coverage": len(valid) / len(observations),
            "distribution": dict(Counter(o["label"] for o in valid)),
            "mean_confidence": mean(o["confidence"] for o in valid),
            "timeline": observations,
            "limitation": "Estimated visible expression categories only. Not internal emotion, competence, personality or hiring suitability. Never used in any score.",
        }
    demo = any(
        s.settings.tasks.get(t, s.settings.shared).provider == "demo"
        for t in ["questions", "evaluation"]
    )
    report = {
        "schema_version": "1.0.0",
        "synthetic_demo": demo,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "candidate": s.setup.candidate_name,
        "role": s.setup.job_title,
        "experience": s.setup.experience,
        "interview_type": s.setup.interview_type,
        "language": s.setup.language,
        "duration_seconds": round(
            max(0, (s.ended_at or time.time()) - (s.started_at or s.created))
        ),
        "question_count": s.setup.question_count,
        "completed_count": completion["answered_core"],
        "evaluated_count": len(parent_scores),
        "completion": completion,
        "difficulty": s.setup.difficulty,
        "evaluation_failures": failures,
        "readiness_score": overall,
        "parent_scores": parent_scores,
        "dimensions": dimensions,
        "categories": breakdown("category"),
        "difficulties": breakdown("difficulty"),
        "summary": summary,
        "strengths": strengths,
        "priorities": gaps[:5],
        "roadmap": [
            day["objective"]
            + ". "
            + day["exercise"]
            + " Completion: "
            + day["completion_criterion"]
            for day in roadmap_details
        ],
        "roadmap_details": roadmap_details,
        "outcomes": outcomes,
        "topics": topics,
        "reviews": reviews,
        "expressions": expressions,
        "skill_gaps": [
            {
                "concept": g,
                "priority": "high",
                "question_ids": [
                    r["question"]["id"]
                    for r in evaluated
                    if g in r["evaluation"]["missing_concepts"]
                ],
            }
            for g in gaps
        ],
        "transparency": {
            "rubric_version": "2.0.0",
            "methodology": "Weighted seven-dimension question scores (0–10). Mean parent and follow-up scores per core question; equal mean of available core questions, scaled to 0–100. Skipped, missing, failed transcription and unavailable evaluations are excluded and reported as missing, never zero. Face and speech metrics have zero scoring weight.",
            "weights": WEIGHTS,
            "calls": s.calls,
            "source_context_reviewed": bool(s.context and s.context.get("reviewed")),
            "runtime_notices": s.runtime_notices,
            "report_narrative": narrative_status,
            "processing_seconds": round(time.perf_counter() - start, 3),
            "missing_data": {
                "unanswered_core_questions": completion["unsubmitted_core"]
                + completion["no_answer_core"]
                + completion["not_captured_core"],
                "unevaluated_core_questions": s.setup.question_count
                - len(parent_scores),
                "failed_evaluations": len(failures),
                "skipped": sum(a.status == "skipped" for a in s.answers),
                "no_answer": sum(a.status == "no_answer" for a in s.answers),
                "transcription_failed": sum(
                    a.status == "transcription_failed" for a in s.answers
                ),
                "pauses": "Unavailable: aligned audio timestamps not collected",
                "expression_observations": len(valid),
            },
            "limitations": [
                "Interview practice only, not an employment decision.",
                "LLM evaluations are uncertain; verify technical feedback.",
                "Demo scores use fixed synthetic fixtures and do not measure your answer quality.",
            ]
            if demo
            else [
                "Interview practice only, not an employment decision.",
                "LLM evaluations are uncertain; verify technical feedback.",
            ],
            "modalities": {
                "text": True,
                "speech": any(a.source == "speech" for a in s.answers),
                "expressions": s.setup.expressions,
            },
        },
    }

    return Report.model_validate(report).model_dump()
