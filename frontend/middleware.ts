import { NextResponse, type NextRequest } from "next/server";

// "Найти образ" (pin.me) is its own Vercel project, served here at /look (Vercel multi-zones).
const PINME_URL = (process.env.PINME_URL ?? "https://pinme-neon.vercel.app").replace(/\/$/, "");

/**
 * Proxy /look/* to pin.me. Behind a proxy pin.me sees our IP, not the visitor's, so we pass the
 * visitor's IP in x-looq-client-ip, signed with the shared LOOQ_PROXY_KEY (pin.me ignores the
 * header without the key). Incoming copies of both headers are dropped: they could be forged.
 */
function proxyToLook(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const headers = new Headers(req.headers);
  headers.delete("x-looq-client-ip");
  headers.delete("x-looq-proxy-key");
  const key = process.env.LOOQ_PROXY_KEY;
  const ip = req.headers.get("x-real-ip") ?? req.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  if (key && ip) {
    headers.set("x-looq-client-ip", ip);
    headers.set("x-looq-proxy-key", key);
  }
  return NextResponse.rewrite(new URL(`${pathname}${search}`, PINME_URL), { request: { headers } });
}

export function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;
  if (pathname === "/look" || pathname.startsWith("/look/")) return proxyToLook(req);

  // Cheap guard: no cookie → login page. The API still verifies the JWT on every call.
  if (pathname.startsWith("/admin") && pathname !== "/admin/login") {
    if (!req.cookies.get("fitme_admin")) {
      const url = req.nextUrl.clone();
      url.pathname = "/admin/login";
      url.searchParams.set("next", pathname);
      return NextResponse.redirect(url);
    }
  }
  return NextResponse.next();
}

export const config = { matcher: ["/admin/:path*", "/look", "/look/:path*"] };
