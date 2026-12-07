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
  user_id: number | null;
  status: AccessStatus;
  role: string | null;
  invited_at: string | null;
  accepted_at: string | null;
  expires_at: string | null;
  access_since: string | null;
};
type WorkspaceRole = "client" | "workspace_admin";

function accessKey(row: WorkspaceAccess): string {
  return `${row.client_id}:${row.email.toLowerCase()}`;
}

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
  const [roleChanges, setRoleChanges] = useState<Record<string, WorkspaceRole>>({});
  const [loading, setLoading] = useState(true);
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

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
    const accessRows: WorkspaceAccess[] = await response.json();
    setRows(accessRows);
    const initialRoleChanges: Record<string, WorkspaceRole> = {};
    for (const row of accessRows) {
      if (row.user_id !== null && row.role !== "global_admin") {
        initialRoleChanges[accessKey(row)] = row.role === "workspace_admin" ? "workspace_admin" : "client";
      }
    }
    setRoleChanges(initialRoleChanges);
  }, [getToken]);

  async function saveRole(row: WorkspaceAccess) {
    if (row.user_id === null || row.role === "global_admin") return;
    const key = accessKey(row);
    const role = roleChanges[key] ?? "client";
    if (role === row.role) return;

    setSavingKey(key);
    setError(null);
    setMessage(null);
    try {
      const token = await getToken();
      if (!token) throw new Error("Sign in to continue.");
      const response = await fetch(
        `${apiBaseUrl}/clients/${row.client_id}/members/${row.user_id}`,
        {
          method: "PATCH",
          headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
          body: JSON.stringify({ role }),
        },
      );
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? "Unable to update workspace role.");
      }
      setRows((current) => current.map((item) => (
        accessKey(item) === key ? { ...item, role } : item
      )));
      setMessage(`Updated ${row.email}'s role in ${row.workspace_name}.`);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Unable to update workspace role.");
    } finally {
      setSavingKey(null);
    }
  }

  useEffect(() => {
    // Load access records and update state when the request completes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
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
            Review workspace access and invitations. Change a member’s workspace-admin role here; this does not change their global role.
          </p>
        </div>
        {error ? <p className="error">{error}</p> : null}
        {message ? <p className="success" role="status">{message}</p> : null}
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
                  <th>Workspace role</th>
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
                    <td>
                      {row.user_id !== null && row.role !== "global_admin" ? (
                        <div className="actions">
                          <select
                            aria-label={`Workspace role for ${row.email} in ${row.workspace_name}`}
                            value={roleChanges[accessKey(row)] ?? "client"}
                            onChange={(event) => {
                              const role = event.target.value === "workspace_admin" ? "workspace_admin" : "client";
                              setRoleChanges((current) => ({ ...current, [accessKey(row)]: role }));
                            }}
                          >
                            <option value="client">Member</option>
                            <option value="workspace_admin">Workspace admin</option>
                          </select>
                          <button
                            className="button-secondary"
                            type="button"
                            disabled={
                              savingKey !== null
                              || (roleChanges[accessKey(row)] ?? "client") === row.role
                            }
                            onClick={() => void saveRole(row)}
                          >
                            {savingKey === accessKey(row) ? "Saving…" : "Save role"}
                          </button>
                        </div>
                      ) : formatRole(row.role)}
                    </td>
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
          Role changes are available once an invitation is accepted and a membership exists. A user has workspace access only when a membership exists.
        </p>
      </section>
    </main>
  );
}
