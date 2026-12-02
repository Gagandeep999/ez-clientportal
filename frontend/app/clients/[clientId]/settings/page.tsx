import { SetupNotice } from "../../../components/SetupNotice";
import { CategorySettingsPage } from "./categories-settings";

export default function ClientSettings() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <SetupNotice />;
  return <CategorySettingsPage />;
}
