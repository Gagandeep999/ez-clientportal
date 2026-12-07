import Link from "next/link";

type WorkspaceNavProps = {
  clientId: string;
  active: "transactions" | "settings";
};

export function WorkspaceNav({ clientId, active }: WorkspaceNavProps) {
  return (
    <nav className="workspace-nav" aria-label="Workspace">
      <Link
        href={`/clients/${clientId}`}
        aria-current={active === "transactions" ? "page" : undefined}
      >
        Transactions
      </Link>
      <Link
        href={`/clients/${clientId}/settings`}
        aria-current={active === "settings" ? "page" : undefined}
      >
        Settings
      </Link>
    </nav>
  );
}
