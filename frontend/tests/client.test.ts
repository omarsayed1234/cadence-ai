import { describe, it, expect, vi, afterEach } from "vitest";
import { api, clock, initialProvider, initialSetup } from "../lib/api";
describe("Interview client", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("formats elapsed interview time", () => {
    expect(clock(65)).toBe("01:05");
    expect(clock(0)).toBe("00:00");
  });
  it("defaults to private text mode with expressions disabled", () => {
    expect(initialSetup.text_only).toBe(true);
    expect(initialSetup.expressions).toBe(false);
    expect(initialSetup.microphone).toBe(false);
    expect(initialProvider.provider).toBe("demo");
  });
  it("keeps arbitrary provider model IDs", () => {
    const settings = {
      ...initialProvider,
      model: "organization/my-model:latest",
    };
    expect(settings.model).toBe("organization/my-model:latest");
  });
  it("sends configuration to the temporary session", async () => {
    const mock = vi
      .fn()
      .mockResolvedValue({ ok: true, json: async () => ({ saved: true }) });
    vi.stubGlobal("fetch", mock);
    await api("/api/settings", "session-token", "PUT", {
      shared: initialProvider,
    });
    expect(mock.mock.calls[0][1].headers["X-Session-ID"]).toBe("session-token");
    expect(JSON.parse(mock.mock.calls[0][1].body).shared.provider).toBe("demo");
  });
  it("shows actionable backend errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        json: async () => ({ detail: "Authentication failed." }),
      }),
    );
    await expect(api("/test", "token")).rejects.toThrow(
      "Authentication failed.",
    );
  });
});

it("uses same-origin requests and turns transport errors into actionable failures", async () => {
  const { API, ApiError } = await import("../lib/api");
  expect(API).toBe("");
  vi.stubGlobal(
    "fetch",
    vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
  );
  try {
    await api("/api/settings", "token");
    throw new Error("Expected failure");
  } catch (e) {
    expect(e).toBeInstanceOf(ApiError);
    expect((e as InstanceType<typeof ApiError>).kind).toBe(
      "backend_unreachable",
    );
    expect((e as Error).message).not.toBe("Failed to fetch");
  } finally {
    vi.unstubAllGlobals();
  }
});
it("rejects a successful HTTP response with malformed JSON", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers(),
      json: async () => {
        throw new Error("invalid");
      },
    }),
  );
  await expect(api("/api/settings", "token")).rejects.toThrow(
    "unreadable response",
  );
  vi.unstubAllGlobals();
});
it("clears submitted key values and reflects explicit key removal", async () => {
  const { hideKeys } = await import("../lib/api");
  const clean = hideKeys({
    shared: { ...initialProvider, api_key: "private-marker" },
    tasks: {},
    fallback: null,
  });
  expect(clean.shared.api_key).toBe("");
  expect(clean.shared.has_api_key).toBe(true);
  expect(
    hideKeys({ ...clean, shared: { ...clean.shared, clear_api_key: true } })
      .shared.has_api_key,
  ).toBe(false);
});

it("report transport errors are actionable and corrupt PDF responses are rejected", async () => {
  const { download, ApiError } = await import("../lib/api");
  vi.stubGlobal(
    "fetch",
    vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
  );
  await expect(download("pdf", "token")).rejects.toMatchObject({
    kind: "export_transport",
  });
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response('{"not":"pdf"}', {
        headers: { "Content-Type": "application/json" },
      }),
    ),
  );
  await expect(download("pdf", "token")).rejects.toMatchObject({
    kind: "invalid_report",
  });
  vi.unstubAllGlobals();
});
