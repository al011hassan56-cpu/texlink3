# TEXLINK 3.0 — IMPLEMENTATION ROADMAP

**Date:** 2026-12-19  
**Strategy:** Incremental hardening and scaling on the existing **FastAPI + Pydantic v2** stack. No big-bang rewrite.

---

## Guiding Principles
1. Fix security defects before public launch.
2. Add database discipline (indexes, Alembic, `NUMERIC` money) before traffic scales.
3. Preserve all existing passing tests (`20/20`) and backwards-compatible APIs during refactoring.
4. Require explicit legal, accounting, and licensed-provider integrations before activating real money flows.

---

## Phase 1 — Security & Bug Hotfixes (Week 1) | Priority: **P0**

| Task | Target Files | Acceptance Criteria |
|---|---|---|
| Enforce `expires_at` on email verification, password reset & org invitations | `app/routers/auth.py`, `app/routers/organizations.py` | Expired tokens return `400`; covered by unit tests |
| Stop returning `reset_token` & `verification_token` in production JSON | `app/routers/auth.py` | Returned only when `ENV != "production"` and explicit debug flag set |
| Fix cookie `secure` flag & `max_age` | `app/routers/auth.py` | `secure=True` in production; `max_age = TOKEN_EXPIRE_MINUTES * 60` |
| Lock down CORS in production | `app/main.py`, `app/config.py` | Fail startup or reject `*` when `ENV == "production"` |
| Add rate limiting (auth, public forms, uploads, affiliate tracking) | `app/main.py`, middleware | `429 Too Many Requests` triggered on abuse tests |
| Add security headers middleware (`CSP`, `X-Frame-Options`, `X-Content-Type-Options`, `HSTS`) | `app/main.py` | Verified on HTML & API responses |
| Sync `orders.status` ↔ `orders.commercial_stage` in legacy endpoint | `app/routers/orders.py` | Single shared stage-transition service updates both columns |
| Migrate `@app.on_event("startup")` to `lifespan` | `app/main.py` | Zero FastAPI deprecation warnings |

---

## Phase 2 — Auth & Upload Hardening (Week 2) | Priority: **P1**

| Task | Target Files | Acceptance Criteria |
|---|---|---|
| Server-side JWT revocation (`token_version` column or Redis denylist) | `app/security.py`, `app/routers/auth.py` | Logout invalidates bearer token immediately |
| Cookie-first auth (remove `localStorage` JWT) + CSRF token | `static/js/api.js`, `app/security.py` | JS cannot read auth token; mutating cookie requests protected |
| Upload magic-byte verification & cleanup on entity deletion | `app/routers/documents.py` | Spoofed `.pdf`/`.png` rejected; orphan files cleaned |
| Enforce explicit `require_permission(...)` across routers | `app/routers/*.py` | Role-matrix tests verify every permission boundary |

---

## Phase 3 — Code Quality & DB Performance (Weeks 3–4) | Priority: **P1**

| Task | Target Files | Acceptance Criteria |
|---|---|---|
| Add indexes for all high-traffic FK columns (resolving 98 unindexed FKs) | `app/db_schema_ext.py` (or Alembic) | `EXPLAIN QUERY PLAN` shows index seeks on joins |
| Extract duplicated helpers (`_gen_code`, access guards, state machines) | `app/services/codes.py`, `app/services/policies.py` | Zero duplicate `_gen_code` definitions across routers |
| Add pagination (`limit`, `offset`, `total`) on all list endpoints | `network.py`, `marketplace.py`, `orders.py`, `financing.py`, `admin_ext.py`, `community.py` | Bounded responses with metadata `{items, total, limit, offset}` |
| Add `UNIQUE(org_id, sku)` on `catalog_items` & expand `notifications.category` | DB migration | Duplicate SKU inside same org rejected cleanly |
| Consolidate overlapping admin endpoints (`admin.py` + `admin_ext.py`) | `app/routers/admin*.py` | Single documented Admin API surface (legacy aliases retained) |
| Split `static/js/workspace.js` (`1,383` lines) into focused feature files | `static/js/` | Each JS module `< 400` lines; cache-busting query string on assets |

---

## Phase 4 — Production Infrastructure & PostgreSQL (Weeks 5–6) | Priority: **P1**

| Task | Deliverable | Acceptance Criteria |
|---|---|---|
| Introduce SQLAlchemy 2.0 + Alembic migrations | `alembic/`, `app/db/` | Clean upgrade/downgrade against fresh & populated DB |
| Switch production DB to PostgreSQL (`NUMERIC(14,2)`, `TIMESTAMPTZ`) | Migration script + verification | Row counts & financial totals match 100% |
| Containerize app (`Dockerfile` + `docker-compose.yml` + Nginx) | Infra files | One-command staging boot with HTTPS |
| CI/CD pipeline (GitHub Actions: tests, lint, secret scan) | `.github/workflows/ci.yml` | PRs blocked on failing tests or leaked secrets |
| Automated offsite backups + restore drill | Cron/worker + runbook | Verified point-in-time restore test passed |
| Structured logging + Sentry error tracking | Logging middleware | Request IDs traced end-to-end |

---

## Phase 5 — External Integrations & Commercial Readiness (Weeks 7–10) | Priority: **P2**

| Integration | Scope | External Dependency |
|---|---|---|
| Email / SMTP Provider | Verification, password reset, order/financing/inquiry alerts | SendGrid / Resend / SES account + DNS |
| Object Storage | Move `uploads/` to S3 / Cloudflare R2 with signed download URLs | Cloud bucket credentials |
| Redis + Background Worker | Rate limit, cache, async emails/notifications | Managed Redis |
| Licensed Payment Gateway | Online checkout, webhooks, idempotent reconciliation | Paymob / Fawry merchant approval + legal sign-off |
| Order Financing Legal Workflow | Digital contracts, KYC/KYB verification, external escrow partner | Legal counsel + accounting sign-off |
| Real Digital Pattern Catalog | Upload verified DXF/PDF/AI models with preview images | Content team |
| Browser E2E Suite | Playwright checks for RTL layout, mobile viewport & forms | CI headless runner |

---

## Immediate Next Step (Post-Audit Gate)
Do **not** start Phase 3–5 rewrites yet. Approve **Phase 1 (P0 Security & Bug Hotfixes)** first to close the token-expiry, production token-leak, cookie `secure`, CORS, and rate-limiting gaps while keeping all `20` existing tests green.
