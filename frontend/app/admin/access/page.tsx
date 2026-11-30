import { SetupNotice } from "../../components/SetupNotice";
import { WorkspaceAccessPage } from "./workspace-access";

export default function AdminWorkspaceAccess() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <SetupNotice />;
  return <WorkspaceAccessPage />;
}
