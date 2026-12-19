# TEXLINK 3.0 — PROJECT AUDIT

**Role:** Principal Software Architect  
**Audit Date:** 2026-12-19  
**Mode:** Read-Only Verification (No files deleted, no production data modified, no stack replaced)  
**Test Baseline:** `20/20` automated `unittest` cases passing (`tests/`), `node --check` passing across JS modules

---

## 1. Technology Stack & Codebase Inventory

| Layer | Technology / Library | Verified Source |
|---|---|---|
| Backend Framework | FastAPI (`>=0.115.0`) on Uvicorn (`>=0.30.0`) | [requirements.txt](requirements.txt), [app/main.py](app/main.py) |
| Validation | Pydantic v2 (`>=2.0.0`) | [app/models.py](app/models.py), router schemas |
| Templating | Jinja2 (`>=3.1.0`) | [app/main.py](app/main.py), [templates/index.html](templates/index.html) |
| File Uploads | `python-multipart` (`>=0.0.5`) | [app/routers/documents.py](app/routers/documents.py) |
| Crypto / Security | Stdlib `hashlib.pbkdf2_hmac`, `hmac`, `secrets` + `cryptography>=38.0.0` (listed in requirements; unused directly in core auth) | [app/security.py](app/security.py) |
| Database | SQLite 3 (WAL mode, `PRAGMA foreign_keys = ON`) | [app/database.py](app/database.py), [app/db_schema_ext.py](app/db_schema_ext.py) |
| Frontend | Vanilla JavaScript SPA (RTL Arabic) + CSS Custom Properties + Google Fonts (`Almarai`, `IBM Plex Sans Arabic`) | [templates/index.html](templates/index.html), [static/css/texlink.css](static/css/texlink.css), `static/js/*.js` |
| Testing | Python `unittest` + `fastapi.testclient.TestClient` (`httpx>=0.23.0`) | `tests/test_*.py` |

### Codebase Metrics (Verified)
- **Python:** `38` files, `9,155` lines
- **JavaScript:** `7` files, `3,733` lines (`workspace.js` alone is `1,383` lines)
- **CSS:** `1` file, `758` lines
- **HTML:** `1` file, `30` lines
- **Docs:** `4` markdown files, `83` lines
- **HTTP Endpoints:** `149` router endpoints across `19` router files + `4` endpoints in `app/main.py` = **`153` total**

---

## 2. Module Implementation Status Matrix

Status reflects **verified code + passing test coverage** (not aspirational claims):

| Module | Router(s) | Endpoints | Frontend Module | Verified Status | Notes |
|---|---|---|---|---|---|
| Health / SPA Shell | `main.py` | 4 | `index.html` | Implemented | Uses deprecated `@app.on_event("startup")` |
| Auth & Profiles | `auth.py` | 8 | `public.js`, `workspace.js` | Implemented (Security Caveats) | Token expiry not enforced; tokens returned in JSON |
| Public Institutional Portal | `public.py` | 5 | `public.js` | Implemented | 5 business units + guest service requests + contact |
| Institutional Ops (SR/Proposals/Contracts/Tasks) | `institutional.py` | 10 | `workspace.js` | Implemented | Tested end-to-end (`test_institutional_phase2.py`) |
| Organizations, Teams & Catalog | `organizations.py` | 12 | `workspace.js` | Implemented | Invitation `expires_at` not checked |
| Secure Documents & Uploads | `documents.py` | 4 | `modules_core.js`, `modules_growth.js` | Implemented (Hardening Needed) | Local disk only; no magic-byte sniffing |
| Business Network & Profiles | `network.py` | 8 | `modules_core.js` | Implemented | Search/filter, profiles, services, collaboration inbox |
| Marketplace & Commerce | `marketplace.py` | 8 | `modules_core.js` | Implemented | Multi-item orders, `idempotency_key`, 9-stage workflow, collection |
| Procurement & RFQ | `procurement.py` | 8 | `workspace.js` | Implemented | Matching service (`services/matching.py`), compare, award→order |
| Manufacturing Network | `manufacturing.py` | 10 | `workspace.js` | Implemented | Factory profile, samples, progress, QC inspections |
| Demand Pool | `demand_pool.py` | 5 | `workspace.js` | Implemented | Group purchasing/manufacturing pools, join & lock |
| Orders & Logistics | `orders.py` | 8 | `workspace.js` | Implemented | Status, shipment tracking, reviews, disputes |
| Order Financing | `financing.py` | 14 | `modules_growth.js` | Implemented (Non-Custodial) | Tracking/coordination only; no real fund transfers |
| Digital Products & Calculators | `digital.py` | 10 | `modules_growth.js` | Implemented | Costing & fabric calculators + real-file pattern library (starts empty) |
| Affiliate Network | `affiliate.py` | 9 | `modules_ecosystem.js` | Implemented | Strict post-collection commission policy + payouts |
| Professional Community | `community.py` | 9 | `modules_ecosystem.js` | Implemented | Posts, comments, reactions, reports, admin moderation |
| Non-Custodial Finance Ledger | `finance.py` | 3 | `workspace.js` | Implemented | Reference records only |
| Notifications | `notifications.py` | 3 | `workspace.js` | Implemented | In-app DB polling only (no email/push/WS) |
| Admin (Legacy + Extended Hub) | `admin.py`, `admin_ext.py` | 15 | `workspace.js`, `modules_ecosystem.js` | Implemented (Split) | KPIs separated (`GMV`/`Revenue`/`Commission`/`Profit`), user roles, DB backup |

---

## 3. Verified Bugs, Security Findings & Technical Debt

### Critical / High Severity (Must Fix Before Production)
1. **Unchecked Token Expiration (`app/routers/auth.py`, `app/routers/organizations.py`)**
   - `email_verifications.expires_at` (`+48h`), `password_resets.expires_at` (`+2h`), and `organization_invitations.expires_at` (`+7d`) are **stored on creation but never validated** when consumed.
2. **Sensitive Tokens Returned in HTTP Response (`app/routers/auth.py:120, 218`)**
   - `POST /api/auth/signup` returns `verification_token` in JSON.
   - `POST /api/auth/password-reset/request` returns `reset_token` directly in JSON — **critical account-takeover risk** if exposed in production without gating behind an email provider / dev flag.
3. **Cookie Missing `secure=True` & Hardcoded `max_age` (`app/routers/auth.py:114, 149`)**
   - `response.set_cookie("texlink_token", token, httponly=True, samesite="lax", max_age=86400)` lacks `secure=(settings.ENV == "production")` and ignores `settings.TOKEN_EXPIRE_MINUTES`.
4. **Wildcard CORS with Credentials (`app/main.py`)**
   - `TEXLINK_ALLOWED_ORIGINS=*` combined with `allow_credentials=True` is unsafe/invalid in browsers for authenticated cross-origin requests.
5. **No Rate Limiting / Brute-Force Protection**
   - Zero rate-limiting middleware on `/api/auth/login`, `/api/auth/signup`, `/api/auth/password-reset/request`, `/api/public/service-requests`, `/api/public/contact`, `/api/documents/upload`, `/api/affiliate/track/{code}`.
6. **No JWT Revocation / Session Invalidation**
   - `POST /api/auth/logout` deletes only the cookie; bearer tokens in `localStorage` stay valid until `exp`. No refresh token or token-version revocation mechanism exists.

### Medium Severity
7. **Bearer Token in `localStorage` + `innerHTML` Sinks**
   - `static/js/api.js` stores JWT in `localStorage`. Across JS files there are `56` `innerHTML` assignments (`public.js:15`, `workspace.js:16`, `modules_core.js:8`, `modules_ecosystem.js:8`, `modules_growth.js:7`, `components.js:2`). `UI.esc()` is used consistently, but missing a single sink would expose the JWT via XSS.
8. **No CSRF Token & No Security Headers**
   - No `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, or `Strict-Transport-Security` headers.
9. **Upload Hardening Gaps (`app/routers/documents.py`)**
   - Checks extension allowlist and client-supplied `Content-Type`, but does **not** verify file magic bytes or perform malware scanning.
   - Local filesystem storage (`uploads/`) has no disk quota or orphan-file garbage collection.
10. **No Pagination on Most List Endpoints**
    - Endpoints like `/api/orders`, `/api/network/companies`, `/api/marketplace/products`, `/api/admin/users`, `/api/financing/requests` return unbounded result sets. (`audit_logs` uses fixed `LIMIT 100`, `community_posts` uses fixed `LIMIT 60`).
11. **Dual Order State Model (`orders.status` vs `orders.commercial_stage`)**
    - Preserves compatibility cleanly, but requires strict discipline so both columns stay synchronized across every update path (`orders.py` legacy `/status` endpoint does not currently update `commercial_stage`!).

### Low Severity / Code Quality & Duplication
12. **Duplicated `_gen_code(prefix)` Helper (6 occurrences)**
    - Identical helper duplicated in: `affiliate.py:50`, `digital.py:71`, `financing.py:91`, `institutional.py:19`, `marketplace.py:106`, `procurement.py:14`.
13. **Scattered Access-Control Helpers**
    - `_assert_fr_access` (`financing.py:95`), `_assert_sr_access` (`institutional.py:23`), `_assert_order_party` (`orders.py:18`) are not centralized in a shared authorization policy module.
14. **Split Admin Routers**
    - `admin.py` (`/api/admin/analytics`) and `admin_ext.py` (`/api/admin/overview`) overlap conceptually.
15. **Deprecated FastAPI Startup Hook (`app/main.py`)**
    - Uses `@app.on_event("startup")` instead of modern `lifespan` async context manager.
16. **Large Monolithic Frontend File**
    - `static/js/workspace.js` is `1,383` lines (`77.7 KB`) handling routing + 10 views.
17. **SQLite `f`-string Queries**
    - Static audit flagged `6` `execute(f"...")` calls (all use controlled internal column/table fragments or hardcoded SQL clauses, e.g., `settled_sql`, `delivered_at_sql`, not user input — verified safe, but worth replacing with explicit parameterized queries/branches for clarity).

---

## 4. Missing External Integrations & Production Configuration

| Integration / Requirement | Current State | Required for Production |
|---|---|---|
| Email / SMTP Provider | Tokens generated in DB only | SendGrid / Resend / Amazon SES / SMTP |
| Payment Gateway | Non-custodial operational tracking only | Licensed Egyptian provider (e.g., Paymob / Fawry) + legal review |
| Object Storage | Local `uploads/` directory | S3 / Cloudflare R2 / GCS + signed URLs |
| Cache / Rate Limit / Queue | None | Redis + ARQ/Celery for emails, PDFs, scheduled backups |
| Production Database | SQLite single file | PostgreSQL 15+ (managed) with Alembic migrations |
| Observability | Basic Uvicorn stdout + `audit_logs` table | Structured JSON logging, Sentry, Prometheus/OpenTelemetry |
| Containerization & CI/CD | None (no `Dockerfile`, no `.github/workflows/`) | Docker + Compose + GitHub Actions test/lint pipeline |
| Reverse Proxy / TLS | None | Nginx / Caddy / cloud ingress enforcing HTTPS |
| Real Digital Pattern Content | Library empty (honest state) | Actual DXF/PDF/AI files uploaded by content team |

---

## 5. Scalability Verdict: Commercial Marketplace Readiness

**Verdict:** **Suitable for MVP / Closed Pilot & Early B2B Operations; NOT yet production-scalable for a high-concurrency commercial marketplace.**

**Why:**
- ✅ Domain architecture is solid, modular, normalized (`56` tables, `128` FKs), RBAC-aware (`12` roles), idempotent on financial/order writes, and honest about non-custodial financing.
- ❌ **Hard scaling blockers:** SQLite single-writer locking, `98` unindexed foreign-key columns, missing pagination, no external email/payment/object storage, no rate limiting, no Redis/worker queue, no automated backup-to-offsite-storage, and auth hardening gaps listed in Section 3.

**Recommendation:** **Keep the current FastAPI + Pydantic v2 stack** (clean, fast, async-ready). Do **not** rewrite the backend framework. Focus phased upgrades on: (1) Security fixes, (2) DB indexing + Alembic + PostgreSQL migration path, (3) Shared services refactor, (4) Pagination + integrations, and (5) Frontend modularization / browser E2E testing.
