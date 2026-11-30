"use client";

import Link from "next/link";
import { UserButton, useAuth } from "@clerk/nextjs";
import { FormEvent, useCallback, useEffect, useState } from "react";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";
type Profile = { id: number; name: string; is_active: boolean; configuration: Record<string, unknown> };

export function ParserProfilesPage() {
  const { getToken } = useAuth();
  const [profiles, setProfiles] = useState<Profile[]>([]);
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
    const response = await request("/admin/parser-profiles");
    setProfiles(await response.json());
  }, [request]);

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
      await request("/admin/parser-profiles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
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
      setName("");
      setSuccess("Parser profile saved.");
      await loadProfiles();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Unable to save parser profile.");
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

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">EzPath Client Portal</Link>
        <div className="actions"><Link className="button-secondary" href="/">Workspaces</Link><UserButton /></div>
      </header>
      <section className="stack">
        <div className="panel">
          <p className="eyebrow">Administrator configuration</p>
          <h1>CSV parser profiles</h1>
          <p className="muted">Map each bank CSV’s columns to the generic transaction parser. Profiles can be disabled without losing their import history.</p>
        </div>
        {error ? <p className="error">{error}</p> : null}
        {success ? <p className="success">{success}</p> : null}
        <form className="panel stack" onSubmit={createProfile}>
          <h2>New profile</h2>
          <div className="grid">
            <label className="field"><span>Profile name</span><input required value={name} onChange={(event) => setName(event.target.value)} /></label>
            <label className="field"><span>Header row number (0 for no header)</span><input type="number" min="0" max="100" value={headerRow} onChange={(event) => setHeaderRow(event.target.value)} /></label>
            <label className="field"><span>Rows to skip after header</span><input type="number" min="0" max="1000" value={skipRows} onChange={(event) => setSkipRows(event.target.value)} /></label>
            <label className="field"><span>Delimiter</span><input maxLength={1} required value={delimiter} onChange={(event) => setDelimiter(event.target.value)} /></label>
            <label className="field"><span>Text encoding</span><input required value={encoding} onChange={(event) => setEncoding(event.target.value)} /></label>
            <label className="field"><span>Date format (Python strptime)</span><input required value={dateFormat} onChange={(event) => setDateFormat(event.target.value)} /></label>
            <label className="field"><span>Date column</span><input required value={dateColumn} onChange={(event) => setDateColumn(event.target.value)} /></label>
            <label className="field"><span>Description column</span><input required value={descriptionColumn} onChange={(event) => setDescriptionColumn(event.target.value)} /></label>
            <label className="field"><span>Amount column (leave blank for debit/credit)</span><input value={amountColumn} onChange={(event) => setAmountColumn(event.target.value)} /></label>
            <label className="field"><span>Debit column</span><input value={debitColumn} onChange={(event) => setDebitColumn(event.target.value)} /></label>
            <label className="field"><span>Credit column</span><input value={creditColumn} onChange={(event) => setCreditColumn(event.target.value)} /></label>
            <label className="field"><span>Account column (optional)</span><input value={accountColumn} onChange={(event) => setAccountColumn(event.target.value)} /></label>
            <label className="field"><span>Decimal separator</span><input maxLength={1} required value={decimalSeparator} onChange={(event) => setDecimalSeparator(event.target.value)} /></label>
            <label className="field"><span>Thousands separator (blank if none)</span><input maxLength={1} value={thousandsSeparator} onChange={(event) => setThousandsSeparator(event.target.value)} /></label>
          </div>
          <p className="muted">Map columns by header name, or use a zero-based column index when the CSV has no header.</p>
          <button className="button">Save parser profile</button>
        </form>
        <section className="panel stack">
          <h2>Existing profiles</h2>
          {profiles.map((profile) => (
            <div className="actions" key={profile.id}>
              <strong>{profile.name}</strong><span className="muted">{profile.is_active ? "Active" : "Inactive"}</span>
              <button className="button-secondary" onClick={() => toggleActive(profile)}>{profile.is_active ? "Disable" : "Enable"}</button>
            </div>
          ))}
          {!profiles.length ? <p className="muted">No parser profiles yet.</p> : null}
        </section>
      </section>
    </main>
  );
}
