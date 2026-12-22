export type Provider = {
  provider: string;
  model: string;
  base_url: string;
  api_key: string;
  temperature: number;
  max_tokens: number;
  timeout: number;
  min_request_interval?: number;
  thinking_level?: string;
  response_format?: string;
  token_parameter?: string;
  send_temperature?: boolean;
  clear_api_key?: boolean;
  has_api_key?: boolean;
};
export type Settings = {
  speech?: { stt: string; tts_voice: string };
  shared: Provider;
  tasks: Record<string, Provider>;
  fallback: Provider | null;
};
export type Setup = {
  candidate_name: string;
  job_title: string;
  job_description: string;
  experience: string;
  language: string;
  question_count: number;
  difficulty: string;
  interview_type: string;
  distribution: Record<string, number>;
  duration_minutes: number;
  max_followups: number;
  microphone: boolean;
  camera: boolean;
  expressions: boolean;
  speech_analytics: boolean;
  text_only: boolean;
  cv_text: string;
  external_text_consent?: boolean;
  reviewed_context?: boolean;
};
export type Question = {
  id: string;
  category: string;
  difficulty: string;
  question: string;
  competency: string;
  suggested_seconds: number;
  parent_id?: string;
};
export type Session = {
  state: string;
  index: number;
  total: number;
  answered: number;
  core_total: number;
  current_question: Question | null;
  followup: boolean;
  demo: boolean;
  provider_events: {
    task: string;
    provider: string;
    model: string;
    fallback_used?: boolean;
  }[];
};
export const initialProvider: Provider = {
  provider: "demo",
  model: "synthetic-coach-v1",
  base_url: "",
  api_key: "",
  temperature: 0.4,
  max_tokens: 6000,
  timeout: 45,
};
export const initialSetup: Setup = {
  candidate_name: "Practice candidate",
  job_title: "AI Engineer",
  job_description:
    "Design reliable AI applications, evaluate model quality, and communicate engineering trade-offs.",
  experience: "Mid-Level",
  language: "en-US",
  question_count: 8,
  difficulty: "balanced",
  interview_type: "mixed",
  distribution: {
    technical: 40,
    behavioral: 25,
    "problem-solving": 20,
    situational: 15,
  },
  duration_minutes: 20,
  max_followups: 1,
  microphone: false,
  camera: false,
  expressions: false,
  speech_analytics: true,
  text_only: true,
  cv_text: "",
};
// All browser traffic stays on the app origin. CADENCE_BACKEND_URL is server-only.
export const API = "";
export class ApiError extends Error {
  constructor(
    message: string,
    public kind: string,
    public status: number,
    public traceId = "",
  ) {
    super(message);
  }
}
export async function api(
  path: string,
  token: string,
  method = "GET",
  body?: unknown,
) {
  let response: Response;
  try {
    response = await fetch(API + path, {
      method,
      headers: {
        "X-Session-ID": token,
        ...(body instanceof FormData
          ? {}
          : { "Content-Type": "application/json" }),
      },
      body:
        body === undefined
          ? undefined
          : body instanceof FormData
            ? body
            : JSON.stringify(body),
      signal: AbortSignal.timeout(path.includes("/health") ? 6000 : 600000),
    });
  } catch (e) {
    throw new ApiError(
      (e as Error).name === "TimeoutError"
        ? "The request timed out. Your session has been kept; retry safely."
        : "The app connection was interrupted. Check the local launcher and retry.",
      "backend_unreachable",
      0,
    );
  }
  const trace = response.headers?.get("x-trace-id") || "";
  let data: any;
  try {
    data = await response.json();
  } catch {
    throw new ApiError(
      "Backend returned an unreadable response. Retry safely.",
      "invalid_response",
      response.status,
      trace,
    );
  }
  if (!response.ok)
    throw new ApiError(
      (data.detail || "Request failed.") +
        (data.fields?.length
          ? " Fields: " + data.fields.join(", ") + "."
          : "") +
        (trace ? " Trace: " + trace : ""),
      data.kind || "request_error",
      response.status,
      trace,
    );
  return data;
}
export function hideKeys(settings: Settings): Settings {
  const clean = (p: Provider) => ({
    ...p,
    has_api_key: p.clear_api_key ? false : p.has_api_key || !!p.api_key,
    api_key: "",
    clear_api_key: false,
  });
  return {
    ...settings,
    shared: clean(settings.shared),
    tasks: Object.fromEntries(
      Object.entries(settings.tasks).map(([k, p]) => [k, clean(p)]),
    ),
    fallback: settings.fallback ? clean(settings.fallback) : null,
  };
}
export async function download(kind: string, token: string) {
  let url = "";
  try {
    const r = await fetch(API + "/api/report/" + kind, {
      headers: { "X-Session-ID": token },
      signal: AbortSignal.timeout(45000),
    });
    if (!r.ok) {
      const error = await r
        .json()
        .catch(() => ({
          detail: "Report export failed. Retry; your interview is preserved.",
        }));
      throw new ApiError(
        error.detail || "Report export failed.",
        error.kind || "export",
        r.status,
        r.headers.get("x-trace-id") || "",
      );
    }
    const blob = await r.blob();
    if (
      kind === "pdf" &&
      (!r.headers.get("content-type")?.includes("application/pdf") ||
        (await blob.slice(0, 5).text()) !== "%PDF-")
    )
      throw new ApiError(
        "The PDF response was unreadable. Retry the export; your interview is preserved.",
        "invalid_report",
        r.status,
      );
    url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download =
      "cadence-interview." +
      ({ pdf: "pdf", json: "json", transcript: "txt" }[kind] || "txt");
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    a.remove();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError(
      (e as Error).name === "TimeoutError"
        ? "Report download timed out. Retry the export; your interview is preserved."
        : "The report transfer was interrupted. Retry the export; your interview results are preserved.",
      "export_transport",
      0,
    );
  } finally {
    if (url) setTimeout(() => URL.revokeObjectURL(url), 3000);
  }
}

export function clock(seconds: number) {
  return `${Math.floor(seconds / 60)
    .toString()
    .padStart(2, "0")}:${Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0")}`;
}
export function serializableSettings(settings: Settings) {
  return {
    ...settings,
    shared: { ...settings.shared },
    tasks: { ...settings.tasks },
  };
}
