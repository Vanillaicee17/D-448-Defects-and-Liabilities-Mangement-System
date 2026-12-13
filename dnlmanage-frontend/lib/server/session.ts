import "server-only";
import type { NextRequest } from "next/server";

/** Backend base URL. Server-only: the browser never talks to the API directly. */
export const BACKEND_URL = (process.env.BACKEND_URL ?? "http://localhost:8000").replace(/\/$/, "");

export const ACCESS_COOKIE = "d448_at";
export const REFRESH_COOKIE = "d448_rt";

const secure = process.env.NODE_ENV === "production";

/** httpOnly + SameSite=Strict: tokens are unreadable by JS (XSS) and not sent cross-site (CSRF). */
export const cookieOptions = (maxAgeSeconds: number) => ({
  httpOnly: true,
  secure,
  sameSite: "strict" as const,
  path: "/",
  maxAge: maxAgeSeconds,
});

export const ACCESS_MAX_AGE = Number(process.env.ACCESS_COOKIE_MAX_AGE ?? 25 * 60);
export const REFRESH_MAX_AGE = Number(process.env.REFRESH_COOKIE_MAX_AGE ?? 7 * 24 * 60 * 60);

/** Defence in depth on top of SameSite: state-changing requests must come from our own origin. */
export function isSameOrigin(req: NextRequest): boolean {
  const origin = req.headers.get("origin");
  if (!origin) return false;
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

/** Forward the end user's IP so the backend's per-IP login limiter sees real clients, not this server. */
export function forwardedFor(req: NextRequest): Record<string, string> {
  const ip = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ?? req.headers.get("x-real-ip");
  return ip ? { "X-Forwarded-For": ip } : {};
}

export async function refreshAccessToken(refreshToken: string, req: NextRequest): Promise<string | null> {
  const res = await fetch(`${BACKEND_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...forwardedFor(req) },
    body: JSON.stringify({ refresh_token: refreshToken }),
    cache: "no-store",
  });
  if (!res.ok) return null;
  const body = await res.json();
  return typeof body.access_token === "string" ? body.access_token : null;
}
