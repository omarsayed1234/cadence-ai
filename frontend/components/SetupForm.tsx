"use client";
import { Setup } from "@/lib/api";
import {
  ArrowRight,
  Clock,
  MessageSquare,
  ShieldCheck,
  Upload,
  Check,
} from "lucide-react";
export default function SetupForm({
  value,
  setValue,
  onNext,
  onCV,
  busy,
  contextReview,
}: {
  value: Setup;
  setValue: (s: Setup) => void;
  onNext: () => void;
  onCV: (f: File) => void;
  busy: boolean;
  contextReview?: React.ReactNode;
}) {
  function set(k: keyof Setup, v: unknown) {
    setValue({ ...value, [k]: v });
  }
  return (
    <>
      <div className="pageintro">
        <h1>
          Your next chapter <span>starts here.</span>
        </h1>
        <p>
          Practice real questions. Explore your reasoning. Leave with a clear
          plan to improve.
        </p>
      </div>
      <div className="setuplayout">
        <section className="panel">
          <div className="panelhead">
            <h2>Interview setup</h2>
            <span className="muted">Make it relevant to you.</span>
          </div>
          <form
            className="panelbody"
            onSubmit={(e) => {
              e.preventDefault();
              onNext();
            }}
          >
            <div className="fieldgrid">
              <label>
                Candidate name
                <input
                  required
                  maxLength={80}
                  value={value.candidate_name}
                  onChange={(e) => set("candidate_name", e.target.value)}
                />
              </label>
              <label>
                Target role
                <input
                  required
                  minLength={2}
                  maxLength={120}
                  value={value.job_title}
                  onChange={(e) => set("job_title", e.target.value)}
                />
              </label>
              <label className="span2">
                Job description
                <textarea
                  maxLength={18000}
                  rows={3}
                  value={value.job_description}
                  onChange={(e) => set("job_description", e.target.value)}
                />
              </label>
              <label>
                Experience level
                <select
                  value={value.experience}
                  onChange={(e) => set("experience", e.target.value)}
                >
                  {["Intern", "Junior", "Mid-Level", "Senior"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Interview language
                <select
                  value={value.language}
                  onChange={(e) => set("language", e.target.value)}
                >
                  <option value="en-US">English</option>
                  <option value="ar-EG">العربية — Arabic</option>
                </select>
              </label>
              <label>
                Number of questions
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={value.question_count}
                  onChange={(e) => set("question_count", +e.target.value)}
                />
              </label>
              <label>
                Difficulty
                <select
                  value={value.difficulty}
                  onChange={(e) => set("difficulty", e.target.value)}
                >
                  {["balanced", "easy", "medium", "hard"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Duration preference (minutes)
                <input
                  type="number"
                  min={5}
                  max={120}
                  value={value.duration_minutes}
                  onChange={(e) => set("duration_minutes", +e.target.value)}
                />
              </label>
              <label>
                Maximum follow-ups per question
                <input
                  type="number"
                  min={0}
                  max={3}
                  value={value.max_followups}
                  onChange={(e) => set("max_followups", +e.target.value)}
                />
              </label>
              <label className="span2">
                Interview type
                <select
                  value={value.interview_type}
                  onChange={(e) => set("interview_type", e.target.value)}
                >
                  {[
                    "mixed",
                    "technical",
                    "behavioral",
                    "problem-solving",
                    "situational",
                    "project-based",
                    "custom",
                  ].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              {value.interview_type === "custom" &&
                Object.entries(value.distribution).map(([k, v]) => (
                  <label key={k}>
                    {k} weight
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={v}
                      onChange={(e) =>
                        set("distribution", {
                          ...value.distribution,
                          [k]: +e.target.value,
                        })
                      }
                    />
                  </label>
                ))}
              <label className="upload span2">
                <Upload size={18} />
                <span>
                  {value.cv_text
                    ? "CV text attached — click to replace"
                    : "Add your CV for tailored questions"}
                  <small>
                    PDF, DOCX or TXT · max 3 MB · temporary extraction
                  </small>
                </span>
                <input
                  aria-label="Upload CV"
                  type="file"
                  accept=".pdf,.docx,.txt"
                  onChange={(e) => {
                    if (e.target.files?.[0]) onCV(e.target.files[0]);
                  }}
                />
              </label>
              {value.cv_text && (
                <button
                  className="textbutton"
                  type="button"
                  onClick={() => set("cv_text", "")}
                >
                  Remove CV text
                </button>
              )}
            </div>
            <hr />
            {contextReview}
            <h3>Choose your modalities</h3>
            <p className="muted">
              Devices only activate after you press their test or recording
              controls.
            </p>
            <label className="checkline">
              <input
                type="checkbox"
                checked={value.text_only}
                onChange={(e) =>
                  setValue({
                    ...value,
                    text_only: e.target.checked,
                    microphone: false,
                    camera: false,
                    expressions: false,
                  })
                }
              />{" "}
              Text-only interview
            </label>
            {!value.text_only && (
              <div className="fieldgrid">
                {[
                  ["microphone", "Microphone"],
                  ["camera", "Camera preview"],
                  ["expressions", "Experimental facial observations"],
                ].map(([k, label]) => (
                  <label key={k} className="checkline">
                    <input
                      type="checkbox"
                      checked={!!value[k as keyof Setup]}
                      disabled={k === "expressions" && !value.camera}
                      onChange={(e) =>
                        setValue({
                          ...value,
                          [k]: e.target.checked,
                          ...(k === "camera" && !e.target.checked
                            ? { expressions: false }
                            : {}),
                        })
                      }
                    />
                    {label}
                  </label>
                ))}
              </div>
            )}
            <label className="checkline">
              <input
                type="checkbox"
                checked={value.speech_analytics}
                onChange={(e) => set("speech_analytics", e.target.checked)}
              />{" "}
              Descriptive speech and answer statistics
            </label>
            <button className="primary mobilecta" disabled={busy} type="submit">
              Check devices
              <ArrowRight size={17} />
            </button>
          </form>
        </section>
        <aside className="panel summary">
          <h2>Your session</h2>
          <div className="sessionstat">
            <MessageSquare />
            <div>
              <strong>{value.question_count} questions</strong>
              <small>
                Plus up to {value.max_followups} follow-up
                {value.max_followups !== 1 ? "s" : ""} each
              </small>
            </div>
          </div>
          <div className="sessionstat">
            <Clock />
            <div>
              <strong>{value.duration_minutes} minutes</strong>
              <small>Flexible practice target</small>
            </div>
          </div>
          <hr />
          <ShieldCheck className="accent" size={26} />
          <h3>Practice is personal.</h3>
          <p>
            No account. No database. Your interview stays in temporary memory
            until you clear it or the session expires.
          </p>
          <p>
            Facial observations are optional, experimental estimates of visible
            expressions. They never affect your score.
          </p>
          <button
            className="primary"
            disabled={
              busy ||
              !value.candidate_name.trim() ||
              value.job_title.trim().length < 2
            }
            onClick={onNext}
          >
            Check devices
            <ArrowRight size={17} />
          </button>
          <small>
            Next, verify the services and devices you choose to use.
          </small>
        </aside>
      </div>
      <section className="steps">
        <div>
          <h3>How it works</h3>
          <p>One practice. A clearer direction.</p>
        </div>
        {[
          ["Set up", "Choose your role and goals."],
          ["Practice", "Think aloud, or take your time in text."],
          ["Review & improve", "Learn from evidence in your answers."],
        ].map(([t, d], i) => (
          <div key={t}>
            <span className="stepnum">{i + 1}</span>
            <div>
              <h3>{t}</h3>
              <p>{d}</p>
            </div>
          </div>
        ))}
      </section>
    </>
  );
}
