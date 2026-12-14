import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API = process.env.OPSPILOT_API_URL ?? "http://127.0.0.1:8000";
const COOKIE = "opspilot_key";

type User = { name: string; role: string };

// Ask the OpsPilot API who this key belongs to. Returns null if the key is not accepted.
async function whoAmI(key: string): Promise<User | null> {
  const res = await fetch(`${API}/me`, {
    headers: { "X-API-Key": key },
    cache: "no-store",
  });
  if (!res.ok) return null;
  return (await res.json()) as User;
}

// Who is signed in right now?
export async function GET() {
  const store = await cookies();
  const key = store.get(COOKIE)?.value;
  if (!key) return NextResponse.json({ user: null });
  try {
    return NextResponse.json({ user: await whoAmI(key) });
  } catch {
    return NextResponse.json({ user: null, error: "api_unreachable" });
  }
}

// Sign in: check the key, then keep it in an HttpOnly cookie.
export async function POST(request: Request) {
  let body: { apiKey?: unknown };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid request" }, { status: 400 });
  }
  const apiKey = typeof body.apiKey === "string" ? body.apiKey.trim() : "";
  if (!apiKey || apiKey.length > 200) {
    return NextResponse.json({ error: "Enter your API key" }, { status: 400 });
  }

  let user: User | null;
  try {
    user = await whoAmI(apiKey);
  } catch {
    return NextResponse.json(
      { error: "Cannot reach the OpsPilot API. Is it running on port 8000?" },
      { status: 502 },
    );
  }
  if (!user) {
    return NextResponse.json({ error: "That key was not accepted" }, { status: 401 });
  }

  const store = await cookies();
  store.set(COOKIE, apiKey, {
    httpOnly: true, // page scripts cannot read it
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 8, // 8 hours
    secure: process.env.NODE_ENV === "production",
  });
  return NextResponse.json({ user });
}

// Sign out.
export async function DELETE() {
  const store = await cookies();
  store.delete(COOKIE);
  return NextResponse.json({ ok: true });
}