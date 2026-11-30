import { clerkMiddleware } from "@clerk/nextjs/server";
import { NextFetchEvent, NextRequest, NextResponse } from "next/server";

const clerk = clerkMiddleware(async (auth, request) => {
  const isPublicRoute = request.nextUrl.pathname.startsWith("/sign-in");
  if (!isPublicRoute) {
    await auth.protect();
  }
});

export default function middleware(request: NextRequest, event: NextFetchEvent) {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    return NextResponse.next();
  }
  return clerk(request, event);
}

export const config = {
  matcher: ["/((?!_next|.*\\..*).*)"],
};
