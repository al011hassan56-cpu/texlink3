# TEXLINK 3.0 — SYSTEM ARCHITECTURE

**Date:** 2026-12-19  
**Purpose:** Document the **verified current architecture** and the **target scalable architecture** without claiming unbuilt components already exist.

---

## 1. Current Architecture (As-Is — Verified)

TEXLINK 3.0 is a **single-process modular monolith**: FastAPI serves both the Jinja2 SPA shell (`/`, `/app/*`), static assets (`/static/*`), and `149` REST API endpoints (`/api/*`) backed by a single SQLite file (`texlink.db`) and local disk uploads (`uploads/`).

```mermaid
flowchart TD
    Browser["Browser (RTL Arabic SPA - Vanilla JS)"]
    subgraph App["FastAPI Single Process (run.py / app/main.py)"]
        Static["StaticFiles (/static) + Jinja2 (templates/index.html)"]
        MW["CORSMiddleware (origins from .env)"]
        Sec["Security Layer (app/security.py: PBKDF2 + HS256 JWT)"]
        Routers["19 Domain Routers (/api/*)"]
        Services["Shared Services (audit.py, matching.py)"]
    end
    DB["SQLite 3 WAL (texlink.db - 56 tables)"]
    FS["Local Disk (uploads/ & backups/)"]

    Browser --> Static
    Browser --> MW --> Routers
    Routers --> Sec
    Routers --> Services
    Routers --> DB
    Services --> DB
    Routers --> FS
```

### Layer Breakdown
1. **Configuration Layer (`app/config.py`)**
   - Zero-dependency `.env` loader (runs before `Settings` class evaluates).
   - Centralizes DB path, secret key, token TTL, fee rates, CORS origins, upload dir/limit, backup dir.
2. **Database Layer (`app/database.py`, `app/db_schema_ext.py`)**
   - Raw `sqlite3` context manager (`get_db()`) with per-request connect/commit/rollback/close, `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`.
   - Schema initialized and migrated idempotently on startup (`init_db()` -> `_safe_migrate()` -> `apply_extended_migrations()`).
3. **Security & RBAC Layer (`app/security.py`)**
   - Password hashing: `PBKDF2-HMAC-SHA256` (`120,000` iterations, random 16-byte salt, constant-time compare).
   - Auth tokens: custom HMAC-SHA256 JWT-compatible token accepted via `Authorization: Bearer` header or `texlink_token` HttpOnly cookie.
   - Multi-tenant isolation (`RLS` enforced in Python): `assert_org_role()`, `_assert_order_party()`, `_assert_sr_access()`, `_assert_fr_access()`.
   - `12` system roles mapped to `18` permission codes (`roles`, `permissions`, `role_permissions`).
4. **Domain Router Layer (`app/routers/*.py`)**
   - Core Identity & Tenancy: `auth.py`, `organizations.py`, `notifications.py`, `documents.py`
   - Public & Institutional: `public.py`, `institutional.py`
   - Network & Commerce: `network.py`, `marketplace.py`, `procurement.py`, `demand_pool.py`, `orders.py`, `finance.py`
   - Operations & Strategy: `manufacturing.py`, `financing.py`
   - Digital & Ecosystem: `digital.py`, `affiliate.py`, `community.py`
   - Governance: `admin.py`, `admin_ext.py`
5. **Frontend Architecture (`templates/index.html`, `static/`)**
   - Hash/state-driven SPA without a build tool:
     - `api.js`: fetch wrapper (`get`, `post`, `put`, `del`, `upload`)
     - `components.js`: XSS escaping (`UI.esc`), money formatting (`EGP`), status badges, modals, toasts, bar charts
     - `public.js`: 10-page institutional public website
     - `workspace.js`: role-aware sidebar shell + legacy/core tabs (1,383 lines)
     - `modules_core.js`: Business Network, Profiles, Inquiries, Marketplace, Orders
     - `modules_growth.js`: Order Financing, Financier Dashboard, Costing & Fabric Calculators, Patterns Library
     - `modules_ecosystem.js`: Affiliate Network, Community, Master Admin Hub

---

## 2. Core Business Data Flows

### A. Commerce & Affiliate Commission Flow
```mermaid
flowchart LR
    P["Marketplace Product"] --> O["POST /api/marketplace/orders (idempotent)"]
    O --> OI["order_items + order_events + financial_records"]
    O -->|affiliate_code| COM["commissions (pending_collection)"]
    O --> ST["9-Stage Lifecycle: new -> ... -> delivered"]
    ST --> COL["POST /orders/{id}/collect"]
    COL -->|fully collected| EL["commissions (eligible -> approved -> paid)"]
```

### B. Order Financing Flow (Non-Custodial Operational Tracking)
```mermaid
flowchart LR
    OR["Purchase Order (optional link)"] --> FR["financing_requests (draft/submitted)"]
    FR --> REV["Admin Review (under_review -> approved)"]
    REV --> OPP["Financier Opportunities Board"]
    OPP --> INT["financing_interests"]
    INT -->|admin accept| FND["funded -> in_execution -> delivered"]
    FND --> STL["settlements (gross profit, fee, shares)"]
```

### C. Digital Patterns Access Control Flow
```mermaid
flowchart LR
    UP["Admin Upload (/api/documents/upload)"] --> PF["pattern_files (private)"]
    USR["User Request Access"] --> DP["digital_purchases (pending_approval)"]
    DP -->|admin grant| DL["Authorized Download (/api/documents/{id}/download)"]
```

---

## 3. Architectural Strengths & Weaknesses

### Strengths
- Clear domain separation across 19 routers with predictable REST prefixes.
- Strict idempotency keys on commercial orders, financing requests, financing transactions, settlements, and affiliate payouts.
- Explicit financial metric separation (`GMV` ≠ `Revenue` ≠ `Commission` ≠ `Profit`).
- Honest operational boundaries for Order Financing (no fake transfers/guarantees) and Digital Patterns (no fake file counts).
- Secure upload storage path outside `static/` with UUID filenames and path-traversal guard.

### Weaknesses (Scale & Maintainability)
- No service layer for business logic (routers execute SQL directly, causing duplicated helpers like `_gen_code` and mixed HTTP/DB concerns).
- No background worker queue (notifications/emails/backups execute synchronously on request threads).
- No horizontal scaling capability while backed by local SQLite and local `uploads/` directory.
- No unified state machine enforcing valid forward transitions across `orders.status` and `orders.commercial_stage`.

---

## 4. Target Production Architecture (Recommended Evolution)

Keep **FastAPI + Pydantic v2** and evolve incrementally (no rewrite):

```mermaid
flowchart TD
    CF["CDN / Reverse Proxy (HTTPS + Security Headers + Rate Limit)"]
    FE["Frontend (Modular ES Modules or Vite/React-optional) + CSP"]
    API["Stateless FastAPI Containers (Gunicorn + Uvicorn workers)"]
    SVC["Domain Services + Centralized Policies & State Machines"]
    PG["PostgreSQL 15+ (Pooled via SQLAlchemy 2 + Alembic)"]
    RD["Redis (Rate Limit, Sessions/Revocation, Cache, Job Broker)"]
    WK["Async Workers (Email/SMTP, PDF Reports, Scheduled Backups)"]
    S3["S3-Compatible Object Storage (Signed URLs)"]
    OBS["Observability (Structured Logs, Sentry, Metrics)"]

    CF --> FE
    CF --> API
    API --> SVC
    SVC --> PG
    SVC --> RD
    RD --> WK
    WK --> PG
    SVC --> S3
    API --> OBS
    WK --> OBS
```
