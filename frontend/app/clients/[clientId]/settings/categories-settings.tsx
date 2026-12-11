"use client";

import Link from "next/link";
import { UserButton, useAuth, useUser } from "@clerk/nextjs";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { WorkspaceAdminSettings } from "./workspace-admin-settings";
import { WorkspaceNav } from "../workspace-nav";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";
type Category = { id: number; name: string };
type AutoCategoryRule = {
  id: number;
  pattern: string;
  category_id: number;
  category_name: string;
  priority: number;
};

export function CategorySettingsPage() {
  const { clientId } = useParams<{ clientId: string }>();
  const { getToken } = useAuth();
  const { user } = useUser();
  const [categories, setCategories] = useState<Category[]>([]);
  const [autoCategoryRules, setAutoCategoryRules] = useState<AutoCategoryRule[]>([]);
  const [name, setName] = useState("");
  const [editingCategoryId, setEditingCategoryId] = useState<number | null>(null);
  const [pattern, setPattern] = useState("");
  const [ruleCategoryId, setRuleCategoryId] = useState("");
  const [editingRuleId, setEditingRuleId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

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

  const loadCategories = useCallback(async () => {
    const response = await request(`/clients/${clientId}/categories`);
    setCategories(await response.json());
  }, [clientId, request]);

  const loadAutoCategoryRules = useCallback(async () => {
    const response = await request(`/clients/${clientId}/auto-category-rules`);
    setAutoCategoryRules(await response.json());
  }, [clientId, request]);

  useEffect(() => {
    // Load workspace settings after the requests complete.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    Promise.all([loadCategories(), loadAutoCategoryRules()]).catch((loadError: unknown) => {
      setError(loadError instanceof Error ? loadError.message : "Unable to load workspace settings.");
    });
  }, [loadAutoCategoryRules, loadCategories]);

  async function saveCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    setBusy(true);
    const isEditing = editingCategoryId !== null;
    try {
      await request(
        isEditing
          ? `/clients/${clientId}/categories/${editingCategoryId}`
          : `/clients/${clientId}/categories`,
        {
          method: isEditing ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name }),
        },
      );
      setName("");
      setEditingCategoryId(null);
      setSuccess(isEditing ? "Category updated." : "Category added.");
      await loadCategories();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Unable to save category.");
    } finally {
      setBusy(false);
    }
  }

  function editCategory(category: Category) {
    setEditingCategoryId(category.id);
    setName(category.name);
    setError(null);
    setSuccess(null);
  }

  function cancelEditing() {
    setEditingCategoryId(null);
    setName("");
    setError(null);
  }

  async function deleteCategory(category: Category) {
    if (!window.confirm(`Delete "${category.name}" from this workspace?`)) return;
    setError(null);
    setSuccess(null);
    setBusy(true);
    try {
      await request(`/clients/${clientId}/categories/${category.id}`, { method: "DELETE" });
      setSuccess("Category deleted.");
      await loadCategories();
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Unable to delete category.");
    } finally {
      setBusy(false);
    }
  }

  async function saveAutoCategoryRule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    setBusy(true);
    const isEditing = editingRuleId !== null;
    try {
      await request(
        isEditing
          ? `/clients/${clientId}/auto-category-rules/${editingRuleId}`
          : `/clients/${clientId}/auto-category-rules`,
        {
          method: isEditing ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pattern, category_id: Number(ruleCategoryId) }),
        },
      );
      setPattern("");
      setRuleCategoryId("");
      setEditingRuleId(null);
      setSuccess(isEditing ? "Auto-categorization rule updated." : "Auto-categorization rule added.");
      await loadAutoCategoryRules();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Unable to save auto-categorization rule.");
    } finally {
      setBusy(false);
    }
  }

  function editAutoCategoryRule(rule: AutoCategoryRule) {
    setEditingRuleId(rule.id);
    setPattern(rule.pattern);
    setRuleCategoryId(String(rule.category_id));
    setError(null);
    setSuccess(null);
  }

  function cancelEditingRule() {
    setEditingRuleId(null);
    setPattern("");
    setRuleCategoryId("");
    setError(null);
  }

  async function deleteAutoCategoryRule(rule: AutoCategoryRule) {
    if (!window.confirm(`Delete the rule "${rule.pattern}"?`)) return;
    setError(null);
    setSuccess(null);
    setBusy(true);
    try {
      await request(`/clients/${clientId}/auto-category-rules/${rule.id}`, { method: "DELETE" });
      setSuccess("Auto-categorization rule deleted.");
      await loadAutoCategoryRules();
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Unable to delete auto-categorization rule.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar workspace-topbar">
        <Link className="brand" href="/">EzPath Client Portal</Link>
        <WorkspaceNav clientId={clientId} active="settings" />
        <div className="actions">
          <Link className="button-secondary" href="/">All workspaces</Link>
          <span className="muted">{user?.primaryEmailAddress?.emailAddress}</span>
          <UserButton />
        </div>
      </header>
      <section className="stack workspace-settings-sections">
        <WorkspaceAdminSettings clientId={clientId} />
        <details className="panel stack settings-section">
          <summary className="settings-section-heading">
            <h1>Auto-categorization</h1>
          </summary>
          <div className="settings-section-content stack">
            <p className="muted">
              Match imported transaction descriptions against this workspace&apos;s case-insensitive regular-expression rules.
              The first matching rule wins; new rules are added after existing rules.
            </p>
            {error ? <p className="error">{error}</p> : null}
            {success ? <p className="success">{success}</p> : null}
            <form className="inline-form category-form" onSubmit={saveAutoCategoryRule}>
              <label className="field">
                <span>Pattern</span>
                <input
                  value={pattern}
                  onChange={(event) => setPattern(event.target.value)}
                  maxLength={255}
                  placeholder="e.g. COFFEE SHOP"
                  required
                />
              </label>
              <label className="field">
                <span>Category</span>
                <select
                  value={ruleCategoryId}
                  onChange={(event) => setRuleCategoryId(event.target.value)}
                  required
                >
                  <option value="">Select a category</option>
                  {categories.map((category) => (
                    <option key={category.id} value={category.id}>{category.name}</option>
                  ))}
                </select>
              </label>
              <button className="button" disabled={busy || !categories.length}>
                {busy ? "Saving…" : editingRuleId === null ? "Add rule" : "Save changes"}
              </button>
              {editingRuleId !== null ? (
                <button className="button-secondary" type="button" onClick={cancelEditingRule} disabled={busy}>Cancel</button>
              ) : null}
            </form>
            <ul className="category-list">
              {autoCategoryRules.map((rule, index) => (
                <li className="category-row" key={rule.id}>
                  <span><strong>{index + 1}.</strong> <code>{rule.pattern}</code> → {rule.category_name}</span>
                  <div className="actions">
                    <button className="button-secondary" type="button" onClick={() => editAutoCategoryRule(rule)} disabled={busy}>Edit</button>
                    <button className="button-secondary danger-button" type="button" onClick={() => deleteAutoCategoryRule(rule)} disabled={busy}>Delete</button>
                  </div>
                </li>
              ))}
              {!autoCategoryRules.length ? <li className="muted">No auto-categorization rules are available.</li> : null}
            </ul>
          </div>
        </details>
        <details className="panel stack settings-section">
          <summary className="settings-section-heading">
            <h1>Categories</h1>
          </summary>
          <div className="settings-section-content stack">
            <p className="muted">Manage the categories available in this workspace. Changes do not affect other clients.</p>
            {error ? <p className="error">{error}</p> : null}
            {success ? <p className="success">{success}</p> : null}
            <form className="inline-form category-form" onSubmit={saveCategory}>
              <label className="field">
                <span>{editingCategoryId === null ? "Add category" : "Edit category"}</span>
                <input
                  autoFocus={editingCategoryId !== null}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  maxLength={100}
                  required
                />
              </label>
              <button className="button" disabled={busy}>
                {busy ? "Saving…" : editingCategoryId === null ? "Add category" : "Save changes"}
              </button>
              {editingCategoryId !== null ? (
                <button className="button-secondary" type="button" onClick={cancelEditing} disabled={busy}>Cancel</button>
              ) : null}
            </form>
            <ul className="category-list">
              {categories.map((category) => (
                <li className="category-row" key={category.id}>
                  <span>{category.name}</span>
                  <div className="actions">
                    <button
                      className="button-secondary"
                      type="button"
                      onClick={() => editCategory(category)}
                      disabled={busy}
                    >
                      Edit
                    </button>
                    <button
                      className="button-secondary danger-button"
                      type="button"
                      onClick={() => deleteCategory(category)}
                      disabled={busy}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
              {!categories.length ? <li className="muted">No categories are available.</li> : null}
            </ul>
          </div>
        </details>
      </section>
    </main>
  );
}
