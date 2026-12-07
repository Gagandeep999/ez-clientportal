"use client";

import Link from "next/link";
import { UserButton, useAuth, useUser } from "@clerk/nextjs";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { WorkspaceAdminSettings } from "./workspace-admin-settings";
import { WorkspaceNav } from "../workspace-nav";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";
type Category = { id: number; name: string };

export function CategorySettingsPage() {
  const { clientId } = useParams<{ clientId: string }>();
  const { getToken } = useAuth();
  const { user } = useUser();
  const [categories, setCategories] = useState<Category[]>([]);
  const [name, setName] = useState("");
  const [editingCategoryId, setEditingCategoryId] = useState<number | null>(null);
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

  useEffect(() => {
    // Load the workspace category list after the request completes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadCategories().catch((loadError: unknown) => {
      setError(loadError instanceof Error ? loadError.message : "Unable to load categories.");
    });
  }, [loadCategories]);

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
