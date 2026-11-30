import { SetupNotice } from "../../components/SetupNotice";
import { ClientWorkspacePage } from "./workspace";

export default async function ClientPage() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <SetupNotice />;
  return <ClientWorkspacePage />;
}
