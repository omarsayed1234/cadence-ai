import { NextRequest } from "next/server";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function proxy(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const origin = req.headers.get("origin");
  if (
    origin &&
    new URL(origin).host !== (req.headers.get("host") || req.nextUrl.host)
  )
    return Response.json(
      { detail: "Cross-origin app requests are not allowed.", kind: "origin" },
      { status: 403 },
    );
  const trace = crypto.randomUUID().replaceAll("-", "").slice(0, 16);
  try {
    const { path } = await context.params;
    const base = process.env.CADENCE_BACKEND_URL || "http://127.0.0.1:8000";
    const url = new URL("/api/" + path.map(encodeURIComponent).join("/"), base);
    url.search = req.nextUrl.search;
    const headers = new Headers();
    for (const name of ["content-type", "x-session-id"]) {
      const value = req.headers.get(name);
      if (value) headers.set(name, value);
    }
    const chunks: Uint8Array[] = [];
    let size = 0;
    if (req.body) {
      const reader = req.body.getReader();
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        size += value.length;
        if (size > 6000000) {
          await reader.cancel();
          return Response.json(
            {
              detail: "Upload exceeds 6 MB request limit.",
              kind: "validation",
            },
            { status: 413 },
          );
        }
        chunks.push(value);
      }
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const c of chunks) {
      bytes.set(c, offset);
      offset += c.length;
    }
    const upstream = await fetch(url, {
      method: req.method,
      headers,
      body: ["GET", "HEAD"].includes(req.method) ? undefined : bytes,
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.any([req.signal, AbortSignal.timeout(600000)]),
    });
    const out = new Headers({
      "Cache-Control": "no-store",
      "X-Trace-ID": upstream.headers.get("x-trace-id") || trace,
    });
    for (const name of ["content-type", "content-disposition"]) {
      const value = upstream.headers.get(name);
      if (value) out.set(name, value);
    }
    // Complete bounded report/API transfers before returning a response. This also
    // keeps upstream read failures inside the safe error boundary.
    const responseChunks: Uint8Array[] = [];
    let responseSize = 0;
    const reader = upstream.body?.getReader();
    if (reader) {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        responseSize += value.length;
        if (responseSize > 32000000) {
          await reader.cancel();
          return Response.json(
            {
              detail:
                "The report is too large to transfer. Reduce the session size or use browser print; your interview is preserved.",
              kind: "response_too_large",
            },
            { status: 502 },
          );
        }
        responseChunks.push(value);
      }
    }
    const responseBytes = new Uint8Array(responseSize);
    let responseOffset = 0;
    for (const chunk of responseChunks) {
      responseBytes.set(chunk, responseOffset);
      responseOffset += chunk.length;
    }
    return new Response(
      [204, 304].includes(upstream.status) ? null : responseBytes,
      { status: upstream.status, headers: out },
    );
  } catch {
    return Response.json(
      {
        detail:
          "Local backend is unreachable. Start Cadence with scripts/start-cadence.ps1, then retry. Your saved session token has been kept.",
        kind: "backend_unreachable",
        trace_id: trace,
      },
      {
        status: 503,
        headers: { "Cache-Control": "no-store", "X-Trace-ID": trace },
      },
    );
  }
}
export {
  proxy as GET,
  proxy as POST,
  proxy as PUT,
  proxy as DELETE,
  proxy as OPTIONS,
};
