"use client";
import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { motion } from "motion/react";
import {
  AudioLines,
  SlidersHorizontal,
  ClipboardList,
  Video,
  Play,
  BarChart3,
  Sun,
  Moon,
  ArrowRight,
  Mic,
  MicOff,
  VideoOff,
  Volume2,
  Square,
  ShieldCheck,
  CheckCircle2,
  LoaderCircle,
  Trash2,
  ArrowLeft,
} from "lucide-react";
import {
  api,
  ApiError,
  hideKeys,
  API,
  initialProvider,
  initialSetup,
  Settings,
  Setup,
  Session,
  clock,
} from "@/lib/api";
import { useMedia } from "@/lib/media";
import SetupForm from "@/components/SetupForm";
import DeviceSelection from "@/components/DeviceSelection";
import ContextReview from "@/components/ContextReview";
import AISettings from "@/components/AISettings";
const Results = dynamic(() => import("@/components/Results"), {
  loading: () => <p>Loading report charts…</p>,
});
type Screen =
  "setup" | "devices" | "studio" | "processing" | "results" | "settings";
export default function Home() {
  const [screen, setScreen] = useState<Screen>("setup");
  const [previous, setPrevious] = useState<Screen>("setup");
  const [token, setToken] = useState("");
  const [settings, setSettings] = useState<Settings>({
    shared: { ...initialProvider },
    tasks: {},
    fallback: null,
  });
  const [setup, setSetup] = useState<Setup>({ ...initialSetup });
  const [session, setSession] = useState<Session | null>(null);
  const [context, setContext] = useState<any>(null);
  const [documentInfo, setDocumentInfo] = useState<any>(null);
  const [report, setReport] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [light, setLight] = useState(false);
  const [answer, setAnswer] = useState("");
  const [seconds, setSeconds] = useState(0);
  const [connection, setConnection] = useState("Not checked");
  const [vision, setVision] = useState<any>(null);
  const [observation, setObservation] = useState("No observations yet");
  const [transcriptionStatus, setTranscriptionStatus] = useState("");
  const pendingSubmission = useRef<{ key: string; id: string } | null>(null);
  const inFlight = useRef(false);
  const started = useRef(0);
  const media = useMedia(
    setup.language,
    settings.speech?.stt,
    settings.speech?.tts_voice,
  );
  useEffect(() => {
    let active = true;
    const restore = async () => {
      try {
        const saved = sessionStorage.getItem("cadence-session");
        if (saved) {
          const r = await api("/api/session", saved);
          if (active) {
            setToken(saved);
            setSetup(r.setup);
            setContext(r.context);
            setSettings(r.settings);
            setSession(r.state === "SETUP" ? null : r);
            setReport(r.report);
            setScreen(
              r.report
                ? "results"
                : r.state === "DEVICE_CHECK"
                  ? "devices"
                  : r.current_question
                    ? "studio"
                    : r.state === "EVALUATING"
                      ? "processing"
                      : "setup",
            );
            started.current = Date.now() - (r.elapsed_seconds || 0) * 1000;
            setNotice(
              "Temporary session restored. Devices remain off until you enable them.",
            );
          }
          return;
        }
      } catch (e) {
        if (e instanceof ApiError && e.status === 410)
          sessionStorage.removeItem("cadence-session");
        else {
          if (active) setError((e as Error).message);
          return;
        }
      }
      try {
        const x = await api("/api/sessions", "", "POST");
        if (active) {
          setToken(x.session_id);
          sessionStorage.setItem("cadence-session", x.session_id);
          if (x.settings) setSettings(x.settings);
        }
      } catch {
        if (active)
          setError(
            "Backend unavailable. Start the API on port 8000 and reload.",
          );
      }
    };
    void restore();
    fetch(API + "/api/health")
      .then((r) => r.json())
      .then((r) => {
        if (active) setVision(r.vision);
      })
      .catch(() => {
        if (active)
          setError(
            "Backend unavailable. Start the API on port 8000 and reload.",
          );
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (screen !== "studio") return;
    const t = setInterval(
      () => setSeconds(Math.floor((Date.now() - started.current) / 1000)),
      1000,
    );
    return () => clearInterval(t);
  }, [screen]);
  useEffect(() => {
    if (media.transcript) setAnswer(media.transcript);
  }, [media.transcript]);
  useEffect(() => {
    if (screen !== "studio" || !setup.expressions || !media.camera) return;
    let active = true;
    let pending = false;
    const t = setInterval(async () => {
      if (pending) return;
      pending = true;
      try {
        const r = await media.observe(token);
        if (active && r)
          setObservation(
            r.state === "valid"
              ? `${r.label} · ${Math.round(r.confidence * 100)}%`
              : r.state.replaceAll("_", " "),
          );
      } catch (e) {
        if (active) setObservation((e as Error).message);
      } finally {
        pending = false;
      }
    }, 1500);
    return () => {
      active = false;
      clearInterval(t);
    };
  }, [screen, setup.expressions, media.camera, token]);
  async function run(fn: () => Promise<void>) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }
  async function saveSettings(s: Settings) {
    const saved = await api("/api/settings", token, "PUT", s);
    setSettings(saved.settings || hideKeys(s));
    setConnection("Not checked");
  }
  async function next() {
    await run(async () => {
      if (!setup.candidate_name.trim() || setup.job_title.trim().length < 2)
        throw new Error("Enter a candidate name and target role.");
      const live = [settings.shared, ...Object.values(settings.tasks)].some(
        (c) => c.provider !== "demo",
      );
      if (live && !setup.external_text_consent)
        throw new Error(
          "Review the external-text consent control before a live interview.",
        );
      if (
        live &&
        (setup.cv_text || setup.job_description) &&
        !context?.reviewed
      )
        throw new Error(
          "Analyze and confirm your CV/job source summary first.",
        );
      if (!session) {
        await api("/api/settings", token, "PUT", settings);
        const s = await api("/api/interview/setup", token, "POST", setup);
        setSession(s);
      }
      setScreen("devices");
    });
  }
  async function test() {
    await run(async () => {
      const configs = [settings.shared, ...Object.values(settings.tasks)];
      for (const c of configs) {
        const r = await api("/api/providers/test", token, "POST", c);
        setConnection(`${r.message} ${r.latency_ms} ms`);
      }
      setNotice("All assigned model connections checked.");
    });
  }
  async function start() {
    await run(async () => {
      const s = await api("/api/interview/start", token, "POST");
      setSession(s);
      setScreen("studio");
      started.current = Date.now();
      setSeconds(0);
      media.stopRecording();
      media.reset();
      setAnswer("");
      media.speak(
        (setup.language === "en-US"
          ? `Welcome ${setup.candidate_name}. Take your time and explain your reasoning. `
          : "مرحباً بك في التدريب. ") + s.current_question.question,
      );
    });
  }
  async function finish() {
    media.release();
    setScreen("processing");
    try {
      const r = await api("/api/interview/finish", token, "POST");
      setReport(r);
      setScreen("results");
      setSession((s) => (s ? { ...s, state: "COMPLETED" } : s));
    } catch (e) {
      setError((e as Error).message);
      setScreen("processing");
    }
  }
  async function submit(status = "answered") {
    await run(async () => {
      media.stopRecording();
      const key = JSON.stringify([
        session?.current_question?.id,
        status,
        answer,
      ]);
      if (pendingSubmission.current?.key !== key)
        pendingSubmission.current = { key, id: crypto.randomUUID() };
      const s = await api("/api/interview/answer", token, "POST", {
        question_id: session?.current_question?.id,
        answer: status === "answered" ? answer : "",
        status,
        duration_seconds: media.duration,
        source: media.duration !== null ? "speech" : "text",
        request_id: pendingSubmission.current.id,
      });
      pendingSubmission.current = null;
      setSession(s);
      if (s.notices?.length) setNotice(s.notices[s.notices.length - 1].message);
      setAnswer("");
      media.reset();
      setTranscriptionStatus("");
      if (s.state === "EVALUATING") await finish();
      else if (s.current_question) {
        setNotice(
          s.followup
            ? "A follow-up to explore your reasoning."
            : "Answer saved. Let’s move to the next question.",
        );
        media.speak(s.current_question.question);
      }
    });
  }
  async function reset() {
    await run(async () => {
      media.release();
      if (token) await api("/api/session", token, "DELETE");
      const r = await api("/api/sessions", "", "POST");
      setToken(r.session_id);
      sessionStorage.setItem("cadence-session", r.session_id);
      setSettings({
        shared: { ...initialProvider },
        tasks: {},
        fallback: null,
      });
      setSession(null);
      setReport(null);
      setContext(null);
      setDocumentInfo(null);
      setAnswer("");
      setScreen("setup");
      setNotice("Previous session and credentials cleared.");
    });
  }
  function openSettings() {
    media.stopRecording();
    media.stopCamera();
    setPrevious(screen);
    setScreen("settings");
  }
  const nav = [
    { id: "setup", label: "Setup", icon: ClipboardList },
    { id: "devices", label: "Device check", icon: Video },
    { id: "studio", label: "Interview studio", icon: Play },
    { id: "results", label: "Results", icon: BarChart3 },
  ];
  return (
    <div className={light ? "app light" : "app"}>
      <aside className="sidebar">
        <a className="brand" href="#" onClick={(e) => e.preventDefault()}>
          <AudioLines size={34} />
          <div>
            <strong>Cadence</strong>
            <span>Interview intelligence</span>
          </div>
        </a>
        <nav aria-label="Interview navigation">
          {nav.map((n) => (
            <button
              key={n.id}
              className={screen === n.id ? "active" : ""}
              disabled={
                (n.id === "setup" && !!session) ||
                (n.id === "devices" && session?.state !== "DEVICE_CHECK") ||
                (n.id === "studio" &&
                  (!session ||
                    session.state === "COMPLETED" ||
                    session.state === "DEVICE_CHECK")) ||
                (n.id === "results" && !report)
              }
              onClick={() => setScreen(n.id as Screen)}
            >
              <n.icon size={20} />
              {n.label}
              {screen === n.id && <span className="navdot" />}
            </button>
          ))}
        </nav>
        <div className="sidebarbottom">
          <div className="privacymini">
            <ShieldCheck size={18} />
            <span>
              Room to practice.
              <br />
              Space to improve.
            </span>
          </div>
          <button
            className={screen === "settings" ? "active" : ""}
            onClick={openSettings}
            disabled={!token}
          >
            <SlidersHorizontal size={20} />
            AI settings
          </button>
        </div>
      </aside>
      <div className="workspace">
        <header>
          <span>Practice with purpose.</span>
          <div>
            <span className="mode">
              <i />
              {settings.shared.provider === "demo" &&
              !Object.values(settings.tasks).some((c) => c.provider !== "demo")
                ? "Synthetic demo"
                : "Your configured AI"}
            </span>
            <button
              aria-label={light ? "Use dark theme" : "Use light theme"}
              onClick={() => setLight(!light)}
            >
              {light ? <Moon size={18} /> : <Sun size={18} />}
            </button>
            <button
              className="headerSettings"
              onClick={openSettings}
              disabled={!token}
            >
              <SlidersHorizontal size={16} />
              AI settings
            </button>
          </div>
        </header>
        <main>
          {busy && (
            <div className="notice" role="status">
              Working on your current request.{" "}
              <button
                aria-label="Cancel current operation"
                onClick={async () => {
                  try {
                    const r = await api(
                      "/api/operations/cancel",
                      token,
                      "POST",
                    );
                    media.release();
                    setNotice(r.message);
                  } catch (e) {
                    setError((e as Error).message);
                  }
                }}
              >
                Cancel current operation
              </button>
            </div>
          )}
          {error && (
            <div role="alert" className="errorbox">
              {error}
              {!token && (
                <button onClick={() => window.location.reload()}>
                  Retry connection
                </button>
              )}
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                ×
              </button>
            </div>
          )}
          {notice && (
            <div role="status" className="notice compact">
              {notice}
              <button aria-label="Dismiss notice" onClick={() => setNotice("")}>
                ×
              </button>
            </div>
          )}
          <motion.div
            key={screen}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22 }}
          >
            {screen === "setup" && (
              <SetupForm
                value={setup}
                setValue={(next) => {
                  if (
                    next.cv_text !== setup.cv_text ||
                    next.job_description !== setup.job_description ||
                    next.job_title !== setup.job_title
                  ) {
                    setContext(null);
                    next = { ...next, reviewed_context: false };
                  }
                  setSetup(next);
                }}
                contextReview={
                  <ContextReview
                    setup={setup}
                    setSetup={setSetup}
                    context={context}
                    busy={busy}
                    documentInfo={documentInfo}
                    onAnalyze={() =>
                      run(async () => {
                        await api("/api/settings", token, "PUT", settings);
                        const r = await api(
                          "/api/context/analyze",
                          token,
                          "POST",
                          setup,
                        );
                        setContext(r);
                        setNotice(
                          "Source analysis ready. Verify it before confirming.",
                        );
                      })
                    }
                    onConfirm={(notes) =>
                      run(async () => {
                        const r = await api(
                          "/api/context/review",
                          token,
                          "PUT",
                          { notes, confirmed: true },
                        );
                        setContext(r);
                        setSetup((x) => ({ ...x, reviewed_context: true }));
                        setNotice("Reviewed source context confirmed.");
                      })
                    }
                  />
                }
                busy={busy || !token}
                onNext={next}
                onCV={(f) =>
                  run(async () => {
                    const data = new FormData();
                    data.append("file", f);
                    const r = await api("/api/cv", token, "POST", data);
                    setSetup((s) => ({ ...s, cv_text: r.text }));
                    setContext(null);
                    setDocumentInfo(r);
                    setNotice(
                      r.truncated
                        ? "CV extracted; trimmed to 18,000 characters."
                        : "CV extracted in memory; no file retained.",
                    );
                  })
                }
              />
            )}
            {screen === "settings" && (
              <>
                <button
                  className="backbutton"
                  onClick={() => setScreen(previous)}
                >
                  <ArrowLeft size={16} />
                  Back to {previous}
                </button>
                {token ? (
                  <AISettings
                    key={token}
                    token={token}
                    settings={settings}
                    onSave={saveSettings}
                  />
                ) : (
                  <div role="status">Starting your private session…</div>
                )}
              </>
            )}
            {screen === "devices" && (
              <>
                <div className="pageintro">
                  <h1>
                    Make yourself <span>comfortable.</span>
                  </h1>
                  <p>
                    A quick check before the conversation. You can always
                    continue in text mode.
                  </p>
                </div>
                <div className="devicelayout">
                  <section className="panel">
                    <div className="panelhead">
                      <h2>Your practice space</h2>
                      <span className="tag">
                        {setup.text_only ? "Text mode" : "Devices optional"}
                      </span>
                    </div>
                    <div className="camerapreview">
                      <video
                        ref={media.video}
                        autoPlay
                        playsInline
                        muted
                        style={{ display: media.camera ? "block" : "none" }}
                      />
                      {!media.camera && (
                        <div>
                          <VideoOff size={36} />
                          <h3>Your camera is off</h3>
                          <p>Preview starts only when you choose.</p>
                        </div>
                      )}
                    </div>
                    <div className="panelbody">
                      <div className="buttonrow">
                        <button
                          disabled={!setup.camera || setup.text_only}
                          onClick={() =>
                            media.camera
                              ? media.stopCamera()
                              : media.enableCamera()
                          }
                        >
                          <Video size={16} />
                          {media.camera ? "Turn camera off" : "Test camera"}
                        </button>
                        <button
                          disabled={!setup.microphone || setup.text_only}
                          onClick={() =>
                            media.recording
                              ? media.stopRecording()
                              : media.startRecording()
                          }
                        >
                          <Mic size={16} />
                          {media.recording
                            ? "Stop microphone test"
                            : "Test microphone"}
                        </button>
                      </div>
                      <DeviceSelection media={media} />
                      {media.recording && (
                        <div
                          className="micmeter"
                          role="meter"
                          aria-label="Microphone activity"
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-valuenow={Math.min(
                            100,
                            Math.round(media.activity * 100),
                          )}
                        >
                          <span
                            style={{
                              width: `${Math.min(100, media.activity * 100)}%`,
                            }}
                          />
                        </div>
                      )}
                      {media.error && (
                        <p className="warning" role="status">
                          {media.error}
                        </p>
                      )}
                      {media.audio && <audio controls src={media.audio} />}
                      <p className="muted">
                        Browser transcription support is detected when you test
                        the microphone. Some browsers use an online speech
                        service; availability and language support vary.
                      </p>
                      <button
                        onClick={() =>
                          media.speak(
                            setup.language === "en-US"
                              ? "Your interview audio is ready."
                              : "مرحباً بك في التدريب.",
                          )
                        }
                      >
                        Test question audio
                        <Volume2 size={16} />
                      </button>
                    </div>
                  </section>
                  <section className="panel summary">
                    <h2>Ready when you are.</h2>
                    <div className="checkitem">
                      <CheckCircle2 />
                      <div>
                        <strong>Interview configured</strong>
                        <p>
                          {setup.question_count} core questions ·{" "}
                          {setup.language === "en-US" ? "English" : "Arabic"}
                        </p>
                      </div>
                    </div>
                    <div className="checkitem">
                      <SlidersHorizontal />
                      <div>
                        <strong>Model connection</strong>
                        <p>{connection}</p>
                        <button disabled={busy} onClick={test}>
                          Check connection
                        </button>
                      </div>
                    </div>
                    <div className="checkitem">
                      <ShieldCheck />
                      <div>
                        <strong>Facial observations</strong>
                        <p>
                          {setup.expressions
                            ? vision?.available
                              ? "Model loaded"
                              : vision?.message ||
                                "Verify the local classifier before starting."
                            : "Disabled — your score uses answer content only."}
                        </p>
                        {setup.expressions && (
                          <button
                            disabled={busy}
                            onClick={() =>
                              run(async () => {
                                const r = await api(
                                  "/api/devices/check",
                                  token,
                                  "POST",
                                );
                                setVision(r.vision);
                                setNotice(r.vision.message);
                              })
                            }
                          >
                            Check expression model
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="checkitem">
                      <Volume2 />
                      <div>
                        <strong>Speech services</strong>
                        <p>
                          Optional browser recognition and speech synthesis.
                          Test the controls to verify support on this browser.
                        </p>
                      </div>
                    </div>
                    <button
                      className="primary"
                      disabled={busy || media.recording}
                      onClick={start}
                    >
                      {busy ? (
                        <LoaderCircle className="spin" size={17} />
                      ) : (
                        <Play size={17} />
                      )}
                      Start interview
                    </button>
                    {!setup.text_only && (
                      <button
                        onClick={() =>
                          run(async () => {
                            media.release();
                            const textSetup = {
                              ...setup,
                              text_only: true,
                              microphone: false,
                              camera: false,
                              expressions: false,
                            };
                            await api(
                              "/api/interview/setup",
                              token,
                              "POST",
                              textSetup,
                            );
                            setSetup(textSetup);
                            setNotice(
                              "Text mode enabled. Camera, microphone, and facial observations are off.",
                            );
                          })
                        }
                      >
                        Continue with typed answers
                      </button>
                    )}
                    <small>No recording begins automatically.</small>
                  </section>
                </div>
              </>
            )}
            {screen === "studio" && session?.current_question && (
              <>
                <div className="studiotop">
                  <div>
                    <span className="tag">
                      {session.followup
                        ? "Follow-up question"
                        : "Interview in progress"}
                    </span>
                    <h1>{setup.job_title}</h1>
                  </div>
                  <span className="timer">
                    <ClockIcon />
                    {clock(seconds)} / {setup.duration_minutes}:00 target
                  </span>
                </div>
                <div className="progress">
                  <span
                    style={{
                      width: `${(session.index / Math.max(1, session.total)) * 100}%`,
                    }}
                  />
                </div>
                <div className="studiolayout">
                  <div>
                    <section className="panel questionpanel">
                      <div className="interviewer">
                        <div className="avatar">
                          <AudioLines size={32} />
                        </div>
                        <div>
                          <strong>Cadence</strong>
                          <small>Your AI practice partner</small>
                        </div>
                        <button
                          aria-label="Replay question"
                          onClick={() =>
                            media.speak(session.current_question!.question)
                          }
                        >
                          <Volume2 size={18} />
                        </button>
                      </div>
                      <div className="questionmeta">
                        <span>{session.current_question.category}</span>
                        <span>{session.current_question.difficulty}</span>
                        <span>
                          {session.current_question.suggested_seconds}s
                          suggested
                        </span>
                      </div>
                      <h2 dir="auto">{session.current_question.question}</h2>
                      <p className="muted">
                        Take a moment. Explain your reasoning and draw on your
                        experience.
                      </p>
                    </section>
                    <section className="panel answerpanel">
                      <div className="panelhead">
                        <h2>Your answer</h2>
                        <span className="muted">
                          {media.recording
                            ? "Listening…"
                            : "Review before submitting"}
                        </span>
                      </div>
                      <div className="panelbody">
                        <textarea
                          aria-label="Your answer"
                          dir="auto"
                          rows={8}
                          maxLength={20000}
                          value={answer}
                          onChange={(e) => setAnswer(e.target.value)}
                          placeholder="Type your answer, or record and edit the transcript here…"
                        />
                        {media.error && (
                          <p className="warning">{media.error}</p>
                        )}
                        {media.recording && (
                          <div className="micmeter">
                            <span
                              style={{
                                width: `${Math.min(100, media.activity * 100)}%`,
                              }}
                            />
                          </div>
                        )}
                        {media.audio && <audio controls src={media.audio} />}
                        {media.audio &&
                          settings.speech?.stt === "local-whisper" && (
                            <button
                              disabled={busy || media.recording}
                              onClick={() =>
                                run(async () => {
                                  if (!media.audioBlob.current) return;
                                  const form = new FormData();
                                  form.append(
                                    "file",
                                    media.audioBlob.current,
                                    "answer.webm",
                                  );
                                  const r = await api(
                                    "/api/speech/transcribe",
                                    token,
                                    "POST",
                                    form,
                                  );
                                  setAnswer(r.text);
                                  setNotice(
                                    "Local transcript ready. No audio retained by the backend.",
                                  );
                                })
                              }
                            >
                              Transcribe with local Whisper
                            </button>
                          )}
                        <div className="buttonrow">
                          {!setup.text_only && setup.microphone && (
                            <button
                              className={media.recording ? "recording" : ""}
                              disabled={busy}
                              onClick={() =>
                                media.recording
                                  ? media.stopRecording()
                                  : media.startRecording()
                              }
                            >
                              {media.recording ? (
                                <Square size={16} />
                              ) : (
                                <Mic size={16} />
                              )}{" "}
                              {media.recording
                                ? "Stop recording"
                                : "Record / retry answer"}
                            </button>
                          )}
                          <button
                            className="primary"
                            disabled={busy || media.recording || !answer.trim()}
                            onClick={() => submit()}
                          >
                            {busy ? (
                              <LoaderCircle className="spin" size={16} />
                            ) : (
                              <ArrowRight size={16} />
                            )}
                            Submit answer
                          </button>
                        </div>
                        <div className="answeralternatives">
                          <button
                            disabled={busy || media.recording}
                            onClick={() => submit("skipped")}
                          >
                            Skip question
                          </button>
                          <button
                            disabled={busy || media.recording}
                            onClick={() => submit("no_answer")}
                          >
                            Submit no answer
                          </button>
                          {media.speechFailed && (
                            <button
                              disabled={busy || media.recording}
                              onClick={() => submit("transcription_failed")}
                            >
                              Mark transcription unavailable
                            </button>
                          )}
                        </div>
                        <small>
                          Speech failures are never treated as evidence of poor
                          competence.
                        </small>
                      </div>
                    </section>
                  </div>
                  <aside>
                    <section className="panel">
                      <div className="camerapreview studioCamera">
                        <video
                          ref={media.video}
                          autoPlay
                          playsInline
                          muted
                          style={{ display: media.camera ? "block" : "none" }}
                        />
                        {!media.camera && (
                          <div>
                            <span className="candidateinitial">
                              {setup.candidate_name[0]?.toUpperCase()}
                            </span>
                            <p>{setup.candidate_name}</p>
                            <small>
                              {setup.text_only
                                ? "Text interview"
                                : "Camera is off"}
                            </small>
                          </div>
                        )}
                      </div>
                      {!setup.text_only && setup.camera && (
                        <div className="panelbody">
                          <button
                            onClick={() =>
                              media.camera
                                ? media.stopCamera()
                                : media.enableCamera()
                            }
                          >
                            {media.camera ? (
                              <VideoOff size={16} />
                            ) : (
                              <Video size={16} />
                            )}{" "}
                            {media.camera
                              ? "Turn camera off"
                              : "Turn camera on"}
                          </button>
                        </div>
                      )}
                    </section>
                    <section className="panel summary sessiondetails">
                      <h3>Session progress</h3>
                      <div className="datarow">
                        <span>Answered prompts</span>
                        <strong>{session.answered}</strong>
                      </div>
                      <div className="datarow">
                        <span>Current prompt</span>
                        <strong>
                          {session.index + 1} / {session.total}
                        </strong>
                      </div>
                      <p>
                        {session.followup
                          ? "This follow-up deepens the current topic."
                          : "Your answers shape the follow-up conversation."}
                      </p>
                      {setup.expressions && (
                        <>
                          <hr />
                          <small>EXPERIMENTAL EXPRESSION OBSERVATION</small>
                          <p>{observation}</p>
                          <small>
                            Not an emotional state. Never used in scoring.
                          </small>
                        </>
                      )}
                      <hr />
                      <button
                        className="danger"
                        disabled={busy || media.recording}
                        onClick={() => run(finish)}
                      >
                        End & review interview
                      </button>
                      <small>Only submitted answers will be evaluated.</small>
                    </section>
                  </aside>
                </div>
                {session.provider_events.some((e) => e.fallback_used) && (
                  <div className="notice">
                    Explicit fallback used:{" "}
                    {session.provider_events
                      .filter((e) => e.fallback_used)
                      .map((e) => `${e.task}: ${e.provider}/${e.model}`)
                      .join(", ")}
                  </div>
                )}
              </>
            )}
            {screen === "processing" && (
              <section className="processing panel">
                <div className="processingorb">
                  <AudioLines size={42} />
                </div>
                <h1>Making your practice count.</h1>
                <p>
                  Reviewing the evidence, checking scores, and building your
                  improvement roadmap.
                </p>
                <div className="processingsteps">
                  <p>
                    <CheckCircle2 size={18} />
                    Submitted answers preserved in session memory
                  </p>
                  <p>
                    <LoaderCircle className="spin" size={18} />
                    Content evaluation and report synthesis
                  </p>
                </div>
                {error && (
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => run(finish)}
                  >
                    Retry report generation
                  </button>
                )}
                <small>
                  You can retry safely. Your completed answers stay in memory
                  for this session.
                </small>
              </section>
            )}
            {screen === "results" && report && (
              <Results
                report={report}
                token={token}
                onNew={reset}
                onError={setError}
              />
            )}
          </motion.div>
          <footer>
            <span>Cadence · Built for practice, designed for progress.</span>
            <button disabled={busy} onClick={reset}>
              <Trash2 size={14} />
              Clear session data
            </button>
          </footer>
        </main>
      </div>
    </div>
  );
}
function ClockIcon() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M12 6v6l4 2" />
    </svg>
  );
}
