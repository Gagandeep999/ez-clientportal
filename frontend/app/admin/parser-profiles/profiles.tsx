"use client";

import Link from "next/link";
import { UserButton, useAuth } from "@clerk/nextjs";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";
type ParserConfiguration = {
  header_row_number?: number;
  skip_rows_after_header?: number;
  delimiter?: string;
  encoding?: string;
  date_format?: string;
  decimal_separator?: string;
  thousands_separator?: string | null;
  columns?: Record<string, string>;
};
type Workspace = { id: number; name: string; workspace_code: string; workspace_role: string | null };
type Profile = { id: number; client_id: number; name: string; is_active: boolean; configuration: ParserConfiguration };

export function ParserProfilesPage() {
  const { getToken } = useAuth();
  const searchParams = useSearchParams();
  const returnToParam = searchParams.get("returnTo");
  const returnTo = returnToParam && /^\/clients\/\d+(?:\/settings)?$/.test(returnToParam)
    ? returnToParam
    : null;
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [isGlobalAdmin, setIsGlobalAdmin] = useState(false);
  const [selectedClientId, setSelectedClientId] = useState(searchParams.get("clientId") ?? "");
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [copyTargets, setCopyTargets] = useState<Record<number, string>>({});
  const [name, setName] = useState("");
  const [dateColumn, setDateColumn] = useState("Date");
  const [descriptionColumn, setDescriptionColumn] = useState("Description");
  const [amountColumn, setAmountColumn] = useState("Amount");
  const [debitColumn, setDebitColumn] = useState("");
  const [creditColumn, setCreditColumn] = useState("");
  const [accountColumn, setAccountColumn] = useState("");
  const [dateFormat, setDateFormat] = useState("%Y-%m-%d");
  const [headerRow, setHeaderRow] = useState("1");
  const [skipRows, setSkipRows] = useState("0");
  const [delimiter, setDelimiter] = useState(",");
  const [encoding, setEncoding] = useState("utf-8-sig");
  const [decimalSeparator, setDecimalSeparator] = useState(".");
  const [thousandsSeparator, setThousandsSeparator] = useState(",");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [editingProfileId, setEditingProfileId] = useState<number | null>(null);

  const request = useCallback(async (path: string, init?: RequestInit) => {
    const token = await getToken();
    if (!token) throw new Error("Sign in to continue.");
    const headers = new Headers(init?.headers);
    headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail ?? "Unable to complete the request.");
    }
    return response;
  }, [getToken]);

  const loadProfiles = useCallback(async () => {
    if (!selectedClientId) {
      setProfiles([]);
      return;
    }
    const response = await request(`/admin/parser-profiles?client_id=${encodeURIComponent(selectedClientId)}`);
    setProfiles(await response.json());
  }, [request, selectedClientId]);

  useEffect(() => {
    Promise.all([request("/me"), request("/clients")])
      .then(async ([meResponse, workspaceResponse]) => {
        const me: { role: string } = await meResponse.json();
        const allWorkspaces: Workspace[] = await workspaceResponse.json();
        const globalAdmin = me.role === "admin";
        const availableWorkspaces = globalAdmin
          ? allWorkspaces
          : allWorkspaces.filter((workspace) => workspace.workspace_role === "workspace_admin");
        setIsGlobalAdmin(globalAdmin);
        setWorkspaces(availableWorkspaces);
        if (!availableWorkspaces.some((workspace) => String(workspace.id) === selectedClientId)) {
          setSelectedClientId(String(availableWorkspaces[0]?.id ?? ""));
        }
      })
      .catch((loadError: unknown) => setError(loadError instanceof Error ? loadError.message : "Unable to load workspaces."));
  }, [request, selectedClientId]);

  useEffect(() => {
    // Initial profile fetch updates component state after the request completes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadProfiles().catch((loadError: unknown) => setError(loadError instanceof Error ? loadError.message : "Unable to load profiles."));
  }, [loadProfiles]);

  async function createProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    const columns: Record<string, string> = {
      transaction_date: dateColumn,
      description: descriptionColumn,
    };
    if (amountColumn) columns.amount = amountColumn;
    if (debitColumn) columns.debit = debitColumn;
    if (creditColumn) columns.credit = creditColumn;
    if (accountColumn) columns.account_name = accountColumn;
    try {
      const isEditing = editingProfileId !== null;
      const path = isEditing ? `/admin/parser-profiles/${editingProfileId}` : "/admin/parser-profiles";
      await request(path, {
        method: isEditing ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...(!isEditing ? { client_id: Number(selectedClientId) } : {}),
          name,
          configuration: {
            delimiter,
            encoding,
            header_row_number: Number(headerRow),
            skip_rows_after_header: Number(skipRows),
            date_format: dateFormat,
            decimal_separator: decimalSeparator,
            thousands_separator: thousandsSeparator || null,
            columns,
          },
        }),
      });
      setEditingProfileId(null);
      setName("");
      setDateColumn("Date");
      setDescriptionColumn("Description");
      setAmountColumn("Amount");
      setDebitColumn("");
      setCreditColumn("");
      setAccountColumn("");
      setDateFormat("%Y-%m-%d");
      setHeaderRow("1");
      setSkipRows("0");
      setDelimiter(",");
      setEncoding("utf-8-sig");
      setDecimalSeparator(".");
      setThousandsSeparator(",");
      setSuccess(isEditing ? "Parser profile updated." : "Parser profile saved.");
      await loadProfiles();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Unable to save parser profile.");
    }
  }

  async function copyProfile(profile: Profile) {
    const targetClientId = copyTargets[profile.id];
    if (!targetClientId) return;
    setError(null);
    setSuccess(null);
    try {
      await request(`/admin/parser-profiles/${profile.id}/copy`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ client_id: Number(targetClientId) }),
      });
      const target = workspaces.find((workspace) => String(workspace.id) === targetClientId);
      setCopyTargets((current) => ({ ...current, [profile.id]: "" }));
      setSuccess(`Copied "${profile.name}" to ${target?.name ?? "the destination workspace"}.`);
    } catch (copyError) {
      setError(copyError instanceof Error ? copyError.message : "Unable to copy parser profile.");
    }
  }

  async function toggleActive(profile: Profile) {
    try {
      await request(`/admin/parser-profiles/${profile.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !profile.is_active }),
      });
      await loadProfiles();
    } catch (updateError) {
      setError(updateError instanceof Error ? updateError.message : "Unable to update parser profile.");
    }
  }

  function editProfile(profile: Profile) {
    const configuration = profile.configuration;
    const columns = configuration.columns ?? {};
    setEditingProfileId(profile.id);
    setName(profile.name);
    setDateColumn(columns.transaction_date ?? "");
    setDescriptionColumn(columns.description ?? "");
    setAmountColumn(columns.amount ?? "");
    setDebitColumn(columns.debit ?? "");
    setCreditColumn(columns.credit ?? "");
    setAccountColumn(columns.account_name ?? "");
    setDateFormat(configuration.date_format ?? "%Y-%m-%d");
    setHeaderRow(String(configuration.header_row_number ?? 1));
    setSkipRows(String(configuration.skip_rows_after_header ?? 0));
    setDelimiter(configuration.delimiter ?? ",");
    setEncoding(configuration.encoding ?? "utf-8-sig");
    setDecimalSeparator(configuration.decimal_separator ?? ".");
    setThousandsSeparator(configuration.thousands_separator === null ? "" : configuration.thousands_separator ?? ",");
    setError(null);
    setSuccess(null);
  }

  function cancelEditing() {
    setEditingProfileId(null);
    setName("");
    setDateColumn("Date");
    setDescriptionColumn("Description");
    setAmountColumn("Amount");
    setDebitColumn("");
    setCreditColumn("");
    setAccountColumn("");
    setDateFormat("%Y-%m-%d");
    setHeaderRow("1");
    setSkipRows("0");
    setDelimiter(",");
    setEncoding("utf-8-sig");
    setDecimalSeparator(".");
    setThousandsSeparator(",");
    setError(null);
  }

  async function deleteProfile(profile: Profile) {
    if (!window.confirm(`Delete parser profile "${profile.name}"?`)) return;
    setError(null);
    setSuccess(null);
    try {
      await request(`/admin/parser-profiles/${profile.id}`, { method: "DELETE" });
      if (editingProfileId === profile.id) cancelEditing();
      setSuccess("Parser profile deleted.");
      await loadProfiles();
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Unable to delete parser profile.");
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">EzPath Client Portal</Link>
        <div className="actions">
          {returnTo ? <Link className="button-secondary" href={returnTo}>Back to workspace</Link> : null}
          <Link className="button-secondary" href="/">All workspaces</Link>
          <UserButton />
        </div>
      </header>
      <section className="stack">
        <div className="panel">
          <p className="eyebrow">Administrator configuration</p>
          <h1>CSV parser profiles</h1>
          <p className="muted">
            {isGlobalAdmin
              ? "Manage workspace-specific bank CSV mappings and copy profiles between workspaces."
              : "Manage bank CSV mappings for your workspace. Cross-workspace profile copying is reserved for global administrators."}
          </p>
        </div>
        {error ? <p className="error">{error}</p> : null}
        {success ? <p className="success">{success}</p> : null}
        {isGlobalAdmin ? (
          <section className="panel">
            <label className="field">
              <span>Workspace</span>
              <select
                value={selectedClientId}
                onChange={(event) => {
                  cancelEditing();
                  setSelectedClientId(event.target.value);
                }}
                required
              >
                <option value="">Select a workspace</option>
                {workspaces.map((workspace) => (
                  <option key={workspace.id} value={workspace.id}>
                    {workspace.name} ({workspace.workspace_code})
                  </option>
                ))}
              </select>
            </label>
          </section>
        ) : (
          <section className="panel">
            <p className="muted">
              Managing profiles for {workspaces.find((workspace) => String(workspace.id) === selectedClientId)?.name ?? "your workspace"}.
              Copying profiles between workspaces is restricted to global administrators.
            </p>
          </section>
        )}
        <form className="panel stack profile-editor" onSubmit={createProfile}>
          <div className="profile-editor-heading">
            <div>
              <p className="eyebrow">{editingProfileId === null ? "Create configuration" : "Update configuration"}</p>
              <h2>{editingProfileId === null ? "New parser profile" : "Edit parser profile"}</h2>
              <p className="muted">Set up how this bank’s CSV file is read and mapped into transactions.</p>
            </div>
          </div>

          <section className="profile-form-section">
            <div className="profile-section-heading">
              <h3>Profile and file format</h3>
              <p className="muted">Identify the profile and describe the CSV structure.</p>
            </div>
            <div className="profile-field-grid">
              <label className="field profile-name-field">
                <span>Profile name</span>
                <input required value={name} onChange={(event) => setName(event.target.value)} />
                <small className="muted">Suggested: td-chequing-csv-v1. Use lowercase and hyphens; avoid spaces and underscores.</small>
              </label>
              <label className="field"><span>Header row (0 if there is no header)</span><input type="number" min="0" max="100" value={headerRow} onChange={(event) => setHeaderRow(event.target.value)} /></label>
              <label className="field"><span>Rows to skip after header</span><input type="number" min="0" max="1000" value={skipRows} onChange={(event) => setSkipRows(event.target.value)} /></label>
              <label className="field"><span>Delimiter</span><input maxLength={1} required value={delimiter} onChange={(event) => setDelimiter(event.target.value)} /></label>
              <label className="field"><span>Text encoding</span><input required value={encoding} onChange={(event) => setEncoding(event.target.value)} /></label>
            </div>
          </section>

          <section className="profile-form-section">
            <div className="profile-section-heading">
              <h3>Transaction columns</h3>
              <p className="muted">Map the CSV fields the portal needs to read each transaction.</p>
            </div>
            <div className="profile-date-setting">
              <label className="field">
                <span>Preferred date format</span>
                <input required value={dateFormat} onChange={(event) => setDateFormat(event.target.value)} />
                <small className="muted">Python strptime format, such as %Y-%m-%d.</small>
              </label>
              <p className="profile-guidance">
                This format is tried first. Common formats are also detected, including YYYY-MM-DD, M/D/YYYY, Mon D YYYY, and MonDDYYYY. Slash dates default to month/day/year.
              </p>
            </div>
            <div className="profile-field-grid">
              <label className="field">
                <span>Date column</span>
                <input required value={dateColumn} onChange={(event) => setDateColumn(event.target.value)} />
                <small className="muted">Enter a CSV column name or zero-based column index.</small>
              </label>
              <label className="field">
                <span>Description column</span>
                <input required value={descriptionColumn} onChange={(event) => setDescriptionColumn(event.target.value)} />
                <small className="muted">Enter a CSV column name or zero-based column index.</small>
              </label>
              <label className="field">
                <span>Amount column <span className="field-label-hint">(or use debit and credit)</span></span>
                <input value={amountColumn} onChange={(event) => setAmountColumn(event.target.value)} />
                <small className="muted">Enter a CSV column name or zero-based column index.</small>
              </label>
              <label className="field">
                <span>Debit column</span>
                <input value={debitColumn} onChange={(event) => setDebitColumn(event.target.value)} />
                <small className="muted">Enter a CSV column name or zero-based column index.</small>
              </label>
              <label className="field">
                <span>Credit column</span>
                <input value={creditColumn} onChange={(event) => setCreditColumn(event.target.value)} />
                <small className="muted">Enter a CSV column name or zero-based column index.</small>
              </label>
              <label className="field">
                <span>Account column <span className="field-label-hint">(optional)</span></span>
                <input value={accountColumn} onChange={(event) => setAccountColumn(event.target.value)} />
                <small className="muted">Enter a CSV column name or zero-based column index.</small>
              </label>
            </div>
          </section>

          <section className="profile-form-section">
            <div className="profile-section-heading">
              <h3>Number formatting</h3>
              <p className="muted">Match the punctuation used for decimal and thousands values in the file.</p>
            </div>
            <div className="profile-field-grid profile-number-grid">
              <label className="field"><span>Decimal separator</span><input maxLength={1} required value={decimalSeparator} onChange={(event) => setDecimalSeparator(event.target.value)} /></label>
              <label className="field"><span>Thousands separator <span className="field-label-hint">(leave blank if none)</span></span><input maxLength={1} value={thousandsSeparator} onChange={(event) => setThousandsSeparator(event.target.value)} /></label>
            </div>
          </section>

          <div className="actions profile-form-actions">
            <button className="button" disabled={!selectedClientId}>{editingProfileId === null ? "Save parser profile" : "Save changes"}</button>
            {editingProfileId !== null ? <button className="button-secondary" type="button" onClick={cancelEditing}>Cancel</button> : null}
          </div>
        </form>
        <section className="panel stack">
          <div className="profile-list-heading">
            <div>
              <h2>Existing profiles</h2>
              <p className="muted">Manage the parser configurations available for transaction imports.</p>
            </div>
            <span className="profile-count">{profiles.length} {profiles.length === 1 ? "profile" : "profiles"}</span>
          </div>
          <div className="profile-list">
          {profiles.map((profile) => (
            <div className="profile-row" key={profile.id}>
              <div className="profile-row-details">
                <strong>{profile.name}</strong>
                <span className={`access-status ${profile.is_active ? "access-status-active" : "access-status-inactive"}`}>
                  {profile.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <div className="profile-row-actions">
                <button className="button-secondary" type="button" onClick={() => editProfile(profile)}>Edit</button>
                <button className="button-secondary" type="button" onClick={() => toggleActive(profile)}>{profile.is_active ? "Disable" : "Enable"}</button>
                <button className="button-secondary danger-button" type="button" onClick={() => deleteProfile(profile)}>Delete</button>
                {isGlobalAdmin ? (
                  <>
                    <select
                      aria-label={`Copy ${profile.name} to workspace`}
                      value={copyTargets[profile.id] ?? ""}
                      onChange={(event) => setCopyTargets((current) => ({ ...current, [profile.id]: event.target.value }))}
                    >
                      <option value="">Copy to workspace…</option>
                      {workspaces.filter((workspace) => String(workspace.id) !== selectedClientId).map((workspace) => (
                        <option key={workspace.id} value={workspace.id}>{workspace.name} ({workspace.workspace_code})</option>
                      ))}
                    </select>
                    <button
                      className="button-secondary"
                      type="button"
                      disabled={!copyTargets[profile.id]}
                      onClick={() => void copyProfile(profile)}
                    >
                      Copy
                    </button>
                  </>
                ) : null}
              </div>
            </div>
          ))}
          {!profiles.length ? <p className="muted profile-empty">No parser profiles yet. Create one above to get started.</p> : null}
          </div>
        </section>
      </section>
    </main>
  );
}
