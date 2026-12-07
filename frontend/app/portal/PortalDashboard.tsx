"use client";

import Link from "next/link";
import { SignInButton, UserButton, useAuth, useUser } from "@clerk/nextjs";
import { FormEvent, useCallback, useEffect, useState } from "react";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";

type Client = { id: number; name: string; workspace_code: string; status: string; workspace_role: string | null };
type UserInfo = { id: number; email: string; role: "admin" | "client" };

export function PortalDashboard() {
  const { isLoaded, isSignedIn, getToken } = useAuth();
  const { user } = useUser();
  const [clients, setClients] = useState<Client[]>([]);
  const [currentUser, setCurrentUser] = useState<UserInfo | null>(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [deletingClientId, setDeletingClientId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const isWorkspaceAdmin = clients.some((client) => client.workspace_role === "workspace_admin");

  const loadDashboard = useCallback(async () => {
    const token = await getToken();
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    const [meResponse, clientsResponse] = await Promise.all([
      fetch(`${apiBaseUrl}/me`, { headers }),
      fetch(`${apiBaseUrl}/clients`, { headers }),
    ]);
    if (!meResponse.ok || !clientsResponse.ok) {
      throw new Error("Your account is not provisioned for a ClientPortal workspace yet.");
    }
    setCurrentUser(await meResponse.json());
    setClients(await clientsResponse.json());
  }, [getToken]);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    // Data loading updates component state after the request completes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadDashboard().catch((loadError: unknown) => {
      setError(loadError instanceof Error ? loadError.message : "Unable to load workspaces.");
    });
  }, [isLoaded, isSignedIn, loadDashboard]);

  async function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = await getToken();
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${apiBaseUrl}/clients`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.trim() }),
      });
      if (!response.ok) throw new Error((await response.json()).detail ?? "Unable to create workspace.");
      setName("");
      await loadDashboard();
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : "Unable to create workspace.");
    } finally {
      setLoading(false);
    }
  }

  async function deleteWorkspace(client: Client) {
    const confirmed = window.confirm(
      `Delete "${client.name}" and all of its transactions, imports, categories, parser profiles, memberships, and invitations? This cannot be undone.`
    );
    if (!confirmed) return;

    setDeletingClientId(client.id);
    setError(null);
    try {
      const token = await getToken();
      if (!token) throw new Error("Sign in to continue.");
      const response = await fetch(`${apiBaseUrl}/clients/${client.id}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? "Unable to delete workspace.");
      }
      setClients((current) => current.filter((item) => item.id !== client.id));
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Unable to delete workspace.");
    } finally {
      setDeletingClientId(null);
    }
  }

  if (!isLoaded) return <main className="shell"><p>Loading sign-in…</p></main>;
  if (!isSignedIn) {
    return (
      <main className="shell">
        <section className="panel setup-card">
          <p className="eyebrow">EzPath Client Portal</p>
          <h1>Transactions, ready for review</h1>
          <p className="muted">Sign in to review transactions in your client workspace.</p>
          <div className="actions">
            <SignInButton mode="modal"><button className="button">Sign in</button></SignInButton>
            <Link className="button-secondary" href="/sign-up">Create account</Link>
          </div>
          <p className="muted">If you were invited, create your account or sign in with the same email address that received the invitation.</p>
        </section>
      </main>
    );
  }

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">EzPath Client Portal</Link>
        <div className="actions">
          {currentUser?.role === "admin" ? (
            <Link className="button-secondary" href="/admin/access">Workspace access</Link>
          ) : null}
          <span className="muted">{user?.primaryEmailAddress?.emailAddress}</span>
          <UserButton />
        </div>
      </header>
      <section className="stack">
        <div className="panel">
          <p className="eyebrow">
            {currentUser?.role === "admin"
              ? "Global administrator"
              : isWorkspaceAdmin ? "Workspace administrator" : "Client workspace"}
          </p>
          <h1>Workspaces</h1>
          <p className="muted">Choose a workspace to review its transactions and classification progress.</p>
          {error ? <p className="error">{error}</p> : null}
          <div className="grid">
            {clients.map((client) => (
              <div className="panel workspace-card" key={client.id}>
                <Link className="workspace-card-link" href={`/clients/${client.id}`}>
                  <h2>{client.name}</h2>
                  <p className="muted">Workspace code: {client.workspace_code}</p>
                  <p className="muted">Status: {client.status}</p>
                  {client.workspace_role === "workspace_admin" ? <p className="muted">Workspace administrator</p> : null}
                  <span>Open workspace →</span>
                </Link>
                {client.workspace_role === "workspace_admin" ? (
                  <Link className="button-secondary" href={`/clients/${client.id}/settings`}>
                    Workspace access
                  </Link>
                ) : null}
                {currentUser?.role === "admin" ? (
                  <button
                    className="button-secondary danger-button"
                    type="button"
                    disabled={deletingClientId !== null}
                    onClick={() => void deleteWorkspace(client)}
                  >
                    {deletingClientId === client.id ? "Deleting…" : "Delete workspace"}
                  </button>
                ) : null}
              </div>
            ))}
            {!clients.length && !error ? <p className="muted">No workspaces are assigned to your account.</p> : null}
          </div>
        </div>
        {currentUser?.role === "admin" ? (
          <form className="panel inline-form" onSubmit={createWorkspace}>
            <label className="field">
              <span>Create a client workspace</span>
              <input required maxLength={255} value={name} onChange={(event) => setName(event.target.value)} />
            </label>
            <button className="button" disabled={loading}>{loading ? "Creating…" : "Create workspace"}</button>
          </form>
        ) : null}
      </section>
    </main>
  );
}
