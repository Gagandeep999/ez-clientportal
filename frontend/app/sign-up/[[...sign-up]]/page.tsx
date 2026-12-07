"use client";

import { useSearchParams } from "next/navigation";
import { SignUp } from "@clerk/nextjs";
import { SetupNotice } from "../../components/SetupNotice";

export default function SignUpPage() {
  const searchParams = useSearchParams();
  const requestedRedirect = searchParams.get("redirect_url");
  const redirectUrl = requestedRedirect === "/" || requestedRedirect?.match(/^\/clients\/\d+$/)
    ? requestedRedirect
    : "/";
  const signInUrl = `/sign-in?redirect_url=${encodeURIComponent(redirectUrl)}`;
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <SetupNotice />;
  return (
    <main className="shell">
      <div className="setup-card">
        <SignUp
          forceRedirectUrl={redirectUrl}
          fallbackRedirectUrl={redirectUrl}
          signInUrl={signInUrl}
        />
      </div>
    </main>
  );
}
