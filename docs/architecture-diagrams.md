# Conceptual Architecture

These diagrams describe the selected first-release design: Next.js on Vercel, FastAPI on Render, Neon PostgreSQL, and Clerk authentication. All client-owned records are scoped to a client workspace and authorization is enforced server-side.

## 1. Component and trust-boundary view

```mermaid
flowchart LR
    Admin[Administrator browser]
    Client[Client browser]
    Web[Web application]
    IdP[Identity provider]
    API[Application API]
    AuthZ[Authentication and authorization<br/>role + client membership]
    Import[In-memory CSV parser and validation]
    Classification[Transaction and category service]
    Reporting[Progress / reporting service]
    DB[(Relational data store<br/>tenant-scoped records)]
    Audit[(Audit events)]

    Admin -->|HTTPS| Web
    Client -->|HTTPS| Web
    Web -->|Sign in / session| IdP
    Web -->|HTTPS requests| API
    API --> AuthZ
    AuthZ -->|authorized request context| Import
    AuthZ -->|authorized request context| Classification
    AuthZ -->|authorized request context| Reporting
    Import -->|validated rows + client_id| DB
    Classification -->|scoped reads and writes| DB
    Reporting -->|scoped aggregates| DB
    Import -->|normalized preview rows with expiry| DB
    API -->|security and business events| Audit
```

**Boundary rule:** The browser may request a client workspace, but the API must verify that the authenticated user is authorized for it. Never trust a client identifier supplied by the browser as proof of access.

## 2. Upload and classification workflow

```mermaid
sequenceDiagram
    actor Admin
    actor Client
    participant Web as Web application
    participant API as Application API
    participant Auth as Identity / authorization
    participant Import as Import service
    participant DB as Tenant-scoped database
    participant Audit as Audit log

    Admin->>Web: Select client and CSV
    Web->>API: Request preview for selected client
    API->>Auth: Verify admin role and client access
    Auth-->>API: Authorized client context
    API->>Import: Validate, map, normalize, detect duplicates
    Import-->>API: Preview, row errors, duplicate counts
    API-->>Web: Preview without committing rows
    Admin->>Web: Confirm import
    Web->>API: Confirm preview / create batch
    API->>Auth: Re-check admin authorization
    API->>Import: Commit accepted rows for client
    Import->>DB: Store batch and transactions with client_id
    Import->>Audit: Record uploader, client, batch, counts
    API-->>Web: Import result and review status

    Client->>Web: Sign in and open transaction list
    Web->>API: Fetch transactions
    API->>Auth: Verify client identity and membership
    Auth-->>API: Authorized client context
    API->>DB: Query only authorized client's rows
    DB-->>API: Filtered transaction page
    API-->>Web: Transactions and progress
    Client->>Web: Assign or update category
    Web->>API: Save classification
    API->>Auth: Re-check client membership
    API->>DB: Update only transaction in authorized client
    API->>Audit: Record actor, transaction, old/new classification
    API-->>Web: Saved result
```

## 3. Logical data model and tenant ownership

```mermaid
erDiagram
    CLIENT ||--o{ MEMBERSHIP : has
    USER ||--o{ MEMBERSHIP : assigned
    CLIENT ||--o{ IMPORT_BATCH : owns
    USER ||--o{ IMPORT_BATCH : uploads
    CLIENT ||--o{ CATEGORY : defines
    CLIENT ||--o{ TRANSACTION : owns
    IMPORT_BATCH ||--o{ TRANSACTION : imports
    CATEGORY ||--o{ TRANSACTION : classifies
    USER ||--o{ CLASSIFICATION_EVENT : performs
    TRANSACTION ||--o{ CLASSIFICATION_EVENT : records
    CLIENT ||--o{ CLASSIFICATION_EVENT : scopes

    CLIENT {
        int id PK
        string display_name
        string status
    }
    USER {
        int id PK
        string identity_provider_subject UK
        string role
        boolean is_active
    }
    MEMBERSHIP {
        int user_id PK, FK
        int client_id PK, FK
        datetime created_at
    }
    IMPORT_BATCH {
        int id PK
        int client_id FK
        int uploaded_by FK
        int accepted_count
        datetime created_at
    }
    IMPORT_DRAFT {
        int id PK
        int client_id FK
        int parser_profile_id FK
        datetime expires_at
        datetime committed_at
    }
    CATEGORY_TEMPLATE {
        int id PK
        string name
        boolean is_active
    }
    CATEGORY {
        int id PK
        int client_id FK
        string name
    }
    TRANSACTION {
        int id PK
        int client_id FK
        int import_batch_id FK
        int category_id FK
        date transaction_date
        string description
        decimal amount
        string account_name
        boolean tax_included
    }
    CLASSIFICATION_EVENT {
        int id PK
        int client_id FK
        int transaction_id FK
        int actor_user_id FK
        int old_category_id FK
        int new_category_id FK
        datetime created_at
    }
    TRANSACTION_NOTE {
        int id PK
        int transaction_id FK
        int author_user_id FK
        string body
        datetime created_at
    }
```

All client-owned records (including batches, categories, transactions, and classification/audit events) carry a client scope. Enforce consistency between a transaction's client and its referenced batch/category in the service and, where practical, database constraints. Admin/global records should be explicitly distinguished from client-owned records.

## Security and data-isolation requirements

- **Authentication:** Clerk provides identity; the API verifies session tokens and separately enforces application roles and memberships.
- **Authorization:** Use explicit roles and client memberships. Check permissions on every API operation, including batch IDs, transaction IDs, exports, counts, and reports.
- **Tenant isolation:** Include the client scope in data access, use database constraints or row-level security as defense in depth where supported, and add tests proving that one client cannot read or modify another client's data.
- **Encryption:** Use TLS in transit and the hosting provider's encryption at rest for the database and backups.
- **Upload safety:** Restrict file size/type, validate content rather than trusting filenames, parse in memory, and keep only normalized preview rows temporarily in the database. Original-file retention is managed outside the application; there is no file/object-storage component.
- **Invitation safety:** Use expiring, single-use setup tokens; do not email reusable passwords. Do not write tokens to logs.
- **Auditability:** Record administrative access, account changes, import lifecycle, and transaction-category changes. Keep audit data protected and avoid copying full transaction descriptions or other unnecessary sensitive data into logs.

## Selected boundaries and deferred decisions

- Selected stack: Next.js, FastAPI, Neon PostgreSQL, Render, Vercel, and Clerk.
- Tenant separation uses workspace-scoped records and server-side authorization in a shared database.
- Original-file retention remains outside the application. Completed records have a seven-year retention target; automated deletion is not yet implemented.
- Advanced reporting, category suggestions, bulk assignment, and transaction splitting remain deferred.
