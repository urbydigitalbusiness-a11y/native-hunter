import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest, context: { params: Promise<{ resource: string }> }) {
  const { resource } = await context.params;
  if (!["summary", "library"].includes(resource)) return NextResponse.json({ error: "Not found" }, { status: 404 });
  const base = process.env.BACKEND_API_URL;
  const token = process.env.CAPTURE_PIPELINE_TOKEN;
  if (!base || !token) return NextResponse.json({ error: "API não configurada" }, { status: 503 });
  try {
    const url = new URL(base.replace(/\/$/, "") + "/dashboard/" + resource);
    if (resource === "library") {
      for (const key of ["search", "country_code", "network_id", "device_type", "domain", "observed_from", "observed_to", "limit", "offset"]) {
        const value = request.nextUrl.searchParams.get(key);
        if (value) url.searchParams.set(key, value);
      }
    }
    const response = await fetch(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
      headers: { "X-Pipeline-Token": token },
    });
    return NextResponse.json(await response.json(), { status: response.status });
  } catch {
    return NextResponse.json({ error: "Não foi possível conectar à API" }, { status: 502 });
  }
}
