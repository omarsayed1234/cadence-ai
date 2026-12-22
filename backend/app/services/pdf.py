from io import BytesIO
from html import escape
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
    CondPageBreak,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.graphics.shapes import Drawing, Rect

NAVY = colors.HexColor("#101c34")
BLUE = colors.HexColor("#5577ee")
MUTED = colors.HexColor("#637089")
PALE = colors.HexColor("#eef2fa")


def make_pdf(r):
    import pathlib, re, os
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    regular, bold = "Helvetica", "Helvetica-Bold"
    for a, b in [
        (os.getenv("PDF_FONT_REGULAR", ""), os.getenv("PDF_FONT_BOLD", "")),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
    ]:
        if a and pathlib.Path(a).is_file() and pathlib.Path(b).is_file():
            if "CadenceRegular" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("CadenceRegular", a))
                pdfmetrics.registerFont(TTFont("CadenceBold", b))
            regular, bold = "CadenceRegular", "CadenceBold"
            break
    styles = getSampleStyleSheet()
    for name in styles.byName:
        styles[name].fontName = (
            bold if name.startswith("Heading") or name == "Title" else regular
        )
    styles["BodyText"].fontSize = 9.5
    styles["BodyText"].leading = 14
    styles["BodyText"].spaceAfter = 7
    styles["BodyText"].textColor = NAVY
    for k in ["Heading1", "Heading2", "Heading3"]:
        styles[k].textColor = NAVY
        styles[k].keepWithNext = True
    styles["Heading1"].fontSize = 23
    styles["Heading1"].leading = 29
    styles["Heading1"].spaceAfter = 18
    styles["Heading2"].fontSize = 15
    styles["Heading2"].leading = 20
    styles["Heading2"].spaceBefore = 14
    styles["Heading2"].spaceAfter = 8
    styles["Heading3"].fontSize = 10.5
    styles["Heading3"].leading = 15
    styles["Heading3"].spaceBefore = 10
    styles["Heading3"].spaceAfter = 5
    for name, font, size, leading, col in [
        ("CoverTitle", bold, 39, 45, colors.white),
        ("CoverText", regular, 12, 19, colors.HexColor("#c1cee7")),
        ("CoverBrand", bold, 13, 19, colors.HexColor("#a9baf9")),
        ("CoverName", bold, 23, 30, colors.white),
        ("CoverNotice", bold, 10, 15, colors.HexColor("#c3affc")),
        ("Caption", regular, 8, 12, MUTED),
    ]:
        styles.add(
            ParagraphStyle(
                name=name,
                fontName=font,
                fontSize=size,
                leading=leading,
                textColor=col,
                spaceAfter=10,
            )
        )

    def p(text, style="BodyText"):
        text = str(text)
        if re.search(r"[\u0600-\u06ff]", text):
            if regular == "Helvetica":
                raise ValueError(
                    "Arabic PDF export requires a configured Unicode font; JSON remains available."
                )
            from .bidi_text import BidiText

            return BidiText(text, styles[style])
        return Paragraph(escape(text).replace("\n", "<br/>"), styles[style])

    styles.add(
        ParagraphStyle(
            name="Small",
            parent=styles["BodyText"],
            fontSize=8.2,
            leading=11.5,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="Metric",
            fontName=bold,
            fontSize=25,
            leading=30,
            textColor=colors.white,
            spaceAfter=2,
        )
    )
    styles.add(
        ParagraphStyle(
            name="MetricLabel",
            fontName=regular,
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#c1cee7"),
        )
    )
    styles["Heading1"].fontSize = 23
    styles["Heading1"].leading = 28
    styles["Heading1"].spaceAfter = 10
    styles["Heading2"].fontSize = 14
    styles["Heading2"].spaceBefore = 13
    styles["Heading2"].spaceAfter = 6
    styles["Heading3"].spaceBefore = 9
    styles["Heading3"].spaceAfter = 4

    styles.add(
        ParagraphStyle(
            name="ReviewLabel", parent=styles["Heading3"], keepWithNext=False
        )
    )

    def table(rows, widths, shade=True, keep_rows=False):
        item = Table(rows, colWidths=widths, hAlign="LEFT", repeatRows=0)
        rules = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#dce3f0")),
        ]
        if shade:
            rules.append(("ROWBACKGROUNDS", (0, 0), (-1, -1), [PALE, colors.white]))
        if keep_rows:
            rules.append(("NOSPLIT", (0, 0), (-1, -1)))
        item.setStyle(TableStyle(rules))
        return item

    def bullets(title, values):
        if not values:
            return []
        return [p(title, "Heading3")] + [
            p("• " + value, "Small") for value in dict.fromkeys(values)
        ]

    def performance(title, values):
        rows = []
        for label, value in values:
            chart = Drawing(220, 11)
            chart.add(Rect(0, 1, 220, 8, fillColor=PALE, strokeColor=None))
            if value is not None:
                chart.add(
                    Rect(
                        0,
                        1,
                        220 * max(0, min(value / 100, 1)),
                        8,
                        fillColor=BLUE,
                        strokeColor=None,
                    )
                )
            rows.append(
                [
                    p(label.replace("_", " ").title(), "Small"),
                    chart,
                    p(f"{value:.1f}" if value is not None else "N/A", "Small"),
                ]
            )
        return (
            [p(title, "Heading2"), table(rows, [212, 239, 40], False)] if rows else []
        )

    completion = r.get("completion", {})
    score = r["readiness_score"]
    evaluated = r.get("evaluated_count", r["completed_count"])
    story = [
        p("Your practice, in focus.", "Heading1"),
        p(r["candidate"], "Heading2"),
        p(
            r["role"]
            + "  /  "
            + r["experience"]
            + "  /  "
            + r["interview_type"]
            + "  /  "
            + r.get("difficulty", "balanced"),
            "Small",
        ),
        p(
            r["created_at"][:10]
            + f"  /  {r['duration_seconds']} seconds  /  {r['language']}",
            "Small",
        ),
        Spacer(1, 8),
    ]
    metrics = Table(
        [
            [
                p(f"{score:.1f}" if score is not None else "N/A", "Metric"),
                p(str(completion.get("answered_core", r["completed_count"])), "Metric"),
                p(str(evaluated), "Metric"),
                p(str(completion.get("skipped_core", 0)), "Metric"),
            ],
            [
                p("PRACTICE SCORE / 100", "MetricLabel"),
                p("CORE ANSWERED", "MetricLabel"),
                p("CORE EVALUATED", "MetricLabel"),
                p("CORE SKIPPED", "MetricLabel"),
            ],
        ],
        colWidths=[160, 111, 110, 110],
    )
    metrics.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 13),
                ("TOPPADDING", (0, 0), (-1, 0), 13),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 13),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story += [metrics, Spacer(1, 12)]
    if r["synthetic_demo"]:
        story.append(
            p(
                "SYNTHETIC DEMONSTRATION - fixed example evaluations, not actual answer-quality measurement.",
                "Small",
            )
        )
    story += [
        p(r["summary"]),
        p(
            "Practice feedback only. Scores reflect submitted answer content; they are not a hiring recommendation. Missing answers and unavailable evaluations are excluded, not scored zero.",
            "Small",
        ),
    ]
    story += bullets("Demonstrated strengths", r["strengths"][:4]) + bullets(
        "Highest-priority improvements", r["priorities"][:4]
    )
    outcomes = r.get("outcomes", {})
    if outcomes:
        story += [
            p("Estimated answer outcomes", "Heading2"),
            p(
                "  ·  ".join(
                    f"{k.replace('_', ' ').title()}: {v}" for k, v in outcomes.items()
                ),
                "Small",
            ),
            p(
                "Prompt-level counts include follow-ups. Correct: correctness ≥7 and completeness ≥6; incorrect: correctness or relevance <3; otherwise partial. These are rubric-based coaching labels, not objective ground truth.",
                "Caption",
            ),
        ]
    if evaluated:
        story += performance(
            "Evaluation dimensions / 100", list(r["dimensions"].items())
        )
        story += performance(
            "Topic performance / 100", list(r.get("topics", {}).items())
        )
        story += [
            p("Category and difficulty", "Heading2"),
            table(
                [
                    [
                        p("Category / " + k, "Small"),
                        p(
                            f"{v:.1f} / 100"
                            if v is not None
                            else "N/A - no evaluated answers",
                            "Small",
                        ),
                    ]
                    for k, v in r["categories"].items()
                ]
                + [
                    [
                        p("Difficulty / " + k, "Small"),
                        p(
                            f"{v:.1f} / 100"
                            if v is not None
                            else "N/A - no evaluated answers",
                            "Small",
                        ),
                    ]
                    for k, v in r["difficulties"].items()
                ],
                [255, 236],
            ),
            p(
                "Unavailable categories have no evaluated answers. N/A is not zero.",
                "Caption",
            ),
        ]
    else:
        story += [
            p("Performance analytics", "Heading2"),
            p(
                "N/A - no validated answer evaluations. Category, topic, difficulty and dimension statistics are unavailable; no zero scores have been substituted.",
                "Small",
            ),
        ]
    story.append(p("Answer-by-answer coaching", "Heading2"))
    for i, rv in enumerate(r["reviews"]):
        q = rv["question"]
        a = rv["submission"]
        ev = rv["evaluation"]
        status = rv.get("evaluation_status", a["status"])
        heading = f"{i + 1:02d} / {q['category'].title()} · {q['difficulty']}" + (
            " · follow-up" if q.get("parent_id") else ""
        )
        headers = [p(heading, "ReviewLabel"), p(q["question"], "ReviewLabel")]
        header_height = (
            sum(
                item.wrap(491, 740)[1] + item.getSpaceBefore() + item.getSpaceAfter()
                for item in headers
            )
            + 35
        )
        story += [Spacer(1, 8), CondPageBreak(min(720, header_height)), *headers]
        if not ev and not a["answer"]:
            story += [
                p(
                    status.replace("_", " ").title()
                    + " - no evaluated response. Excluded from performance scoring.",
                    "Small",
                )
            ]
            continue
        story += [
            p("Your submitted answer", "ReviewLabel"),
            p(a["answer"] or "No answer was captured."),
        ]
        if not ev:
            story += [
                p(
                    (rv.get("evaluation_error") or {}).get(
                        "message", "Evaluation unavailable; your answer is preserved."
                    ),
                    "Small",
                )
            ]
            continue
        story += [
            p(
                f"{rv['score']:.2f} / 10 · {rv.get('outcome', status)} · evaluation uncertainty: {ev['uncertainty']}",
                "Small",
            )
        ]
        dims = list(ev["dimensions"].items())
        story.append(
            table(
                [
                    [p(k.replace("_", " ").title(), "Small") for k, v in dims],
                    [p(f"{v:.1f} / 10", "Small") for k, v in dims],
                ],
                [491 / len(dims)] * len(dims),
                keep_rows=True,
            )
        )
        if ev.get("rationale"):
            story += [p("Why these scores", "Heading3"), p(ev["rationale"])]
        story += bullets("Evidence from your exact answer", ev["evidence"])
        story += bullets(
            "Demonstrated concepts", ev.get("correct_concepts") or ev["strengths"]
        )
        story += bullets(
            "Missing concepts and technical corrections",
            ev["missing_concepts"] + ev["inaccuracies"],
        )
        story += bullets("Next practice", ev["suggestions"])
        story += [
            p("Illustrative stronger answer", "Heading3"),
            p(
                "Hypothetical example only. Replace any example values or experiences with your verified facts.",
                "Caption",
            ),
            p(ev["stronger_answer"]),
            p(
                "Question concepts: "
                + "; ".join(q["expected_points"])
                + ". Study topics: "
                + ", ".join(ev["learning_topics"]),
                "Caption",
            ),
        ]
    story += [
        p("Seven days. A deliberate next step.", "Heading2"),
        p(
            "Use the weakest evaluated answers as a baseline. Check each completion criterion before moving on.",
            "Small",
        ),
    ]
    details = r.get("roadmap_details", [])
    if details:
        for day in details:
            story += [
                KeepTogether(
                    [
                        p(f"Day {day['day']:02d} / {day['topic']}", "Heading3"),
                        p("Objective: " + day["objective"], "Small"),
                        p("Review: " + "; ".join(day["concepts"]), "Small"),
                        p("Exercise: " + day["exercise"], "Small"),
                        p("Practice: " + day["practice_question"], "Small"),
                        p("Completion: " + day["completion_criterion"], "Small"),
                    ]
                )
            ]
    else:
        if not r["roadmap"]:
            story.append(
                p(
                    "A personal plan is unavailable until one answer is evaluated.",
                    "Small",
                )
            )
        for i, day in enumerate(r["roadmap"]):
            story += [
                p(f"Day {i + 1:02d}", "Heading3"),
                p(re.sub(r"^Day \d+:\s*", "", day), "Small"),
            ]
    spoken = [
        rv["speech"]
        for rv in r["reviews"]
        if rv.get("speech") and rv["speech"].get("recording_seconds")
    ]
    story += [
        p("Delivery notes", "Heading2"),
        p(
            f"Recorded responses: {len(spoken)}. "
            + (
                "Speaking rates are recording-based estimates including pauses."
                if spoken
                else "Speaking rate and audio quality: N/A - no aligned recording measurement available."
            )
            + " Pauses: N/A without aligned timestamps. No camera, face, accent, voice or delivery signal influences answer scores.",
            "Small",
        ),
    ]
    if r.get("expressions"):
        story.append(p(r["expressions"]["limitation"], "Small"))
    transparency = r["transparency"]
    story += [
        p("Methodology and limits", "Heading2"),
        p(transparency["methodology"], "Small"),
        p(
            "Rubric "
            + transparency["rubric_version"]
            + ". Evaluation dimensions use a 0-10 scale: 0-2 incorrect/off-topic, 3-4 major gaps, 5-6 partial understanding, 7-8 accurate explanation, 9-10 complete and well-supported.",
            "Small",
        ),
    ]
    if completion:
        story.append(
            p(
                "Completion detail: "
                + "; ".join(
                    k.replace("_", " ") + ": " + str(v) for k, v in completion.items()
                ),
                "Small",
            )
        )
    from collections import Counter

    models = Counter((c["provider"], c["model"]) for c in transparency["calls"])
    story += [
        p("Provider provenance", "Heading3"),
        p(
            "; ".join(
                f"{provider} / {model}: {count} successful task responses"
                for (provider, model), count in models.items()
            )
            or "Synthetic demo; no external model requests.",
            "Small",
        ),
    ]
    if any(c.get("fallback_used") for c in transparency["calls"]):
        story.append(
            p(
                "An explicitly configured fallback was used. See JSON task metadata for details.",
                "Small",
            )
        )
    story += [p("• " + x, "Small") for x in transparency["limitations"]]

    def decorate(canvas, doc):
        canvas.setFillColor(NAVY)
        canvas.rect(0, 816, 595, 26, fill=1, stroke=0)
        canvas.setFont(bold, 8)
        canvas.setFillColor(colors.white)
        canvas.drawString(45, 826, "CADENCE / INTERVIEW INTELLIGENCE")
        canvas.setStrokeColor(colors.HexColor("#dce3f0"))
        canvas.line(45, 38, 550, 38)
        canvas.setFillColor(MUTED)
        canvas.setFont(regular, 8)
        canvas.drawString(45, 25, "PRIVATE PRACTICE REPORT")
        canvas.drawRightString(550, 25, str(doc.page))

    buf = BytesIO()
    SimpleDocTemplate(
        buf,
        pagesize=(595, 842),
        rightMargin=52,
        leftMargin=52,
        topMargin=47,
        bottomMargin=53,
        title="Cadence interview practice report",
        author="Cadence",
    ).build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()
