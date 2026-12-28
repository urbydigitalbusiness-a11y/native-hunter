import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

// Server-side proxy: the pipeline token never reaches the browser.
// Only allowlisted API prefixes and methods are forwarded.
const ALLOWED_PREFIXES = [
  "dashboard", "ad-networks", "publishers", "publisher-pages",
  "capture-jobs", "capture-runs", "agent-logs",
];

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  if (!path?.length || !ALLOWED_PREFIXES.includes(path[0])) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }
  const base = process.env.BACKEND_API_URL;
  const token = process.env.CAPTURE_PIPELINE_TOKEN;
  if (!base || !token) {
    return NextResponse.json({ error: "API não configurada" }, { status: 503 });
  }
  const url = new URL(base.replace(/\/$/, "") + "/" + path.map(encodeURIComponent).join("/"));
  request.nextUrl.searchParams.forEach((value, key) => url.searchParams.set(key, value));
  try {
    const hasBody = ["POST", "PATCH", "PUT"].includes(request.method);
    const response = await fetch(url, {
      method: request.method,
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
      headers: {
        "X-Pipeline-Token": token,
        ...(hasBody ? { "Content-Type": "application/json" } : {}),
      },
      body: hasBody ? await request.text() : undefined,
    });
    const text = await response.text();
    return new NextResponse(text || null, {
      status: response.status,
      headers: { "Content-Type": response.headers.get("content-type") ?? "application/json" },
    });
  } catch {
    return NextResponse.json({ error: "Não foi possível conectar à API" }, { status: 502 });
  }
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
