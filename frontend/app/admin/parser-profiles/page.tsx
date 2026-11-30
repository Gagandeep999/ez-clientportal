import { SetupNotice } from "../../components/SetupNotice";
import { ParserProfilesPage } from "./profiles";

export default function AdminParserProfiles() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <SetupNotice />;
  return <ParserProfilesPage />;
}
