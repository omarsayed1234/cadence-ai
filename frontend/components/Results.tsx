"use client";
import { useState } from "react";
import {
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  LineChart,
  Line,
} from "recharts";
import {
  Download,
  FileJson,
  Printer,
  ArrowUpRight,
  FileText,
  ArrowRight,
  CheckCircle2,
} from "lucide-react";
import { api, download, clock } from "@/lib/api";
export default function Results({
  report: r,
  token,
  onNew,
  onError,
}: {
  report: any;
  token: string;
  onNew: () => void;
  onError: (s: string) => void;
}) {
  const radar = Object.entries(r.dimensions).map(([name, value]) => ({
    name: name.replaceAll("_", " "),
    value,
  }));
  const categories = Object.entries(r.categories).map(([name, value]) => ({
    name,
    value,
  }));
  async function save(kind: string) {
    try {
      await download(kind, token);
    } catch (e) {
      onError((e as Error).message);
    }
  }
  const speech = r.reviews.filter((x: any) => x.speech);
  const words = speech.reduce(
    (sum: number, x: any) => sum + x.speech.word_count,
    0,
  );
  const timed = speech.filter((x: any) => x.speech.recording_seconds);
  const duration = timed.reduce(
    (sum: number, x: any) => sum + x.speech.recording_seconds,
    0,
  );
  const spokenWords = timed.reduce(
    (sum: number, x: any) => sum + x.speech.word_count,
    0,
  );
  const [retryBusy, setRetryBusy] = useState(false);
  return (
    <>
      <div className="pageintro resultintro">
        <div>
          <h1>
            Turn insight <span>into progress.</span>
          </h1>
          <p>
            {r.candidate} · {r.role} ·{" "}
            {new Date(r.created_at).toLocaleDateString()}
          </p>
        </div>
        <div className="buttonrow">
          <button onClick={() => save("pdf")}>
            <Download size={16} />
            Download PDF
          </button>
          <button onClick={() => save("json")}>
            <FileJson size={16} />
            JSON
          </button>
          <button onClick={() => window.print()} aria-label="Print report">
            <Printer size={16} />
          </button>
        </div>
      </div>
      {r.synthetic_demo && (
        <div className="demobanner">
          <strong>Synthetic demonstration</strong> Fixed example evaluations
          illustrate the product. These scores do not assess your answer
          quality.
        </div>
      )}
      <div className="notice">
        <strong>Practice completion</strong>
        <p>
          {r.completion?.answered_core ?? r.completed_count} answered ·{" "}
          {r.completion?.skipped_core ?? 0} skipped ·{" "}
          {r.completion?.unsubmitted_core ?? 0} not submitted ·{" "}
          {r.evaluated_count ?? r.completed_count} core questions evaluated.
          Unavailable results are excluded from the performance denominator.
        </p>
      </div>
      {r.evaluation_failures?.length > 0 && (
        <div role="alert" className="errorbox">
          {r.evaluation_failures.length} answer evaluation(s) failed. Exact
          submitted answers are preserved; successful evaluations will not be
          charged/repeated on retry.
          <button
            disabled={retryBusy}
            onClick={async () => {
              setRetryBusy(true);
              try {
                await api("/api/report/retry-evaluations", token, "POST");
                window.location.reload();
              } catch (e) {
                onError((e as Error).message);
              } finally {
                setRetryBusy(false);
              }
            }}
          >
            Retry unavailable evaluations
          </button>
          {retryBusy && (
            <button
              onClick={async () => {
                try {
                  await api("/api/operations/cancel", token, "POST");
                } catch (e) {
                  onError((e as Error).message);
                }
              }}
            >
              Cancel evaluation retry
            </button>
          )}
        </div>
      )}
      {r.outcomes && (
        <div className="notice">
          <strong>Estimated answer outcomes</strong>
          <p>
            {Object.entries(r.outcomes)
              .map(([name, count]) => `${name.replaceAll("_", " ")}: ${count}`)
              .join(" · ")}
          </p>
          <small>
            Prompt-level counts include follow-ups. Rubric classifications
            describe this practice response, not the person.
          </small>
        </div>
      )}
      {r.topics && (
        <section className="panel">
          <div className="panelhead">
            <h2>Topic performance</h2>
            <span>/ 100</span>
          </div>
          <div className="panelbody">
            {Object.entries(r.topics).map(([topic, value]) => (
              <div className="datarow" key={topic}>
                <span>{topic}</span>
                <strong>{value === null ? "N/A" : String(value)}</strong>
              </div>
            ))}
          </div>
        </section>
      )}
      <div className="resulttop">
        <section className="panel scorepanel">
          <div
            className="scorering"
            style={
              { "--score": `${r.readiness_score ?? 0}%` } as React.CSSProperties
            }
          >
            <div>
              <strong>{r.readiness_score ?? "—"}</strong>
              <span>/ 100</span>
            </div>
          </div>
          <div>
            <span className="muted">SELF-ASSESSMENT READINESS</span>
            <h2>
              {r.synthetic_demo
                ? "Your demo, in focus."
                : "Your practice, in focus."}
            </h2>
            <p>{r.summary}</p>
            <small>
              {r.evaluated_count ?? r.completed_count} of {r.question_count}{" "}
              core questions evaluated · {clock(r.duration_seconds)}
            </small>
          </div>
        </section>
        <section className="panel summary">
          <span className="muted">YOUR NEXT MOVE</span>
          <h2>Make the next answer stronger.</h2>
          {r.priorities.length ? (
            r.priorities.slice(0, 3).map((p: string) => (
              <p key={p} className="priority">
                <ArrowUpRight size={17} />
                {p}
              </p>
            ))
          ) : (
            <p>Answer a practice question to identify your next priority.</p>
          )}
          <a href="#roadmap" className="textlink">
            Explore your roadmap <ArrowRight size={16} />
          </a>
        </section>
      </div>
      <div className="chartgrid">
        <section className="panel">
          <div className="panelhead">
            <h2>Performance profile</h2>
            <span className="muted">Content only</span>
          </div>
          <div
            className="chart"
            role="img"
            aria-label="Dimension performance radar"
          >
            <ResponsiveContainer width="100%" height={280}>
              <RadarChart data={radar}>
                <PolarGrid stroke="var(--line)" />
                <PolarAngleAxis
                  dataKey="name"
                  tick={{ fill: "var(--muted)", fontSize: 10 }}
                />
                <PolarRadiusAxis
                  domain={[0, 100]}
                  tick={false}
                  axisLine={false}
                />
                <Radar
                  isAnimationActive={false}
                  dataKey="value"
                  stroke="#7694ff"
                  fill="#6d7dff"
                  fillOpacity={0.22}
                />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Category breakdown</h2>
            <span className="muted">/ 100</span>
          </div>
          <div className="panelbody">
            {categories.map((x) => (
              <div className="barrow" key={x.name}>
                <div>
                  <span>{x.name}</span>
                  <strong>
                    {x.value === null ? "Unavailable" : String(x.value)}
                  </strong>
                </div>
                <div className="track">
                  <span style={{ width: `${x.value ?? 0}%` }} />
                </div>
              </div>
            ))}
            <small>
              Unavailable categories have no scored answers; they are not zero.
            </small>
          </div>
        </section>
      </div>
      <div className="chartgrid">
        <section className="panel">
          <div className="panelhead">
            <h2>Question scores</h2>
            <span className="muted">/ 10 · null means unavailable</span>
          </div>
          <div className="chart">
            <ResponsiveContainer width="100%" height={210}>
              <BarChart
                data={r.reviews.map((v: any) => ({
                  name: v.question.id,
                  score: v.score,
                }))}
              >
                <CartesianGrid stroke="var(--line)" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fill: "var(--muted)", fontSize: 11 }}
                />
                <YAxis
                  domain={[0, 10]}
                  tick={{ fill: "var(--muted)", fontSize: 11 }}
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--surface)",
                    border: "1px solid var(--line)",
                  }}
                />
                <Bar
                  isAnimationActive={false}
                  dataKey="score"
                  fill="#7694ff"
                  radius={[5, 5, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Difficulty & coverage</h2>
          </div>
          <div className="panelbody">
            {Object.entries(r.difficulties).map(([k, v]) => (
              <div className="datarow" key={k}>
                <span>{k}</span>
                <strong>{v === null ? "Unavailable" : `${v} / 100`}</strong>
              </div>
            ))}
            <hr />
            <div className="datarow">
              <span>Competency coverage</span>
              <strong>{r.dimensions.competency_coverage ?? "—"} / 100</strong>
            </div>
            <p className="muted">
              Scoring excludes skipped questions, missing answers, and
              transcription failures.
            </p>
          </div>
        </section>
      </div>
      <section className="panel reviews">
        <div className="panelhead">
          <h2>Every answer, a learning opportunity.</h2>
          <span className="muted">Detailed question review</span>
        </div>
        {r.reviews.map((rv: any, i: number) => (
          <details key={rv.question.id}>
            <summary>
              <span className="reviewnumber">
                {String(i + 1).padStart(2, "0")}
              </span>
              <span className="reviewtitle">
                <strong>{rv.question.competency}</strong>
                <small>
                  {rv.question.category} · {rv.question.difficulty}
                  {rv.question.parent_id ? " · follow-up" : ""}
                </small>
              </span>
              <span className="reviewscore">
                {rv.score === null
                  ? "Not evaluated"
                  : `${rv.score.toFixed(1)} / 10`}
              </span>
            </summary>
            <div className="reviewbody">
              <h3>{rv.question.question}</h3>
              <div className="transcript">
                <small>
                  YOUR TRANSCRIPT · {rv.submission.status} ·{" "}
                  {rv.evaluation_status || ""}
                </small>
                <p dir="auto">
                  {rv.submission.answer || "No answer submitted."}
                </p>
              </div>
              {rv.evaluation && (
                <>
                  <div className="dimensiongrid">
                    {Object.entries(rv.evaluation.dimensions).map(([k, v]) => (
                      <div key={k}>
                        <span>{k.replaceAll("_", " ")}</span>
                        <strong>{String(v)} / 10</strong>
                      </div>
                    ))}
                  </div>
                  {rv.evaluation.rationale && (
                    <div className="stronger">
                      <h4>Why these scores</h4>
                      <p dir="auto">{rv.evaluation.rationale}</p>
                    </div>
                  )}
                  <div className="fieldgrid">
                    {[
                      ["Expected competencies", rv.question.expected_points],
                      ["Evidence from your answer", rv.evaluation.evidence],
                      [
                        "Demonstrated concepts",
                        rv.evaluation.correct_concepts?.length
                          ? rv.evaluation.correct_concepts
                          : rv.evaluation.strengths,
                      ],
                      ["Missing concepts", rv.evaluation.missing_concepts],
                      ["Technical corrections", rv.evaluation.inaccuracies],
                      ["Specific next steps", rv.evaluation.suggestions],
                      ["Learning topics", rv.evaluation.learning_topics],
                    ].map(([title, items]) => (
                      <div key={title}>
                        <h4>{title}</h4>
                        <ul>
                          {items.length ? (
                            items.map((item: string, j: number) => (
                              <li key={j}>{item}</li>
                            ))
                          ) : (
                            <li>None identified in this evaluation.</li>
                          )}
                        </ul>
                      </div>
                    ))}
                  </div>
                  <div className="stronger">
                    <h4>A stronger answer approach</h4>
                    <p>{rv.evaluation.stronger_answer}</p>
                  </div>
                  <small>
                    Evaluation uncertainty: {rv.evaluation.uncertainty}
                  </small>
                </>
              )}
            </div>
          </details>
        ))}
      </section>
      <section className="panel">
        <div className="panelhead">
          <h2>Delivery, described.</h2>
          <span className="muted">No voice or personality inferences</span>
        </div>
        <div className="panelbody">
          <div className="metricstrip">
            <div>
              <strong>{words}</strong>
              <span>Words in submitted answers</span>
            </div>
            <div>
              <strong>{duration ? clock(duration) : "—"}</strong>
              <span>Recorded answer time</span>
            </div>
            <div>
              <strong>
                {duration ? Math.round((spokenWords * 60) / duration) : "—"}
              </strong>
              <span>Approx. words per minute</span>
            </div>
            <div>
              <strong>Unavailable</strong>
              <span>Pause timeline · no aligned timestamps</span>
            </div>
          </div>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Question</th>
                  <th>Words</th>
                  <th>Duration</th>
                  <th>Fillers (lexical counts)</th>
                  <th>Repeated adjacent words</th>
                </tr>
              </thead>
              <tbody>
                {speech.map((rv: any) => (
                  <tr key={rv.question.id}>
                    <td>{rv.question.id}</td>
                    <td>{rv.speech.word_count}</td>
                    <td>
                      {rv.speech.recording_seconds
                        ? clock(rv.speech.recording_seconds)
                        : "Unavailable"}
                    </td>
                    <td>
                      {Object.entries(rv.speech.fillers)
                        .map(([k, v]) => `${k}: ${v}`)
                        .join(", ") || "None counted"}
                    </td>
                    <td>{rv.speech.repeated_words}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">
            Rate uses total recording duration, including pauses; exact speaking
            time is unavailable. Typed responses have no speaking rate. Filler
            words are language-specific counts, not a fluency judgment.
            Transcription coverage and pauses are unavailable without aligned
            audio.
          </p>
        </div>
      </section>
      {r.expressions && (
        <section className="panel">
          <div className="panelhead">
            <h2>Visible expression observations</h2>
            <span className="muted">Experimental · zero score weight</span>
          </div>
          <div className="panelbody">
            <p>{r.expressions.limitation}</p>
            <div className="metricstrip">
              <div>
                <strong>{r.expressions.valid_count}</strong>
                <span>Valid observations</span>
              </div>
              <div>
                <strong>{Math.round(r.expressions.coverage * 100)}%</strong>
                <span>Observation coverage</span>
              </div>
              <div>
                <strong>
                  {Math.round(r.expressions.mean_confidence * 100)}%
                </strong>
                <span>Mean prediction confidence</span>
              </div>
            </div>
            {Object.entries(r.expressions.distribution).map(([k, v]) => (
              <div className="datarow" key={k}>
                <span>{k}</span>
                <strong>{String(v)}</strong>
              </div>
            ))}
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={r.expressions.timeline}>
                <XAxis dataKey="timestamp" hide />
                <YAxis domain={[0, 1]} />
                <Tooltip />
                <Line
                  isAnimationActive={false}
                  dataKey="confidence"
                  stroke="#a58bff"
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
            <div className="tablewrap">
              <table>
                <thead>
                  <tr>
                    <th>Question</th>
                    <th>Time</th>
                    <th>State</th>
                    <th>Prediction</th>
                    <th>Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {r.expressions.timeline.map((o: any, i: number) => (
                    <tr key={i}>
                      <td>{o.question_id}</td>
                      <td>
                        {new Date(o.timestamp * 1000).toLocaleTimeString()}
                      </td>
                      <td>{o.state}</td>
                      <td>{o.label || "—"}</td>
                      <td>{o.confidence?.toFixed(2) || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}
      <section className="panel">
        <div className="panelhead">
          <h2>Prioritize your skill gaps</h2>
          <span className="muted">Grounded in reviewed answers</span>
        </div>
        <div className="panelbody">
          {r.skill_gaps.length ? (
            r.skill_gaps.map((g: any) => (
              <div className="datarow" key={g.concept}>
                <span>
                  {g.concept}
                  <small>Evidence: {g.question_ids.join(", ")}</small>
                </span>
                <span className="tag">{g.priority} priority</span>
              </div>
            ))
          ) : (
            <p>No gaps can be identified without evaluated answers.</p>
          )}
        </div>
      </section>
      <section className="panel" id="roadmap">
        <div className="panelhead">
          <h2>Seven days. A deliberate next step.</h2>
        </div>
        <div className="roadmap">
          {!r.roadmap.length && (
            <p>
              Submit an answer for evaluation to establish a personal learning
              plan.
            </p>
          )}
          {r.roadmap.map((day: string, i: number) => (
            <div key={i}>
              <span className="stepnum">{i + 1}</span>
              {r.roadmap_details?.[i] ? (
                <div>
                  <strong>{r.roadmap_details[i].topic}</strong>
                  <p>{r.roadmap_details[i].objective}</p>
                  <p>Review: {r.roadmap_details[i].concepts.join("; ")}</p>
                  <p>Exercise: {r.roadmap_details[i].exercise}</p>
                  <p>Practice: {r.roadmap_details[i].practice_question}</p>
                  <p>
                    <strong>Completion:</strong>{" "}
                    {r.roadmap_details[i].completion_criterion}
                  </p>
                </div>
              ) : (
                <p>{day.replace(/^Day \d+:\s*/, "")}</p>
              )}
            </div>
          ))}
        </div>
      </section>
      <details className="panel transparency">
        <summary>
          How this assessment was made <span>AI transparency</span>
        </summary>
        <div className="panelbody">
          <p>{r.transparency.methodology}</p>
          <p>
            Rubric {r.transparency.rubric_version} ·{" "}
            {r.transparency.processing_seconds}s processing ·{" "}
            {r.transparency.report_narrative}
          </p>
          {r.transparency.calls.map((c: any, i: number) => (
            <p key={i}>
              {c.task}: {c.provider} / {c.model} · {c.latency_ms}ms ·{" "}
              {c.fallback_used ? "Explicit fallback used" : "Primary model"} ·
              Usage: {JSON.stringify(c.usage)}
            </p>
          ))}
          <pre>{JSON.stringify(r.transparency.missing_data, null, 2)}</pre>
          {r.transparency.limitations.map((x: string) => (
            <p key={x}>{x}</p>
          ))}
        </div>
      </details>
      <div className="reportfooter">
        <button onClick={() => save("transcript")}>
          <FileText size={16} />
          Export transcript
        </button>
        <button className="primary" onClick={onNew}>
          Start a new interview
          <ArrowRight size={16} />
        </button>
      </div>
    </>
  );
}
