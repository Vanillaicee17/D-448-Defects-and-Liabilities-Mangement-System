/**
 * Backend-for-frontend proxy: /api/backend/<path> -> BACKEND_URL/<path>.
 * Adds the bearer token from the httpOnly cookie, transparently refreshes an
 * expired access token, and only exposes an allow-list of API areas.
 */
import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE, ACCESS_MAX_AGE, BACKEND_URL, REFRESH_COOKIE,
  cookieOptions, forwardedFor, isSameOrigin, refreshAccessToken,
} from "@/lib/server/session";

const ALLOWED_ROOTS = new Set([
  "defects", "vessels", "equipment", "vendors", "users", "assignments", "ingestion", "assistant",
]);
// /auth/login and /auth/refresh are only reachable via the dedicated cookie-setting routes.
const ALLOWED_EXACT = new Set(["auth/me"]);

async function handler(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const joined = path.join("/");
  if (!ALLOWED_ROOTS.has(path[0]) && !ALLOWED_EXACT.has(joined)) {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }
  if (path.some((seg) => seg === ".." || seg === "." || seg.includes("\\"))) {
    return NextResponse.json({ detail: "Bad path" }, { status: 400 });
  }
  if (req.method !== "GET" && !isSameOrigin(req)) {
    return NextResponse.json({ detail: "Forbidden" }, { status: 403 });
  }

  let access = req.cookies.get(ACCESS_COOKIE)?.value;
  const refresh = req.cookies.get(REFRESH_COOKIE)?.value;
  if (!access && !refresh) return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });

  // FastAPI collection routes are declared with a trailing slash ("/defects/").
  const target =
    `${BACKEND_URL}/${path.map(encodeURIComponent).join("/")}${path.length === 1 ? "/" : ""}${req.nextUrl.search}`;
  const body = req.method === "GET" || req.method === "HEAD" ? undefined : await req.arrayBuffer();
  const contentType = req.headers.get("content-type");

  const send = (token: string | undefined) =>
    fetch(target, {
      method: req.method,
      headers: {
        ...(contentType ? { "Content-Type": contentType } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...forwardedFor(req),
      },
      body,
      cache: "no-store",
      redirect: "manual",
    });

  let refreshed: string | null = null;
  if (!access && refresh) {
    refreshed = await refreshAccessToken(refresh, req);
    access = refreshed ?? undefined;
  }
  let res = await send(access);
  if (res.status === 401 && refresh && !refreshed) {
    refreshed = await refreshAccessToken(refresh, req);
    if (refreshed) res = await send(refreshed);
  }

  const response = new NextResponse(res.status === 204 ? null : await res.arrayBuffer(), {
    status: res.status,
    headers: { "Content-Type": res.headers.get("content-type") ?? "application/json", "Cache-Control": "no-store" },
  });
  if (refreshed) response.cookies.set(ACCESS_COOKIE, refreshed, cookieOptions(ACCESS_MAX_AGE));
  if (res.status === 401) {
    response.cookies.delete(ACCESS_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
  }
  return response;
}

export { handler as GET, handler as POST, handler as PATCH, handler as DELETE };
