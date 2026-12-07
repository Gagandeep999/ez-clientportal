"use client";

import { useSearchParams } from "next/navigation";
import { SignIn } from "@clerk/nextjs";
import { SetupNotice } from "../../components/SetupNotice";

export default function SignInPage() {
  const searchParams = useSearchParams();
  const requestedRedirect = searchParams.get("redirect_url");
  const redirectUrl = requestedRedirect === "/" || requestedRedirect?.match(/^\/clients\/\d+$/)
    ? requestedRedirect
    : "/";
  const signUpUrl = `/sign-up?redirect_url=${encodeURIComponent(redirectUrl)}`;
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <SetupNotice />;
  return (
    <main className="shell">
      <div className="setup-card">
        <SignIn
          forceRedirectUrl={redirectUrl}
          fallbackRedirectUrl={redirectUrl}
          signUpUrl={signUpUrl}
        />
      </div>
    </main>
  );
}
