# Client Transaction-Categorization Portal

## Purpose

An administrator prepares transaction data for each client. The client signs in to a private workspace, reviews transactions, and assigns categories. The administrator can track completion and manage client access. The initial product should make this workflow safe and easy; detailed personal-finance analytics can follow after the classification workflow is proven.

**Working assumption:** You sign in with your own administrator account, select the target client workspace, and upload transactions on the client's behalf. The client then signs in with a separate account. Avoid sharing or using the client's credentials for administration.

## Recommended roles

| Role | Main responsibilities |
| --- | --- |
| Administrator | Create and manage client workspaces; invite or deactivate client users; upload and review transaction batches; manage category sets and import status; monitor classification progress. |
| Client | View only transactions in their own workspace; assign or correct categories; filter/search transactions; see their own completion progress. |

Use explicit permissions rather than relying on hidden UI controls. An administrator's access to client data should be deliberate and auditable. A client must never be able to select another client's workspace by changing a URL or request parameter.

## MVP feature list

### 1. Identity and account administration

- Secure sign-in and sign-out, session expiration, password reset, and account status management.
- Admin-only client workspace creation and client-user invitations through Clerk.
- Role-based access for administrators and clients.
- Associate each client user with an explicit client workspace; support more than one user per client without changing the data model.
- Prefer a short-lived, single-use invitation/setup link over sending a reusable password. Require account setup before first use.
- Admin ability to resend an invitation, revoke access, and deactivate an account.

### 2. Client-isolated workspaces

- A client's transaction list, categories, imports, and progress belong to that client workspace.
- Enforce tenant scope in the server/API and data layer on every read and write, not just in frontend navigation.
- Default to deny when the user has no matching role or client membership.
- Prevent cross-client access through guessed IDs, search, exports, batch actions, and analytics.
- Keep any platform-wide category templates separate from client-specific categories and transaction data.

### 3. Administrator transaction intake

- Select the destination client before uploading.
- Support CSV upload initially, with administrator-configured generic parser profiles and column mappings.
- Validate file type, size, encoding, headers, dates, and amounts; show understandable row-level errors.
- Preview normalized transactions and counts (valid, invalid, likely duplicates, uncategorized) before committing.
- Confirm import explicitly; record an import batch, its owner, client, timestamp, and result.
- Make repeat uploads safe through duplicate detection/idempotency and provide a clear review path for suspected duplicates.
- Show batch status and allow the administrator to inspect rejected rows without silently dropping data.
- Parse uploads in memory; keep normalized preview rows temporarily in the database, not uploaded files. Original-file retention is managed outside the application.

### 4. Client transaction categorization

- Transaction table with date, description, amount, category, notes, and an editable tax-included flag; show the account name with the description.
- Search by description and filter by date range, account, category, and status (uncategorized / categorized).
- Sort and paginate so large imports remain usable.
- Quick category assignment and correction; clearly indicate which transactions still need review.
- Save changes with clear success/error feedback; retain who changed a classification and when.
- Show a progress summary, such as total, categorized, and remaining transactions.
- Responsive, accessible controls for desktop and mobile, including keyboard-friendly category selection.

### 5. Categories and suggestions

- A clear, configurable category list available to the client during classification.
- Define whether category choices are shared templates, client-specific, or both. Recommended starting point: shared templates copied/customized per client.
- Category suggestions are not part of the initial implementation.
- Do not silently overwrite a client's explicit classification when rules or imported data change.

### 6. Administrator oversight and auditability

- Client list showing account status, latest import, and classification progress.
- Import-batch history with counts and error status.
- Audit events for account lifecycle, uploads, data changes, and category decisions.
- Admin support actions should be attributable to the acting administrator.

### 7. Data protection and operational safeguards

- Use TLS in transit and hosting-provider encryption at rest for the database and backups. The application does not use file/object storage.
- Require HTTPS/TLS for browser-to-service and service-to-service traffic.
- Keep credentials, session secrets, and encryption keys out of source code and logs.
- Apply least privilege to application identities and storage access.
- Avoid logging transaction descriptions, amounts, passwords, invitation tokens, or uploaded row contents.
- Define backup, recovery, retention, deletion, and incident-response expectations before production use.
- Test tenant isolation at the API/service/data-access boundaries, including negative tests across two clients.

### 8. Export option for the admin

- Admin should have a way to export the table as a csv to import in another software.
- It should only export selected transaction to avoid exporting entire table.
- Audit and logs should be maintained for this export as well.

## Later enhancements

Consider these after the core upload-and-classify workflow is working:

- Dashboard and reports: spending/income summaries, category and account breakdowns, and monthly/yearly trends.
- Bulk assignment and reusable client-specific categorization rules, with suggestions that remain reviewable.
- More bank/export formats, saved import mappings, and richer import reconciliation.
- Client questions, administrator comments beyond transaction notes, or a lightweight review queue.
- Related-transaction grouping, splits, transfers, or reimbursement tracking where clients need them.
- Client exports and reporting downloads, with explicit authorization and audit logging.
- Optional MFA, additional administrator roles, and stronger identity-provider integration.

## Suggested first-release boundary

Focus the first release on administrator provisioning, secure invitations, isolated client workspaces, safe CSV preview/import, and a client-facing transaction table with reliable category assignment, progress tracking, shared notes, and selected-transaction administrator export. Keep full personal-finance analytics and advanced transaction relationships as later decisions unless they are essential to the first client workflow.

## Confirmed product decisions

1. Is each client workspace for one individual, a household, or an organization, and can it have multiple client users? A workspace can be for a household or an organization and can have multiple client users.
2. Is the working assumption correct that the administrator uploads transactions on behalf of the client, or should clients also be able to upload files? For now, only admin can upload not the client.
3. Should clients see account names and balances, or only transaction rows and amounts? Yes for account names but not the balance.
4. Which category taxonomy should apply: shared defaults, client-defined categories, or both? Both.
5. Does classification need a separate administrator approval step, or is a client's saved category final? Client's saved category can be considered final.
6. Are reports, exports, notes, splits, and reimbursement tracking needed in the first release? Export and notes are needed nothing else.
7. What retention/deletion period applies to original files and completed client records? Let's keep it for 7 years for now.
8. Which hosting environment, jurisdiction, and identity-provider requirements should guide a future architecture/implementation plan? The tech stack is going to be Neon for backend, Render for backend and Vercel for front end.

## Implementation baseline

The initial implementation uses Next.js, FastAPI, Neon PostgreSQL, Render, Vercel, and Clerk. Workspaces can represent households or organizations and may have multiple client users. Clients see account names but not balances; saved classifications are final; notes are shared with administrators; category templates are copied into new workspaces; selected-row export is admin-only. Normalized import previews expire after 24 hours. Completed-record retention is targeted at seven years, but automated seven-year deletion is not implemented.
