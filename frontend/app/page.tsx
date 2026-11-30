import { SetupNotice } from "./components/SetupNotice";
import { PortalDashboard } from "./portal/PortalDashboard";

export default function HomePage() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    return <SetupNotice />;
  }
  return <PortalDashboard />;
}
