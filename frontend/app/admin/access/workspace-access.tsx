"use client";

import Link from "next/link";
import { UserButton, useAuth, useUser } from "@clerk/nextjs";
import { useCallback, useEffect, useState } from "react";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";

type AccessStatus = "active" | "inactive" | "pending" | "expired" | "accepted_without_access";
type WorkspaceAccess = {
  client_id: number;
  workspace_name: string;
  email: string;
  status: AccessStatus;
  role: string | null;
  invited_at: string | null;
  accepted_at: string | null;
  expires_at: string | null;
  access_since: string | null;
};

const statusLabels: Record<AccessStatus, string> = {
  active: "Has access",
  inactive: "Account inactive",
  pending: "Invitation pending",
  expired: "Invitation expired",
  accepted_without_access: "Accepted; no membership",
};

function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "—";
}

function formatRole(role: string | null): string {
  if (role === "global_admin") return "Global administrator";
  if (role === "workspace_admin") return "Workspace administrator";
  if (role === "client") return "Member";
  return "—";
}

export function WorkspaceAccessPage() {
  const { getToken } = useAuth();
  const { user } = useUser();
  const [rows, setRows] = useState<WorkspaceAccess[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAccess = useCallback(async () => {
    const token = await getToken();
    if (!token) throw new Error("Sign in to continue.");
    const response = await fetch(`${apiBaseUrl}/admin/workspace-access`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail ?? "Unable to load workspace access.");
    }
    setRows(await response.json());
  }, [getToken]);

  useEffect(() => {
    loadAccess()
      .catch((loadError: unknown) => {
        setError(loadError instanceof Error ? loadError.message : "Unable to load workspace access.");
      })
      .finally(() => setLoading(false));
  }, [loadAccess]);

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">EzPath Client Portal</Link>
        <div className="actions">
          <Link className="button-secondary" href="/">All workspaces</Link>
          <span className="muted">{user?.primaryEmailAddress?.emailAddress}</span>
          <UserButton />
        </div>
      </header>
      <section className="panel stack">
        <div>
          <p className="eyebrow">Administrator</p>
          <h1>Workspace access</h1>
          <p className="muted">
            Review users with workspace access and invitations that are pending or expired.
          </p>
        </div>
        {error ? <p className="error">{error}</p> : null}
        {loading ? <p className="muted">Loading access records…</p> : null}
        {!loading && !error && rows.length === 0 ? (
          <p className="muted">No workspace memberships or invitations found.</p>
        ) : null}
        {!loading && rows.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Workspace</th>
                  <th>Email</th>
                  <th>Status</th>
                  <th>Role</th>
                  <th>Invited</th>
                  <th>Accepted</th>
                  <th>Access since</th>
                  <th>Invitation expires</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={`${row.client_id}:${row.email}`}>
                    <td>{row.workspace_name}</td>
                    <td>{row.email}</td>
                    <td>
                      <span className={`access-status access-status-${row.status}`}>
                        {statusLabels[row.status]}
                      </span>
                    </td>
                    <td>{formatRole(row.role)}</td>
                    <td>{formatDate(row.invited_at)}</td>
                    <td>{formatDate(row.accepted_at)}</td>
                    <td>{formatDate(row.access_since)}</td>
                    <td>{formatDate(row.expires_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        <p className="muted">
          Invitation status reflects EzPath records. A user has workspace access only when a membership exists.
        </p>
      </section>
    </main>
  );
}
