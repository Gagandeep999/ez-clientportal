# EzPath ClientPortal

ClientPortal gives each household or organization a private workspace to review and categorize transactions prepared by an administrator.

## Project layout

- `backend/`: FastAPI API, SQLAlchemy data models, and Alembic migrations.
- `frontend/`: Next.js application for administrators and clients.
- `docs/`: product proposal and conceptual architecture.

The app uses Neon PostgreSQL, Render for the API, Vercel for the frontend, and Clerk for identity. The application database remains the authority for administrator roles and client-workspace memberships.

## Local setup

1. Copy `backend/.env.example` to `backend/.env` and set the Clerk issuer, JWKS URL, and secret key. Keep secrets out of source control.
2. From `backend/`, create a Python 3.11+ environment and install the project with `pip install -e ".[dev]"`.
3. Apply migrations with `alembic upgrade head`.
4. Configure Clerk and the frontend API URL using `frontend/.env.example`.
5. From `frontend/`, run `npm install` and `npm run dev`.
6. Bootstrap the first administrator with `CLERK_ADMIN_USER_ID` and `ADMIN_EMAIL` set, then run `python scripts/bootstrap_admin.py` from `backend/`.

The backend uses SQLite by default for local development. Set `DATABASE_URL` to the Neon PostgreSQL connection string for deployed environments. The API validates Clerk session tokens and separately checks provisioned user roles and workspace memberships on every protected request.

## Import behavior

CSV uploads are parsed in memory and are not saved as files. The normalized preview is held temporarily in the database for up to 24 hours so the administrator can review and confirm it. Expired previews are inaccessible and can be removed with `python scripts/cleanup_import_drafts.py`; run that command as a scheduled Render job in production. Invalid rows are reported and not imported. Likely duplicates are flagged for an explicit include-or-skip decision; the importer never silently discards them.

Parser profiles are configured by administrators in the app. Shared category templates are copied when a workspace is created; future template changes do not overwrite existing workspaces. Workspace users can add, rename, and delete their categories from Settings; categories with transaction history cannot be deleted. Transaction notes are visible to both client users and administrators. Administrators can export explicitly selected transactions only.

Global administrators can use the central Workspace Access page to review memberships and invitations, and promote or demote an existing member within a specific workspace. Role controls become available after an invitation is accepted and a membership exists.

Global administrators can create and delete workspaces, manage global access, and copy parser profiles across workspaces. They can invite a user as either a workspace member or a workspace administrator. Workspace administrators see a Workspace Access button on their workspace card and can manage imports, parser profiles, invitations, members, and transactions only in that workspace; they cannot create or delete workspaces, use the central access page, or copy profiles across workspaces. Removing a member revokes access to that workspace without deleting the user's account. A workspace must retain at least one active workspace administrator. Workspace-admin status does not change the user's global account role.

Each workspace receives a unique three-character code for identification. Parser profiles belong to one workspace; administrators can copy a profile to another workspace, where it can be changed independently. Deleting a workspace permanently removes its transactions, imports, categories, parser profiles, memberships, and invitations. Parser profiles can be deleted when unused, but profiles referenced by import history or drafts must be disabled instead.

Clients and administrators can search and filter transactions by date range, account, category, and classification status, sort results, and page through large imports. Workspace progress counts are calculated across all transactions, independent of the current table filters. Each transaction also has an editable tax-included flag.

## Data retention and production setup

The current product decision is a seven-year retention target for completed records. Original-file retention is managed outside this application; uploads and file/object storage are not retained by ClientPortal. Configure production secrets, database access, backups, identity-provider settings, and deployment environments separately before onboarding real clients.
