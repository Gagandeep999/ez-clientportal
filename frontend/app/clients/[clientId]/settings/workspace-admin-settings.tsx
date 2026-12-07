"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useAuth } from "@clerk/nextjs";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";

type Profile = { id: number; name: string; is_active: boolean };
type WorkspaceMember = {
  user_id: number;
  email: string;
  role: "client" | "workspace_admin" | "global_admin";
  is_global_admin: boolean;
  access_since: string;
};
type PreviewRow = {
  id: number;
  row_number: number;
  transaction_date: string | null;
  description: string | null;
  amount: string | null;
  errors: string[];
  likely_duplicate: boolean;
};
type Preview = {
  draft_id: number;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  likely_duplicates: number;
  rows: PreviewRow[];
};

export function WorkspaceAdminSettings({ clientId }: { clientId: string }) {
  const { getToken } = useAuth();
  const [hasAdminAccess, setHasAdminAccess] = useState(false);
  const [currentUserId, setCurrentUserId] = useState<number | null>(null);
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [memberRoleChanges, setMemberRoleChanges] = useState<Record<number, "client" | "workspace_admin">>({});
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"client" | "workspace_admin">("client");
  const [inviting, setInviting] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [profileId, setProfileId] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [includeDuplicates, setIncludeDuplicates] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [updatingMemberId, setUpdatingMemberId] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const request = useCallback(async (path: string, init?: RequestInit) => {
    const token = await getToken();
    if (!token) throw new Error("Sign in to continue.");
    const headers = new Headers(init?.headers);
    headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail ?? "The request could not be completed.");
    }
    return response;
  }, [getToken]);

  const loadAdminSettings = useCallback(async () => {
    const [meResponse, workspaceResponse] = await Promise.all([
      request("/me"),
      request(`/clients/${clientId}`),
    ]);
    const me: { id: number; role: string } = await meResponse.json();
    const workspace: { workspace_role: string | null } = await workspaceResponse.json();
    const hasAdminRole = me.role === "admin" || workspace.workspace_role === "workspace_admin";
    setHasAdminAccess(hasAdminRole);
    setCurrentUserId(me.id);
    if (!hasAdminRole) return;

    const [profileResponse, memberResponse] = await Promise.all([
      request(`/admin/parser-profiles?client_id=${encodeURIComponent(clientId)}`),
      request(`/clients/${clientId}/members`),
    ]);
    const availableProfiles: Profile[] = await profileResponse.json();
    const workspaceMembers: WorkspaceMember[] = await memberResponse.json();
    setProfiles(availableProfiles);
    setProfileId((current) => current || String(availableProfiles.find((item) => item.is_active)?.id ?? ""));
    setMembers(workspaceMembers);
    const roleChanges: Record<number, "client" | "workspace_admin"> = {};
    for (const member of workspaceMembers) {
      if (!member.is_global_admin) {
        roleChanges[member.user_id] = member.role === "workspace_admin" ? "workspace_admin" : "client";
      }
    }
    setMemberRoleChanges(roleChanges);
  }, [clientId, request]);

  useEffect(() => {
    // Load workspace permissions and admin controls after the request completes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadAdminSettings().catch((loadError: unknown) => {
      setError(loadError instanceof Error ? loadError.message : "Unable to load workspace settings.");
    });
  }, [loadAdminSettings]);

  async function inviteUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setInviting(true);
    try {
      const response = await request(`/clients/${clientId}/invitations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      });
      const result: { status: "invited" | "existing_account_added" } = await response.json();
      setInviteEmail("");
      setInviteRole("client");
      setMessage(
        result.status === "existing_account_added"
          ? "Existing Clerk account added to this workspace. They can sign in with their existing account."
          : "Invitation sent. It expires in seven days.",
      );
    } catch (inviteError) {
      setError(inviteError instanceof Error ? inviteError.message : "Unable to send invitation.");
    } finally {
      setInviting(false);
    }
  }

  async function updateMemberRole(member: WorkspaceMember) {
    const nextRole = memberRoleChanges[member.user_id];
    if (!nextRole || nextRole === member.role || member.is_global_admin || member.user_id === currentUserId) return;

    setUpdatingMemberId(member.user_id);
    setError(null);
    setMessage(null);
    try {
      await request(`/clients/${clientId}/members/${member.user_id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: nextRole }),
      });
      setMembers((current) => current.map((item) => (
        item.user_id === member.user_id ? { ...item, role: nextRole } : item
      )));
      setMessage(`Updated access for ${member.email}.`);
    } catch (updateError) {
      setError(updateError instanceof Error ? updateError.message : "Unable to update member access.");
    } finally {
      setUpdatingMemberId(null);
    }
  }

  async function removeMember(member: WorkspaceMember) {
    if (member.is_global_admin || member.user_id === currentUserId) return;
    if (!window.confirm(`Remove ${member.email} from this workspace? They will lose access to its transactions and settings.`)) return;

    setUpdatingMemberId(member.user_id);
    setError(null);
    setMessage(null);
    try {
      await request(`/clients/${clientId}/members/${member.user_id}`, { method: "DELETE" });
      setMembers((current) => current.filter((item) => item.user_id !== member.user_id));
      setMessage(`Removed ${member.email} from this workspace.`);
    } catch (removeError) {
      setError(removeError instanceof Error ? removeError.message : "Unable to remove workspace access.");
    } finally {
      setUpdatingMemberId(null);
    }
  }

  async function previewCsv(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !profileId) {
      setError("Choose a CSV file and parser profile.");
      return;
    }
    const token = await getToken();
    if (!token) {
      setError("Sign in to continue.");
      return;
    }
    const formData = new FormData();
    formData.set("file", file);
    formData.set("parser_profile_id", profileId);
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const response = await fetch(`${apiBaseUrl}/clients/${clientId}/imports/preview`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? "Unable to preview CSV.");
      }
      setPreview(await response.json());
      setIncludeDuplicates([]);
    } catch (previewError) {
      setError(previewError instanceof Error ? previewError.message : "Unable to preview CSV.");
    } finally {
      setBusy(false);
    }
  }

  async function commitCsv() {
    if (!preview) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const response = await request(`/imports/${preview.draft_id}/commit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ include_duplicate_row_ids: includeDuplicates }),
      });
      const result = await response.json();
      setMessage(`Imported ${result.imported_count} transactions; skipped ${result.skipped_duplicate_count} likely duplicates.`);
      setPreview(null);
      setFile(null);
      setIncludeDuplicates([]);
    } catch (commitError) {
      setError(commitError instanceof Error ? commitError.message : "Unable to confirm import.");
    } finally {
      setBusy(false);
    }
  }

  if (!hasAdminAccess) return error ? <p className="error">{error}</p> : null;

  return (
    <section className="stack workspace-admin-settings">
      {error ? <p className="error" role="alert">{error}</p> : null}
      {message ? <p className="success" role="status">{message}</p> : null}
      <details className="panel stack settings-section" id="workspace-access">
        <summary className="settings-section-heading">
          <h2>Invite a user</h2>
        </summary>
        <div className="settings-section-content stack">
          <p className="muted">The selected role applies only in this workspace; it does not grant global administrator access.</p>
          <form className="inline-form" onSubmit={inviteUser}>
            <label className="field">
              <span>Email address</span>
              <input type="email" required value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} />
            </label>
            <label className="field">
              <span>Workspace role</span>
              <select
                value={inviteRole}
                onChange={(event) => setInviteRole(
                  event.target.value === "workspace_admin" ? "workspace_admin" : "client",
                )}
              >
                <option value="client">Member</option>
                <option value="workspace_admin">Workspace admin</option>
              </select>
            </label>
            <button className="button-secondary" disabled={inviting}>
              {inviting ? "Sending…" : "Send invitation"}
            </button>
          </form>
        </div>
      </details>
      <details className="panel stack settings-section">
        <summary className="settings-section-heading">
          <h2>Workspace members</h2>
        </summary>
        <div className="settings-section-content stack">
          <p className="muted">Manage roles for existing members. At least one workspace admin must remain assigned.</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Email</th><th>Role</th><th>Access since</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {members.map((member) => (
                  <tr key={member.user_id}>
                    <td>{member.email}</td>
                    <td>
                      {member.is_global_admin || member.user_id === currentUserId
                        ? member.is_global_admin ? "Global admin" : "Workspace admin (you)"
                        : (
                          <select
                            aria-label={`Role for ${member.email}`}
                            value={memberRoleChanges[member.user_id] ?? member.role}
                            onChange={(event) => {
                              const nextRole = event.target.value === "workspace_admin" ? "workspace_admin" : "client";
                              setMemberRoleChanges((current) => ({ ...current, [member.user_id]: nextRole }));
                            }}
                          >
                            <option value="client">Member</option>
                            <option value="workspace_admin">Workspace admin</option>
                          </select>
                        )}
                    </td>
                    <td>{new Date(member.access_since).toLocaleDateString()}</td>
                    <td>
                      {!member.is_global_admin && member.user_id !== currentUserId ? (
                        <div className="actions">
                          <button
                            className="button-secondary"
                            type="button"
                            disabled={
                              updatingMemberId !== null
                              || memberRoleChanges[member.user_id] === undefined
                              || memberRoleChanges[member.user_id] === member.role
                            }
                            onClick={() => void updateMemberRole(member)}
                          >
                            {updatingMemberId === member.user_id ? "Saving…" : "Save role"}
                          </button>
                          <button
                            className="button-secondary danger-button"
                            type="button"
                            disabled={updatingMemberId !== null}
                            onClick={() => void removeMember(member)}
                          >
                            {updatingMemberId === member.user_id ? "Working…" : "Remove access"}
                          </button>
                        </div>
                      ) : null}
                    </td>
                  </tr>
                ))}
                {!members.length ? <tr><td colSpan={4} className="muted empty-state">No workspace members yet.</td></tr> : null}
              </tbody>
            </table>
          </div>
        </div>
      </details>
      <details className="panel stack settings-section">
        <summary className="settings-section-heading">
          <h2>Import transactions</h2>
        </summary>
        <div className="settings-section-content stack">
          <p className="muted">Preview and validate the CSV before committing. The uploaded file itself is not retained.</p>
          <form className="inline-form" onSubmit={previewCsv}>
            <label className="field">
              <span>Parser profile</span>
              <select value={profileId} onChange={(event) => setProfileId(event.target.value)} required>
                <option value="">Select a profile</option>
                {profiles.filter((profile) => profile.is_active).map((profile) => (
                  <option key={profile.id} value={profile.id}>{profile.name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>CSV file</span>
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                required
              />
            </label>
            <button className="button" disabled={busy || !profiles.some((profile) => profile.is_active)}>
              {busy ? "Working…" : "Preview CSV"}
            </button>
            <Link
              className="button-secondary"
              href={`/admin/parser-profiles?clientId=${encodeURIComponent(clientId)}&returnTo=${encodeURIComponent(`/clients/${clientId}/settings`)}`}
            >
              Manage profiles
            </Link>
          </form>
          {preview ? (
            <div className="stack">
              <div className="stat-row">
                <div className="stat"><strong>{preview.valid_rows}</strong><span>Valid</span></div>
                <div className="stat"><strong>{preview.invalid_rows}</strong><span>Invalid</span></div>
                <div className="stat"><strong>{preview.likely_duplicates}</strong><span>Likely duplicates</span></div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Include</th><th>Row</th><th>Date</th><th>Description</th><th>Amount</th><th>Review</th></tr></thead>
                  <tbody>
                    {preview.rows.map((row) => (
                      <tr key={row.id}>
                        <td>
                          {row.likely_duplicate ? (
                            <input
                              aria-label={`Include duplicate CSV row ${row.row_number}`}
                              type="checkbox"
                              checked={includeDuplicates.includes(row.id)}
                              disabled={row.errors.length > 0}
                              onChange={() => setIncludeDuplicates((current) => current.includes(row.id)
                                ? current.filter((id) => id !== row.id)
                                : [...current, row.id])}
                            />
                          ) : row.errors.length ? "—" : "Included"}
                        </td>
                        <td>{row.row_number}</td>
                        <td>{row.transaction_date ?? "—"}</td>
                        <td>{row.description ?? "—"}</td>
                        <td>{row.amount ?? "—"}</td>
                        <td>{row.errors.length ? row.errors.join("; ") : row.likely_duplicate ? "Likely duplicate — choose whether to include" : "Ready"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <button
                className="button"
                disabled={
                  busy
                  || preview.valid_rows === 0
                  || (preview.valid_rows === preview.likely_duplicates && includeDuplicates.length === 0)
                }
                onClick={commitCsv}
              >
                Confirm import
              </button>
            </div>
          ) : null}
        </div>
      </details>
    </section>
  );
}
