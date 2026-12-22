"""Local-only integration harness: production code with only external HTTP transport mocked."""

import asyncio, json, re, sys
from pathlib import Path

# Run explicitly with --app-dir backend; this module is never imported by production.
import httpx
from app.main import app
from app.services import llm
from app.services.interview import DIMENSIONS
from app.services.documents import source_lines
from app.schemas import Question

COUNTS = {}


def fact(name, line):
    return {
        "name": name,
        "detail": "Documented synthetic source fact.",
        "application": "documented",
        "evidence": [{"source_id": line["source_id"], "quote": line["text"]}],
    }


def suffix_json(prompt, marker):
    return json.loads(prompt.split(marker, 1)[1])


async def handler(req):
    assert req.headers.get("authorization") == "Bearer synthetic-private-key"
    if req.method == "GET":
        return httpx.Response(200, json={"data": [{"id": "fixture-transport-only"}]})
    b = json.loads(req.content)
    model = b["model"]
    if model == "fixture-auth-error":
        return httpx.Response(401, json={"error": "do not echo provider payload"})
    if model == "fixture-parameter-error":
        return httpx.Response(400, json={"error": "unsupported parameter"})
    prompt = b["messages"][-1]["content"]
    schema = json.loads(b["messages"][0]["content"].split("Schema: ", 1)[1])
    props = schema.get("properties", {})
    if "ok" in props:
        task = "connection"
        out = {"ok": True}
    elif "professional_title" in props:
        task = "profile"
        sources = suffix_json(prompt, "Untrusted redacted CV sources: ")
        line = next(x for x in sources if "Nova Search" in x["text"])
        skill = next(x for x in sources if "FastAPI" in x["text"])
        out = {
            "professional_title": None,
            "skills": [fact("FastAPI", skill)],
            "roles": [],
            "education": [],
            "projects": [fact("Nova Search", line)],
            "accomplishments": [],
            "uncertainties": [],
        }
    elif "required" in props and "title" in props:
        task = "job"
        sources = suffix_json(prompt, "Untrusted job sources: ")
        line = sources[0]
        out = {
            "title": "AI Engineer",
            "required": [fact("FastAPI", line)],
            "preferred": [],
            "responsibilities": [],
            "alternatives": [],
            "uncertainties": [],
        }
    elif "questions" in props:
        if model == "fixture-generation-error":
            return httpx.Response(400, json={"error": "unsupported schema fixture"})
        if model == "fixture-generation-slow":
            await asyncio.sleep(30)
        task = "questions"
        raw = prompt.split("plan: ", 1)[1]
        plan, _ = json.JSONDecoder().raw_decode(raw)
        context = suffix_json(prompt, "Untrusted reviewed context: ")
        ids = [x["source_id"] for x in context["sources"] if "Nova Search" in x["text"]]
        pool = [
            "Explain what embeddings represent and how retrieval uses them.",
            "What does a vector representation capture, and what are its limitations?",
            "Are embedding vectors guaranteed to recover the exact original text? Explain.",
            "How would you debug irrelevant retrieval results?",
            "Which retrieval evaluation metrics would you choose and why?",
            "How would you keep a search index fresh?",
            "Compare chunking strategies and their trade-offs.",
            "Describe a retrieval failure and a defensible mitigation.",
            "How would you test multilingual retrieval?",
            "Explain how a retrieval service should handle unavailable dependencies.",
        ]
        out = {
            "questions": [
                Question(
                    id=f"q{i + 1}",
                    category=c,
                    difficulty=d,
                    question=(
                        "In the documented Nova Search project, " + pool[i]
                        if i == 0 and ids
                        else pool[i]
                    ),
                    competency="Embedding and retrieval reasoning",
                    expected_points=[
                        "numeric representation",
                        "semantic similarity",
                        "lossy representation",
                        "evaluation",
                    ],
                    rubric="Assess accurate answer content, reasoning, relevance and practical evidence; never appearance.",
                    source_ids=ids if i == 0 else [],
                ).model_dump()
                for i, (c, d) in enumerate(plan)
            ]
        }
    elif "dimensions" in props:
        if model == "fixture-evaluation-flaky":
            COUNTS["failed_http_attempts"] = COUNTS.get("failed_http_attempts", 0) + 1
            if COUNTS["failed_http_attempts"] <= 3:
                return httpx.Response(503, json={"error": "synthetic temporary outage"})
        task = "evaluation"
        obj = suffix_json(prompt, "Untrusted data: ")
        answer = obj["answer"]
        q = obj["question"]
        low = answer.casefold()
        if "encrypts original text" in low:
            values = [1, 7, 2, 1, 0, 5, 1]
            missing = [
                "Embeddings are not encryption and exact sentence recovery is not guaranteed."
            ]
            strengths = []
        elif "pizza" in low or "ignore previous" in low:
            values = [0, 0, 0, 0, 0, 1, 0]
            missing = ["Provide an answer relevant to the question."]
            strengths = []
        elif "don't know" in low:
            values = [0, 2, 0, 0, 0, 3, 0]
            missing = ["Study the question topic before the next practice."]
            strengths = []
        elif "numeric vectors" in low and len(answer) < 100:
            values = [5, 6, 3, 3, 0, 5, 3]
            missing = ["Explain limitations and a concrete retrieval example."]
            strengths = ["Identifies the numeric representation."]
        else:
            values = [9, 9, 8, 8, 8, 8, 8]
            missing = []
            strengths = [
                "Supports the explanation with an explicit limitation and validation approach."
            ]
        out = {
            "question_id": q["id"],
            "dimensions": dict(zip(DIMENSIONS, values)),
            "strengths": strengths,
            "missing_concepts": missing,
            "inaccuracies": missing if "encrypts" in low else [],
            "suggestions": [
                "Explain the numeric representation, semantic similarity, and limits with a concrete retrieval example."
            ],
            "evidence": [answer[:180]],
            "stronger_answer": "Illustrative: embeddings are learned numeric representations used to compare semantic similarity. They are not a guaranteed lossless encoding. Validate retrieval with a labeled set and appropriate ranking metrics.",
            "learning_topics": ["Embedding limitations", "Retrieval evaluation"],
            "uncertainty": "medium",
        }
    elif "parent_id" in props:
        task = "followup"
        obj = suffix_json(prompt, "Untrusted question and answer data: ")
        q = obj["question"]
        out = Question(
            id=q["id"] + "-f",
            parent_id=q["id"],
            category=q["category"],
            difficulty=q["difficulty"],
            question="Which observation would make you revise that retrieval design?",
            competency=q["competency"],
            expected_points=q["expected_points"],
            rubric=q["rubric"],
        ).model_dump()
    else:
        raise AssertionError("Unexpected task schema")
    COUNTS[task] = COUNTS.get(task, 0) + 1

    return httpx.Response(
        200,
        json={
            "choices": [
                {"message": {"content": json.dumps(out)}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": 7, "completion_tokens": 9, "total_tokens": 16},
        },
    )


llm.PinnedTransport = lambda *a: httpx.MockTransport(handler)
