import { NextRequest, NextResponse } from "next/server";

// Cookie names duplicated here on purpose: proxy shouldn't import server modules.
const SESSION_COOKIES = ["d448_at", "d448_rt"];

/** Redirect unauthenticated visitors to /login (the API itself still enforces auth on every call). */
export function proxy(req: NextRequest) {
  const hasSession = SESSION_COOKIES.some((c) => req.cookies.has(c));
  if (!hasSession) {
    const url = new URL("/login", req.url);
    const next = req.nextUrl.pathname + req.nextUrl.search;
    if (next !== "/") url.searchParams.set("next", next);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|login).*)"],
};
