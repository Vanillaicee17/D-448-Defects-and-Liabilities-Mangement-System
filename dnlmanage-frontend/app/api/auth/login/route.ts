import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE, ACCESS_MAX_AGE, BACKEND_URL, REFRESH_COOKIE, REFRESH_MAX_AGE,
  cookieOptions, forwardedFor, isSameOrigin,
} from "@/lib/server/session";

export async function POST(req: NextRequest) {
  if (!isSameOrigin(req)) return NextResponse.json({ detail: "Forbidden" }, { status: 403 });

  let email: unknown, password: unknown;
  try {
    ({ email, password } = await req.json());
  } catch {
    return NextResponse.json({ detail: "Invalid request" }, { status: 400 });
  }
  if (typeof email !== "string" || typeof password !== "string") {
    return NextResponse.json({ detail: "Email and password are required" }, { status: 400 });
  }

  const res = await fetch(`${BACKEND_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...forwardedFor(req) },
    body: JSON.stringify({ email, password }),
    cache: "no-store",
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    return NextResponse.json({ detail: body.detail ?? "Login failed" }, { status: res.status });
  }

  // Tokens go into httpOnly cookies and are never returned to browser JS.
  const response = NextResponse.json({ ok: true });
  response.cookies.set(ACCESS_COOKIE, body.access_token, cookieOptions(ACCESS_MAX_AGE));
  response.cookies.set(REFRESH_COOKIE, body.refresh_token, cookieOptions(REFRESH_MAX_AGE));
  return response;
}
