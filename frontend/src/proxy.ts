import { NextResponse, type NextRequest } from "next/server";

// Optimistic redirect only: real authorization is enforced by the API on every request.
export function proxy(request: NextRequest) {
  if (!request.cookies.has("cl_session")) {
    const url = new URL("/login", request.url);
    url.searchParams.set("next", request.nextUrl.pathname);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/app/:path*", "/admin/:path*"],
};
