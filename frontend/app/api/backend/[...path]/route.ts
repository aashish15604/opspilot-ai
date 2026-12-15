import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API = process.env.OPSPILOT_API_URL ?? "http://127.0.0.1:8000";

// Only these API paths may be reached through the website:
// incidents (list, one, decision, events) and the simulated service (view, reset).
const ALLOWED = /^(incidents(\/[A-Za-z0-9-]{3,40}(\/(decision|events))?)?|simulation(\/reset)?)$/;

type Context = { params: Promise<{ path: string[] }> };

async function forward(request: Request, ctx: Context) {
  const { path } = await ctx.params;
  const target = path.join("/");
  if (!ALLOWED.test(target)) {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }

  const store = await cookies();
  const key = store.get("opspilot_key")?.value;
  if (!key) {
    return NextResponse.json({ detail: "Sign in first" }, { status: 401 });
  }

  const headers: Record<string, string> = { "X-API-Key": key };
  const init: RequestInit = { method: request.method, headers, cache: "no-store" };
  if (request.method === "POST") {
    headers["Content-Type"] = "application/json";
    init.body = await request.text();
  }

  try {
    const res = await fetch(`${API}/${target}`, init);
    return new NextResponse(await res.text(), {
      status: res.status,
      headers: { "Content-Type": res.headers.get("content-type") ?? "application/json" },
    });
  } catch {
    return NextResponse.json({ detail: "Cannot reach the OpsPilot API." }, { status: 502 });
  }
}

export const GET = forward;
export const POST = forward;