"use client";

import Link from "next/link";
import { SignInButton, UserButton, useAuth, useUser } from "@clerk/nextjs";
import { FormEvent, useCallback, useEffect, useState } from "react";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";

type Client = { id: number; name: string; status: string };
type UserInfo = { id: number; email: string; role: "admin" | "client" };

export function PortalDashboard() {
  const { isLoaded, isSignedIn, getToken } = useAuth();
  const { user } = useUser();
  const [clients, setClients] = useState<Client[]>([]);
  const [currentUser, setCurrentUser] = useState<UserInfo | null>(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  if (!isLoaded) return <main className="shell"><p>Loading sign-in…</p></main>;
  if (!isSignedIn) {
    return (
      <main className="shell">
        <section className="panel setup-card">
          <p className="eyebrow">EzPath Client Portal</p>
          <h1>Transactions, ready for review</h1>
          <p className="muted">Sign in to review transactions in your client workspace.</p>
          <SignInButton mode="modal"><button className="button">Sign in</button></SignInButton>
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
          <p className="eyebrow">{currentUser?.role === "admin" ? "Administrator" : "Client workspace"}</p>
          <h1>Workspaces</h1>
          <p className="muted">Choose a workspace to review its transactions and classification progress.</p>
          {error ? <p className="error">{error}</p> : null}
          <div className="grid">
            {clients.map((client) => (
              <Link className="panel workspace-card" href={`/clients/${client.id}`} key={client.id}>
                <h2>{client.name}</h2>
                <p className="muted">Status: {client.status}</p>
                <span>Open workspace →</span>
              </Link>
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
