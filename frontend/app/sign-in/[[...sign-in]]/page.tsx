import { SignIn } from "@clerk/nextjs";
import { SetupNotice } from "../../components/SetupNotice";

export default function SignInPage() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <SetupNotice />;
  return <main className="shell"><div className="setup-card"><SignIn /></div></main>;
}
