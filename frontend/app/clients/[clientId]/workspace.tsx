"use client";

import Link from "next/link";
import { UserButton, useAuth, useUser } from "@clerk/nextjs";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";

type Note = { id: number; body: string; created_at: string; temporaryId?: string; pending?: boolean };
type Transaction = {
  id: number;
  client_id: number;
  transaction_date: string;
  description: string;
  amount: string;
  account_name: string | null;
  tax_included: boolean;
  category_id: number | null;
  category_name: string | null;
  notes: Note[];
};
type Category = { id: number; name: string };
type WorkspaceMember = {
  user_id: number;
  email: string;
  role: "client" | "workspace_admin" | "global_admin";
  is_global_admin: boolean;
  access_since: string;
};
type Progress = { total: number; categorized: number; remaining: number };
type Profile = { id: number; name: string; is_active: boolean };
type PageData = { items: Transaction[]; total: number; page: number; page_size: number };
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

export function ClientWorkspacePage() {
  const params = useParams<{ clientId: string }>();
  const clientId = params.clientId;
  const { getToken, isLoaded } = useAuth();
  const { user } = useUser();
  const [clientName, setClientName] = useState("");
  const [workspaceCode, setWorkspaceCode] = useState("");
  const [role, setRole] = useState<string | null>(null);
  const [currentUserId, setCurrentUserId] = useState<number | null>(null);
  const [workspaceMembers, setWorkspaceMembers] = useState<WorkspaceMember[]>([]);
  const [memberRoleChanges, setMemberRoleChanges] = useState<Record<number, "client" | "workspace_admin">>({});
  const [updatingMemberId, setUpdatingMemberId] = useState<number | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [accounts, setAccounts] = useState<string[]>([]);
  const [progress, setProgress] = useState<Progress>({ total: 0, categorized: 0, remaining: 0 });
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [selectingAll, setSelectingAll] = useState(false);
  const [bulkCategoryId, setBulkCategoryId] = useState("");
  const [bulkCategorizing, setBulkCategorizing] = useState(false);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [accountFilter, setAccountFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sortBy, setSortBy] = useState("transaction_date");
  const [sortOrder, setSortOrder] = useState("desc");
  const [search, setSearch] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"client" | "workspace_admin">("client");
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [noteError, setNoteError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [profileId, setProfileId] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [includeDuplicates, setIncludeDuplicates] = useState<number[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [updatingCategoryIds, setUpdatingCategoryIds] = useState<number[]>([]);
  const [updatingTaxIds, setUpdatingTaxIds] = useState<number[]>([]);
  const [savingNoteIds, setSavingNoteIds] = useState<number[]>([]);
  const [noteTransactionId, setNoteTransactionId] = useState<number | null>(null);
  const noteDialogRef = useRef<HTMLDialogElement>(null);
  const pageSize = 50;
  const hasActiveFilters = Boolean(
    search || statusFilter || categoryFilter || accountFilter || dateFrom || dateTo
    || sortBy !== "transaction_date" || sortOrder !== "desc",
  );

  const request = useCallback(async (path: string, init?: RequestInit) => {
    const token = await getToken();
    if (!token) throw new Error("Sign in to continue.");
    const response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(init?.headers ?? {}),
      },
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail ?? "The request could not be completed.");
    }
    return response;
  }, [getToken]);

  const loadWorkspace = useCallback(async () => {
    setError(null);
    const transactionParams = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      search,
      sort_by: sortBy,
      sort_order: sortOrder,
    });
    if (statusFilter) transactionParams.set("status", statusFilter);
    if (categoryFilter) transactionParams.set("category_id", categoryFilter);
    if (accountFilter) transactionParams.set("account_name", accountFilter);
    if (dateFrom) transactionParams.set("date_from", dateFrom);
    if (dateTo) transactionParams.set("date_to", dateTo);
    const [meResponse, clientResponse, categoryResponse, transactionResponse, progressResponse, accountResponse] = await Promise.all([
      request("/me"),
      request(`/clients/${clientId}`),
      request(`/clients/${clientId}/categories`),
      request(`/clients/${clientId}/transactions?${transactionParams.toString()}`),
      request(`/clients/${clientId}/transactions/progress`),
      request(`/clients/${clientId}/transactions/accounts`),
    ]);
    const me = await meResponse.json();
    const client = await clientResponse.json();
    const categoryList: Category[] = await categoryResponse.json();
    const transactionPage: PageData = await transactionResponse.json();
    const progressData: Progress = await progressResponse.json();
    const accountList: string[] = await accountResponse.json();
    const workspaceAdmin = me.role === "admin" || client.workspace_role === "workspace_admin";
    setCurrentUserId(me.id);
    setRole(workspaceAdmin ? "admin" : me.role);
    setClientName(client.name);
    setWorkspaceCode(client.workspace_code);
    setCategories(categoryList);
    setTransactions(transactionPage.items);
    setTotal(transactionPage.total);
    setProgress(progressData);
    setAccounts(accountList);
    if (workspaceAdmin) {
      const [profilesResponse, membersResponse] = await Promise.all([
        request(`/admin/parser-profiles?client_id=${encodeURIComponent(clientId)}`),
        request(`/clients/${clientId}/members`),
      ]);
      const availableProfiles: Profile[] = await profilesResponse.json();
      const members: WorkspaceMember[] = await membersResponse.json();
      setProfiles(availableProfiles);
      setProfileId((current) => current || String(availableProfiles.find((item) => item.is_active)?.id ?? ""));
      setWorkspaceMembers(members);
      const roleChanges: Record<number, "client" | "workspace_admin"> = {};
      for (const member of members) {
        if (!member.is_global_admin) {
          roleChanges[member.user_id] = member.role === "workspace_admin" ? "workspace_admin" : "client";
        }
      }
      setMemberRoleChanges(roleChanges);
    } else {
      setProfiles([]);
      setWorkspaceMembers([]);
      setMemberRoleChanges({});
    }
  }, [accountFilter, categoryFilter, clientId, dateFrom, dateTo, page, pageSize, request, search, sortBy, sortOrder, statusFilter]);

  useEffect(() => {
    if (!isLoaded) return;
    // Data loading updates component state after the requests complete.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadWorkspace().catch((loadError: unknown) => {
      setError(loadError instanceof Error ? loadError.message : "Unable to load workspace.");
    });
  }, [isLoaded, loadWorkspace]);

  useEffect(() => {
    const dialog = noteDialogRef.current;
    if (!dialog) return;

    if (noteTransactionId !== null && !dialog.open) dialog.showModal();
    if (noteTransactionId === null && dialog.open) dialog.close();
  }, [noteTransactionId]);

  const noteTransaction = transactions.find((item) => item.id === noteTransactionId);

  async function setCategory(transactionId: number, categoryId: string) {
    const transaction = transactions.find((item) => item.id === transactionId);
    if (!transaction || updatingCategoryIds.includes(transactionId)) return;

    const previousCategoryId = transaction.category_id;
    const previousCategoryName = transaction.category_name;
    const nextCategoryId = categoryId ? Number(categoryId) : null;
    if (previousCategoryId === nextCategoryId) return;
    const nextCategoryName = categories.find((item) => item.id === nextCategoryId)?.name ?? null;
    const progressDelta = Number(nextCategoryId !== null) - Number(previousCategoryId !== null);
    setUpdatingCategoryIds((current) => [...current, transactionId]);
    setTransactions((current) => current.map((item) => (
      item.id === transactionId
        ? { ...item, category_id: nextCategoryId, category_name: nextCategoryName }
        : item
    )));
    if (progressDelta) {
      setProgress((current) => ({
        ...current,
        categorized: current.categorized + progressDelta,
        remaining: current.remaining - progressDelta,
      }));
    }
    setError(null);
    try {
      await request(`/transactions/${transactionId}/category`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ category_id: nextCategoryId }),
      });
    } catch (updateError) {
      setTransactions((current) => current.map((item) => (
        item.id === transactionId
          ? { ...item, category_id: previousCategoryId, category_name: previousCategoryName }
          : item
      )));
      if (progressDelta) {
        setProgress((current) => ({
          ...current,
          categorized: current.categorized - progressDelta,
          remaining: current.remaining + progressDelta,
        }));
      }
      setError(updateError instanceof Error ? updateError.message : "Unable to save category.");
      return;
    } finally {
      setUpdatingCategoryIds((current) => current.filter((id) => id !== transactionId));
    }

    if (categoryFilter || statusFilter || sortBy === "category") {
      loadWorkspace().catch((loadError: unknown) => {
        setError(loadError instanceof Error ? loadError.message : "Unable to refresh transactions.");
      });
    }
  }

  async function setTaxIncluded(transactionId: number, taxIncluded: boolean) {
    const transaction = transactions.find((item) => item.id === transactionId);
    if (!transaction || updatingTaxIds.includes(transactionId)) return;

    const previousValue = transaction.tax_included;
    setUpdatingTaxIds((current) => [...current, transactionId]);
    setTransactions((current) => current.map((item) => (
      item.id === transactionId ? { ...item, tax_included: taxIncluded } : item
    )));
    setError(null);
    try {
      await request(`/transactions/${transactionId}/tax-included`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tax_included: taxIncluded }),
      });
    } catch (updateError) {
      setTransactions((current) => current.map((item) => (
        item.id === transactionId ? { ...item, tax_included: previousValue } : item
      )));
      setError(updateError instanceof Error ? updateError.message : "Unable to update tax-included status.");
    } finally {
      setUpdatingTaxIds((current) => current.filter((id) => id !== transactionId));
    }
  }

  async function deleteTransaction(transaction: Transaction) {
    const confirmed = window.confirm(
      `Delete the transaction "${transaction.description}" dated ${transaction.transaction_date} for ${transaction.amount}? This cannot be undone.`
    );
    if (!confirmed) return;

    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await request(`/admin/transactions/${transaction.id}`, { method: "DELETE" });
      setSelectedIds((current) => current.filter((id) => id !== transaction.id));
      await loadWorkspace();
      setMessage("Transaction deleted.");
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Unable to delete transaction.");
    } finally {
      setBusy(false);
    }
  }

  async function addNote(event: FormEvent<HTMLFormElement>, transactionId: number) {
    event.preventDefault();
    const body = notes[transactionId]?.trim();
    if (!body || savingNoteIds.includes(transactionId)) return;

    const temporaryId = crypto.randomUUID();
    const optimisticNote: Note = {
      id: 0,
      body,
      created_at: new Date().toISOString(),
      temporaryId,
      pending: true,
    };
    setSavingNoteIds((current) => [...current, transactionId]);
    setTransactions((current) => current.map((item) => (
      item.id === transactionId ? { ...item, notes: [...item.notes, optimisticNote] } : item
    )));
    setError(null);
    setNoteError(null);
    try {
      const response = await request(`/transactions/${transactionId}/notes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ body }),
      });
      const savedNote: Note = await response.json();
      setTransactions((current) => current.map((item) => (
        item.id === transactionId
          ? { ...item, notes: item.notes.map((note) => note.temporaryId === temporaryId ? savedNote : note) }
          : item
      )));
      setNotes((current) => ({ ...current, [transactionId]: "" }));
    } catch (noteError) {
      setTransactions((current) => current.map((item) => (
        item.id === transactionId
          ? { ...item, notes: item.notes.filter((note) => note.temporaryId !== temporaryId) }
          : item
      )));
      setNoteError(noteError instanceof Error ? noteError.message : "Unable to save note.");
    } finally {
      setSavingNoteIds((current) => current.filter((id) => id !== transactionId));
    }
  }

  async function inviteUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await request(`/clients/${clientId}/invitations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      });
      setInviteEmail("");
      setInviteRole("client");
      setMessage("Invitation sent. It expires in seven days.");
    } catch (inviteError) {
      setError(inviteError instanceof Error ? inviteError.message : "Unable to send invitation.");
    }
  }

  async function updateWorkspaceMemberRole(member: WorkspaceMember) {
    const nextRole = memberRoleChanges[member.user_id];
    if (!nextRole || nextRole === member.role || member.is_global_admin) return;

    setUpdatingMemberId(member.user_id);
    setError(null);
    setMessage(null);
    try {
      await request(`/clients/${clientId}/members/${member.user_id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: nextRole }),
      });
      setWorkspaceMembers((current) => current.map((item) => (
        item.user_id === member.user_id ? { ...item, role: nextRole } : item
      )));
      setMessage(`Updated access for ${member.email}.`);
    } catch (updateError) {
      setError(updateError instanceof Error ? updateError.message : "Unable to update member access.");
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
    if (!token) return;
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
      const result: Preview = await response.json();
      setPreview(result);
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
      await loadWorkspace();
    } catch (commitError) {
      setError(commitError instanceof Error ? commitError.message : "Unable to confirm import.");
    } finally {
      setBusy(false);
    }
  }

  async function exportSelected() {
    setError(null);
    try {
      const response = await request(`/admin/clients/${clientId}/transactions/export`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ transaction_ids: selectedIds }),
      });
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `client-${clientId}-transactions.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (exportError) {
      setError(exportError instanceof Error ? exportError.message : "Unable to export selected transactions.");
    }
  }

  function toggleSelected(transactionId: number) {
    setSelectedIds((current) => current.includes(transactionId)
      ? current.filter((id) => id !== transactionId)
      : [...current, transactionId]);
  }

  function updateTransactionFilter(setFilter: (value: string) => void, value: string) {
    setPage(1);
    setSelectedIds([]);
    setFilter(value);
  }

  function clearTransactionFilters() {
    setPage(1);
    setSelectedIds([]);
    setSearch("");
    setStatusFilter("");
    setCategoryFilter("");
    setAccountFilter("");
    setDateFrom("");
    setDateTo("");
    setSortBy("transaction_date");
    setSortOrder("desc");
  }

  async function categorizeSelected() {
    if (!selectedIds.length || !bulkCategoryId || bulkCategorizing || busy) return;
    setBulkCategorizing(true);
    setError(null);
    setMessage(null);

    const failedIds: number[] = [];
    let updatedCount = 0;
    try {
      for (let offset = 0; offset < selectedIds.length; offset += 5) {
        const batch = selectedIds.slice(offset, offset + 5);
        const results = await Promise.allSettled(
          batch.map((transactionId) => request(`/transactions/${transactionId}/category`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ category_id: Number(bulkCategoryId) }),
          })),
        );
        results.forEach((result, index) => {
          if (result.status === "fulfilled") updatedCount += 1;
          else failedIds.push(batch[index]);
        });
      }

      setSelectedIds(failedIds);
      setBulkCategoryId("");
      await loadWorkspace();
      if (failedIds.length) {
        setError(`Updated ${updatedCount} transaction${updatedCount === 1 ? "" : "s"}; ${failedIds.length} could not be updated. Failed transactions remain selected.`);
      } else {
        setMessage(`Updated ${updatedCount} transaction${updatedCount === 1 ? "" : "s"}.`);
      }
    } catch (categorizeError) {
      setError(categorizeError instanceof Error ? categorizeError.message : "Unable to update selected categories.");
    } finally {
      setBulkCategorizing(false);
    }
  }

  async function toggleAllFilteredTransactions(checked: boolean) {
    if (!checked) {
      setSelectedIds([]);
      return;
    }

    setSelectingAll(true);
    setError(null);
    try {
      const pageSize = 100;
      const params = new URLSearchParams({
        page: "1",
        page_size: String(pageSize),
        search,
        sort_by: sortBy,
        sort_order: sortOrder,
      });
      if (statusFilter) params.set("status", statusFilter);
      if (categoryFilter) params.set("category_id", categoryFilter);
      if (accountFilter) params.set("account_name", accountFilter);
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);

      const firstResponse = await request(`/clients/${clientId}/transactions?${params.toString()}`);
      const firstPage: PageData = await firstResponse.json();
      const pageCount = Math.ceil(firstPage.total / pageSize);
      const selectedTransactionIds = firstPage.items.map((transaction) => transaction.id);
      for (let firstPageInBatch = 2; firstPageInBatch <= pageCount; firstPageInBatch += 5) {
        const pagesInBatch = Array.from(
          { length: Math.min(5, pageCount - firstPageInBatch + 1) },
          (_, index) => firstPageInBatch + index,
        );
        const pageIds = await Promise.all(pagesInBatch.map(async (pageNumber) => {
          const pageParams = new URLSearchParams(params);
          pageParams.set("page", String(pageNumber));
          const response = await request(`/clients/${clientId}/transactions?${pageParams.toString()}`);
          const pageData: PageData = await response.json();
          return pageData.items.map((transaction) => transaction.id);
        }));
        selectedTransactionIds.push(...pageIds.flat());
      }
      setSelectedIds(selectedTransactionIds);
    } catch (selectionError) {
      setError(selectionError instanceof Error ? selectionError.message : "Unable to select all matching transactions.");
    } finally {
      setSelectingAll(false);
    }
  }

  if (!isLoaded) return <main className="shell"><p>Loading workspace…</p></main>;

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">EzPath Client Portal</Link>
        <div className="actions">
          <Link className="button-secondary" href="/">All workspaces</Link>
          <Link className="button-secondary" href={`/clients/${clientId}/settings`}>Settings</Link>
          <span className="muted">{user?.primaryEmailAddress?.emailAddress}</span>
          <UserButton />
        </div>
      </header>
      <section className="stack">
        <div className="panel">
          <p className="eyebrow">{role === "admin" ? "Workspace administration" : "Client workspace"}</p>
          <h1>{clientName || "Transactions"}</h1>
          <p className="muted">Workspace code: {workspaceCode}</p>
          <div className="stat-row">
            <div className="stat"><strong>{progress.total}</strong><span>Total transactions</span></div>
            <div className="stat"><strong>{progress.categorized}</strong><span>Categorized</span></div>
            <div className="stat"><strong>{progress.remaining}</strong><span>Remaining</span></div>
          </div>
        </div>

        {error ? <p className="error">{error}</p> : null}
        {message ? <p className="success">{message}</p> : null}

        {role === "admin" ? (
          <>
            <section className="panel stack">
              <div>
                <h2>Invite a workspace user</h2>
                <p className="muted">The selected role applies only in this workspace; it does not grant global administrator access.</p>
              </div>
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
                <button className="button-secondary">Send invitation</button>
              </form>
            </section>
            <section className="panel stack">
              <div>
                <h2>Workspace members</h2>
                <p className="muted">Manage roles for existing members. At least one workspace admin must remain assigned.</p>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Email</th><th>Role</th><th>Access since</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {workspaceMembers.map((member) => (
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
                          {!member.is_global_admin ? (
                            <button
                              className="button-secondary"
                              type="button"
                              disabled={
                                updatingMemberId !== null
                                || memberRoleChanges[member.user_id] === undefined
                                || memberRoleChanges[member.user_id] === member.role
                              }
                              onClick={() => void updateWorkspaceMemberRole(member)}
                            >
                              {updatingMemberId === member.user_id ? "Saving…" : "Save role"}
                            </button>
                          ) : null}
                        </td>
                      </tr>
                    ))}
                    {!workspaceMembers.length ? <tr><td colSpan={4} className="muted empty-state">No workspace members yet.</td></tr> : null}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="panel stack">
              <div>
                <h2>Import transactions</h2>
                <p className="muted">Preview and validate the CSV before committing. The uploaded file itself is not retained.</p>
              </div>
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
                  <input type="file" accept=".csv,text/csv" onChange={(event) => setFile(event.target.files?.[0] ?? null)} required />
                </label>
                <button className="button" disabled={busy || !profiles.some((profile) => profile.is_active)}>
                  {busy ? "Working…" : "Preview CSV"}
                </button>
                <Link
                  className="button-secondary"
                  href={`/admin/parser-profiles?clientId=${encodeURIComponent(clientId)}&returnTo=${encodeURIComponent(`/clients/${clientId}`)}`}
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
                            <td>{row.row_number}</td><td>{row.transaction_date ?? "—"}</td>
                            <td>{row.description ?? "—"}</td><td>{row.amount ?? "—"}</td>
                            <td>{row.errors.length ? row.errors.join("; ") : row.likely_duplicate ? "Likely duplicate — choose whether to include" : "Ready"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <button
                    className="button"
                    disabled={busy || preview.valid_rows === 0 || (preview.valid_rows === preview.likely_duplicates && includeDuplicates.length === 0)}
                    onClick={commitCsv}
                  >
                    Confirm import
                  </button>
                </div>
              ) : null}
            </section>
          </>
        ) : null}

        <section className="panel stack">
          <div className="transaction-controls">
            <label className="field">
              <span>Search description</span>
              <input value={search} disabled={selectingAll || bulkCategorizing} onChange={(event) => updateTransactionFilter(setSearch, event.target.value)} />
            </label>
            <label className="field">
              <span>Classification</span>
              <select value={statusFilter} disabled={selectingAll || bulkCategorizing} onChange={(event) => updateTransactionFilter(setStatusFilter, event.target.value)}>
                <option value="">All</option><option value="uncategorized">Needs category</option><option value="categorized">Categorized</option>
              </select>
            </label>
            <div className="actions">
              {hasActiveFilters ? (
                <button className="button-secondary" disabled={selectingAll || bulkCategorizing} onClick={clearTransactionFilters}>
                  Clear filters
                </button>
              ) : null}
              {role === "admin" ? (
                <button className="button-secondary" disabled={!selectedIds.length || selectingAll || bulkCategorizing} onClick={exportSelected}>
                  Export selected ({selectedIds.length})
                </button>
              ) : null}
            </div>
          </div>
          <details className="secondary-controls">
            <summary>More filters</summary>
            <div className="filter-grid">
              <label className="field">
                <span>Category</span>
                <select value={categoryFilter} disabled={selectingAll || bulkCategorizing} onChange={(event) => updateTransactionFilter(setCategoryFilter, event.target.value)}>
                  <option value="">All categories</option>
                  {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                </select>
              </label>
              <label className="field">
                <span>Account</span>
                <select value={accountFilter} disabled={selectingAll || bulkCategorizing} onChange={(event) => updateTransactionFilter(setAccountFilter, event.target.value)}>
                  <option value="">All accounts</option>
                  {accounts.map((account) => <option key={account} value={account}>{account}</option>)}
                </select>
              </label>
              <label className="field"><span>From</span><input type="date" value={dateFrom} disabled={selectingAll || bulkCategorizing} onChange={(event) => updateTransactionFilter(setDateFrom, event.target.value)} /></label>
              <label className="field"><span>To</span><input type="date" value={dateTo} disabled={selectingAll || bulkCategorizing} onChange={(event) => updateTransactionFilter(setDateTo, event.target.value)} /></label>
              <label className="field">
                <span>Sort by</span>
                <select value={sortBy} disabled={selectingAll || bulkCategorizing} onChange={(event) => { setPage(1); setSortBy(event.target.value); }}>
                  <option value="transaction_date">Date</option><option value="description">Description</option>
                  <option value="amount">Amount</option><option value="category">Category</option>
                </select>
              </label>
              <label className="field">
                <span>Order</span>
                <select value={sortOrder} disabled={selectingAll || bulkCategorizing} onChange={(event) => { setPage(1); setSortOrder(event.target.value); }}>
                  <option value="desc">Descending</option><option value="asc">Ascending</option>
                </select>
              </label>
            </div>
          </details>
          <div className="transaction-results">
            <span className="muted">{total} matching transaction{total === 1 ? "" : "s"}</span>
          </div>
          {selectedIds.length ? (
            <div className="actions selection-controls">
              <span className="muted">{selectedIds.length} selected</span>
              <label className="field">
                <span>Assign category</span>
                <select
                  value={bulkCategoryId}
                  disabled={selectingAll || bulkCategorizing || busy}
                  onChange={(event) => setBulkCategoryId(event.target.value)}
                >
                  <option value="">Choose a category</option>
                  {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                </select>
              </label>
              <button
                className="button-secondary"
                disabled={!bulkCategoryId || selectingAll || bulkCategorizing || busy}
                onClick={categorizeSelected}
              >
                {bulkCategorizing ? "Updating…" : "Apply to selected"}
              </button>
              <button
                className="button-secondary"
                disabled={selectingAll || bulkCategorizing || busy}
                onClick={() => setSelectedIds([])}
              >
                Clear selection
              </button>
            </div>
          ) : null}
          <div className="table-wrap">
            <table className="transaction-table">
              <thead>
                <tr>
                  <th>
                    <input
                      type="checkbox"
                      aria-label="Select all filtered transactions"
                      checked={total > 0 && selectedIds.length === total}
                      disabled={!total || selectingAll || bulkCategorizing || busy}
                      onChange={(event) => void toggleAllFilteredTransactions(event.target.checked)}
                    />
                  </th>
                  <th>Date</th><th>Description</th><th>Amount</th><th>Category</th><th>Notes</th><th>Tax Included</th>
                  {role === "admin" ? <th>Actions</th> : null}
                </tr>
              </thead>
              <tbody>
                {transactions.map((transaction) => (
                  <tr key={transaction.id}>
                    <td data-label="Select"><input aria-label={`Select transaction ${transaction.id}`} type="checkbox" checked={selectedIds.includes(transaction.id)} disabled={selectingAll || bulkCategorizing || busy} onChange={() => toggleSelected(transaction.id)} /></td>
                    <td data-label="Date">{transaction.transaction_date}</td>
                    <td data-label="Description">
                      <div className="transaction-description">
                        <strong>{transaction.description}</strong>
                        {transaction.account_name ? <span className="muted">{transaction.account_name}</span> : null}
                      </div>
                    </td>
                    <td
                      data-label="Amount"
                      className={Number(transaction.amount) < 0 ? "amount-negative" : "amount-positive"}
                    >
                      {transaction.amount}
                    </td>
                    <td data-label="Category">
                      <div className="category-control" aria-busy={updatingCategoryIds.includes(transaction.id)}>
                        <select
                          className="category-select"
                          aria-label={`Category for ${transaction.description}`}
                          value={transaction.category_id ?? ""}
                          disabled={busy || bulkCategorizing || updatingCategoryIds.includes(transaction.id)}
                          onChange={(event) => setCategory(transaction.id, event.target.value)}
                        >
                          <option value="">Uncategorized</option>
                          {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                        </select>
                        {updatingCategoryIds.includes(transaction.id) ? <span className="muted" role="status">Saving...</span> : null}
                      </div>
                    </td>
                    <td data-label="Notes">
                      <button
                        className="notes-trigger"
                        type="button"
                        aria-label={`View or add notes for ${transaction.description}`}
                        onClick={() => {
                          setNoteError(null);
                          setNoteTransactionId(transaction.id);
                        }}
                      >
                        {transaction.notes.length ? `View notes (${transaction.notes.length})` : "View / add"}
                      </button>
                    </td>
                    <td data-label="Tax Included">
                      <div className="tax-included-control" aria-busy={updatingTaxIds.includes(transaction.id)}>
                        <input
                          type="checkbox"
                          aria-label={`Tax included for ${transaction.description}`}
                          checked={transaction.tax_included}
                          disabled={busy || bulkCategorizing || updatingTaxIds.includes(transaction.id)}
                          onChange={(event) => setTaxIncluded(transaction.id, event.target.checked)}
                        />
                        {updatingTaxIds.includes(transaction.id) ? <span className="muted" role="status">Saving...</span> : null}
                      </div>
                    </td>
                    {role === "admin" ? (
                      <td data-label="Actions">
                        <button
                          className="button-secondary danger-button"
                          type="button"
                          disabled={busy || bulkCategorizing}
                          onClick={() => void deleteTransaction(transaction)}
                        >
                          Delete
                        </button>
                      </td>
                    ) : null}
                  </tr>
                ))}
                {!transactions.length ? <tr><td colSpan={role === "admin" ? 8 : 7} className="muted empty-state">No transactions match these filters.</td></tr> : null}
              </tbody>
            </table>
          </div>
          <div className="actions">
            <button className="button-secondary" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>Previous</button>
            <span className="muted">Page {page} of {Math.max(1, Math.ceil(total / pageSize))}</span>
            <button className="button-secondary" disabled={page * pageSize >= total} onClick={() => setPage((current) => current + 1)}>Next</button>
          </div>
        </section>
      </section>
      <dialog
        className="note-dialog"
        ref={noteDialogRef}
        aria-labelledby="note-dialog-title"
        onClose={() => setNoteTransactionId(null)}
        onClick={(event) => {
          if (event.target === event.currentTarget) noteDialogRef.current?.close();
        }}
      >
        {noteTransaction ? (
          <div className="note-dialog-content">
            <header className="note-dialog-header">
              <div>
                <h2 id="note-dialog-title">Transaction notes</h2>
                <p className="note-dialog-description">{noteTransaction.description}</p>
                <p className="muted note-dialog-context">
                  {noteTransaction.transaction_date} · {noteTransaction.amount}
                </p>
              </div>
              <button
                className="note-dialog-close"
                type="button"
                aria-label="Close notes"
                onClick={() => noteDialogRef.current?.close()}
              >
                ×
              </button>
            </header>
            <div className="note-dialog-list" aria-live="polite">
              {noteTransaction.notes.length ? noteTransaction.notes.map((note) => (
                <article className="note-dialog-item" key={note.temporaryId ?? note.id}>
                  <p>{note.body}</p>
                  <small className="muted">
                    {note.pending ? "Saving…" : new Date(note.created_at).toLocaleString()}
                  </small>
                </article>
              )) : <p className="muted note-dialog-empty">No notes yet. Add one below.</p>}
            </div>
            {noteError ? <p className="error" role="alert">{noteError}</p> : null}
            <form className="note-dialog-form" onSubmit={(event) => addNote(event, noteTransaction.id)}>
              <label className="field" htmlFor="transaction-note">
                <span>Add a note</span>
                <textarea
                  id="transaction-note"
                  autoFocus
                  placeholder="Write a note about this transaction"
                  value={notes[noteTransaction.id] ?? ""}
                  disabled={savingNoteIds.includes(noteTransaction.id)}
                  onChange={(event) => setNotes((current) => ({ ...current, [noteTransaction.id]: event.target.value }))}
                  maxLength={5000}
                  rows={4}
                />
              </label>
              <div className="actions note-dialog-actions">
                <button className="button-secondary" type="button" onClick={() => noteDialogRef.current?.close()}>
                  Cancel
                </button>
                <button
                  className="button"
                  disabled={!notes[noteTransaction.id]?.trim() || savingNoteIds.includes(noteTransaction.id)}
                >
                  {savingNoteIds.includes(noteTransaction.id) ? "Saving…" : "Add note"}
                </button>
              </div>
            </form>
          </div>
        ) : null}
      </dialog>
    </main>
  );
}
