"use client";
import { useEffect, useState } from "react";
import { PlugZap, RefreshCw, ShieldCheck } from "lucide-react";
import { Provider, Settings, api, hideKeys, initialProvider } from "@/lib/api";
const defaults: Record<string, { url: string; model: string }> = {
  demo: { url: "", model: "synthetic-coach-v1" },
  gemini: {
    url: "https://generativelanguage.googleapis.com/v1beta",
    model: "gemini-3.5-flash-lite",
  },
  openai: { url: "https://api.openai.com/v1", model: "gpt-4.1-mini" },
  openrouter: { url: "https://openrouter.ai/api/v1", model: "" },
  groq: { url: "https://api.groq.com/openai/v1", model: "" },
  ollama: { url: "http://127.0.0.1:11434/v1", model: "" },
  custom: { url: "", model: "" },
};
export function ProviderFields({
  value,
  onChange,
  prefix = "Shared",
}: {
  value: Provider;
  onChange: (v: Provider) => void;
  prefix?: string;
}) {
  function set(key: keyof Provider, v: string | number) {
    onChange({ ...value, [key]: v });
  }
  return (
    <div className="fieldgrid">
      <label>
        {prefix} provider
        <select
          value={value.provider}
          onChange={(e) => {
            const v = e.target.value;
            onChange({
              ...value,
              provider: v,
              base_url: defaults[v].url,
              model: defaults[v].model,
              api_key: "",
              send_temperature: v !== "gemini",
              min_request_interval: v === "gemini" ? 15 : 0,
            });
          }}
        >
          {Object.keys(defaults).map((p) => (
            <option key={p} value={p}>
              {p === "demo"
                ? "Synthetic demo"
                : p === "custom"
                  ? "Custom compatible API"
                  : p}
            </option>
          ))}
        </select>
      </label>
      <label>
        Model ID
        <input
          value={value.model}
          placeholder="Enter any model ID"
          onChange={(e) => set("model", e.target.value)}
        />
      </label>
      <label className="span2">
        API base URL
        <input
          type="url"
          value={value.base_url}
          placeholder="https://your-provider.example/v1"
          onChange={(e) => set("base_url", e.target.value)}
        />
      </label>
      <label className="span2">
        API key
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={value.api_key}
          placeholder="Temporary backend session memory"
          onChange={(e) => set("api_key", e.target.value)}
        />
      </label>
      {value.has_api_key && (
        <label className="checkline">
          <input
            type="checkbox"
            checked={!!value.clear_api_key}
            onChange={(e) =>
              onChange({
                ...value,
                clear_api_key: e.target.checked,
                api_key: "",
              })
            }
          />
          Clear saved key on next save
        </label>
      )}
      <label>
        Response format
        <select
          aria-label="Response format"
          value={value.response_format || "json_object"}
          onChange={(e) =>
            onChange({ ...value, response_format: e.target.value })
          }
        >
          <option value="json_object">
            JSON object + local schema validation
          </option>
          <option value="json_schema">
            Provider schema + full local validation
          </option>
          <option value="text">Text JSON (model lacks response_format)</option>
        </select>
      </label>
      <label>
        Output token parameter
        <select
          value={value.token_parameter || "auto"}
          onChange={(e) =>
            onChange({ ...value, token_parameter: e.target.value })
          }
        >
          <option value="auto">Provider default</option>
          <option value="max_tokens">max_tokens</option>
          <option value="max_completion_tokens">max_completion_tokens</option>
        </select>
      </label>
      <label className="checkline">
        <input
          type="checkbox"
          checked={value.send_temperature !== false}
          onChange={(e) =>
            onChange({ ...value, send_temperature: e.target.checked })
          }
        />
        Send temperature (disable if unsupported)
      </label>
      <label>
        Minimum request interval (seconds)
        <input
          type="number"
          min="0"
          max="120"
          value={value.min_request_interval || 0}
          onChange={(e) => set("min_request_interval", +e.target.value)}
        />
      </label>
      {value.provider === "gemini" && (
        <label>
          Gemini thinking level
          <select
            value={value.thinking_level || "auto"}
            onChange={(e) => set("thinking_level", e.target.value)}
          >
            {["auto", "MINIMAL", "LOW", "MEDIUM", "HIGH"].map((level) => (
              <option key={level}>{level}</option>
            ))}
          </select>
          <small>
            Use the model's supported levels. Gemini 3.5+ omits deprecated
            temperature. Token budgets include thinking.
          </small>
        </label>
      )}
      <label>
        Temperature
        <input
          type="number"
          step="0.1"
          min="0"
          max="2"
          value={value.temperature}
          onChange={(e) => set("temperature", +e.target.value)}
        />
      </label>
      <label>
        Maximum output tokens
        <input
          type="number"
          min="128"
          max="32000"
          value={value.max_tokens}
          onChange={(e) => set("max_tokens", +e.target.value)}
        />
      </label>
      <label>
        Timeout (seconds)
        <input
          type="number"
          min="2"
          max="120"
          value={value.timeout}
          onChange={(e) => set("timeout", +e.target.value)}
        />
      </label>
    </div>
  );
}
export default function AISettings({
  settings,
  onSave,
  token,
}: {
  settings: Settings;
  onSave: (s: Settings) => Promise<void>;
  token: string;
}) {
  const [draft, setDraft] = useState(settings);
  const [advanced, setAdvanced] = useState(
    Object.keys(settings.tasks).length > 0,
  );
  const [task, setTask] = useState("questions");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [health, setHealth] = useState("Checking backend…");
  const [verified, setVerified] = useState(false);
  async function checkHealth() {
    try {
      await api("/api/health", token);
      setHealth(
        "Backend reachable · local save is separate from provider verification",
      );
    } catch (e) {
      setHealth((e as Error).message);
    }
  }
  useEffect(() => {
    void checkHealth();
    const t = setInterval(() => void checkHealth(), 15000);
    return () => clearInterval(t);
  }, [token]);
  const [models, setModels] = useState<string[]>([]);
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await fn();
    } catch (e) {
      setVerified(false);
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const config = advanced ? draft.tasks[task] || draft.shared : draft.shared;
  return (
    <>
      <div className="pageintro">
        <h1>Your AI, your choice.</h1>
        <p>
          Bring a cloud model or a local endpoint. Keep control of every
          interview task.
        </p>
      </div>
      <div
        className="notice"
        role="region"
        aria-live="polite"
        aria-label="Backend health"
      >
        {health}
        <button onClick={checkHealth}>Retry health check</button>
      </div>
      <div className="settingslayout">
        <section className="panel">
          <div className="panelhead">
            <h2>Model configuration</h2>
            <span className="muted">Session only</span>
          </div>
          <div className="panelbody">
            <label className="checkline">
              <input
                type="checkbox"
                checked={advanced}
                onChange={(e) => {
                  setAdvanced(e.target.checked);
                  if (!e.target.checked) setDraft({ ...draft, tasks: {} });
                }}
              />{" "}
              Assign separate models to individual tasks
            </label>
            {advanced && (
              <label>
                Interview task
                <select value={task} onChange={(e) => setTask(e.target.value)}>
                  {[
                    "questions",
                    "followup",
                    "evaluation",
                    "report",
                    "profile",
                    "job",
                  ].map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>
            )}
            <ProviderFields
              value={config}
              onChange={(v) =>
                setDraft(
                  advanced
                    ? { ...draft, tasks: { ...draft.tasks, [task]: v } }
                    : { ...draft, shared: v },
                )
              }
            />
            <div className="buttonrow">
              <button
                disabled={busy || !token}
                onClick={() =>
                  run(async () => {
                    const r = await api(
                      "/api/providers/test",
                      token,
                      "POST",
                      config,
                    );
                    setVerified(true);
                    setMessage(
                      `${r.message} Latency: ${r.latency_ms} ms. Token usage: ${JSON.stringify(r.usage)}`,
                    );
                  })
                }
              >
                <PlugZap size={16} />
                Test connection
              </button>
              <button
                disabled={busy || !token}
                onClick={() =>
                  run(async () => {
                    const r = await api(
                      "/api/providers/models",
                      token,
                      "POST",
                      config,
                    );
                    setModels(r.models);
                    setMessage(
                      `${r.models.length} models discovered. Manual entry is always available.`,
                    );
                  })
                }
              >
                <RefreshCw size={15} />
                Discover models
              </button>
            </div>
            {models.length > 0 && (
              <label>
                Discovered models
                <select
                  value=""
                  onChange={(e) => {
                    const v = { ...config, model: e.target.value };
                    setDraft(
                      advanced
                        ? { ...draft, tasks: { ...draft.tasks, [task]: v } }
                        : { ...draft, shared: v },
                    );
                  }}
                >
                  <option value="">Select a model</option>
                  {models.map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </label>
            )}
            <hr />
            <h3>Speech services</h3>
            <label>
              Transcription engine
              <select
                aria-label="Transcription engine"
                value={draft.speech?.stt || "browser"}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    speech: {
                      stt: e.target.value,
                      tts_voice: draft.speech?.tts_voice || "",
                    },
                  })
                }
              >
                <option value="browser">
                  Browser recognition (when supported)
                </option>
                <option value="local-whisper">
                  Local Whisper (optional installation)
                </option>
              </select>
            </label>
            <label style={{ marginTop: 16 }}>
              Speech synthesis voice name
              <input
                value={draft.speech?.tts_voice || ""}
                placeholder="Browser default; enter an installed voice name"
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    speech: {
                      stt: draft.speech?.stt || "browser",
                      tts_voice: e.target.value,
                    },
                  })
                }
              />
            </label>
            <p className="muted">
              Local Whisper needs a preinstalled model and optional dependency.
              No automatic downloads. Browser voice and recognition support
              varies.
            </p>
            <hr />
            <label className="checkline">
              <input
                type="checkbox"
                checked={!!draft.fallback}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    fallback: e.target.checked
                      ? { ...initialProvider, provider: "custom", model: "" }
                      : null,
                  })
                }
              />{" "}
              Explicit fallback provider
            </label>
            {draft.fallback && (
              <>
                <p className="muted">
                  Fallback calls are disclosed in the studio and report. They
                  may use provider quota.
                </p>
                <ProviderFields
                  prefix="Fallback"
                  value={draft.fallback}
                  onChange={(v) => setDraft({ ...draft, fallback: v })}
                />
              </>
            )}
            <button
              className="primary"
              disabled={busy || !token}
              onClick={() =>
                run(async () => {
                  await onSave(draft);
                  setDraft(hideKeys(draft));
                  setVerified(false);
                  setMessage("Settings saved in this temporary session.");
                })
              }
            >
              Save AI settings
            </button>
            {message && (
              <div role="status" className="notice">
                {message}
              </div>
            )}
          </div>
        </section>
        <aside className="panel summary">
          <ShieldCheck className="accent" size={30} />
          <h2>Private by design.</h2>
          <p>
            Shared budgets are capped for profile (6000), job understanding
            (2400), follow-ups (1000) and evaluation (2400). Explicit task
            overrides take precedence. Reports use the validated snapshot
            without an extra AI call. Keys are masked and held in temporary
            session memory. They are excluded from reports and browser storage.
          </p>
          <p>
            Only interview text goes to the provider you select. Camera frames
            stay between your browser and the local backend.
          </p>
          <hr />
          <h3>Before a live request</h3>
          <p>
            Connection tests and interviews with external providers can consume
            your configured API quota. The synthetic demo makes no external
            requests.
          </p>
          <p>
            Remote endpoints require HTTPS. Local loopback endpoints require
            ALLOW_LOCAL_PROVIDERS=true on the backend.
          </p>
        </aside>
      </div>
    </>
  );
}
