# TEXLINK 3.0 — API ARCHITECTURE

**Date:** 2026-12-19  
**Protocol:** REST over HTTPS (JSON + `multipart/form-data` for file uploads)  
**Framework:** FastAPI (`>=0.115.0`) + Pydantic v2  
**Status:** Unified specification mapping all existing `153` endpoints + target hardening standards.

---

## 1. Base URL, Versioning & Conventions

- **Current Base Prefix:** `/api/*` (unversioned; preserved for frontend/test backwards compatibility).
- **Target Versioning Strategy:** Keep `/api/*` as v1 alias during transition; introduce `/api/v1/*` router mounting once external/mobile clients integrate. Breaking changes require `/api/v2/*`.
- **Naming Conventions:**
  - Plural nouns for collections (`/orders`, `/products`, `/companies`, `/requests`).
  - `kebab-case` for multi-word segments (`/demand-pools`, `/service-requests`, `/audit-logs`, `/request-access`).
  - `snake_case` for JSON request/response fields and query parameters.
  - ISO 8601 UTC timestamps (`YYYY-MM-DDTHH:MM:SSZ` target; current SQLite returns `YYYY-MM-DD HH:MM:SS`).
  - Monetary values: `EGP` decimal numbers rounded to `2` decimals (target: serialized cleanly with currency code).

---

## 2. Authentication, Authorization & Security Layer

### Current vs Target Auth Flow
- **Token Format:** `HS256` JWT signed with `TEXLINK_SECRET_KEY`.
- **Transport:**
  - Current: `Authorization: Bearer <token>` header **or** `texlink_token` `HttpOnly; SameSite=Lax` cookie (`localStorage` used in SPA).
  - Target (Phase 2): Cookie-first (`HttpOnly; Secure; SameSite=Lax`) + `X-CSRF-Token` double-submit header on mutating cookie requests + `token_version` server-side revocation check.
- **Authorization Order (Every Protected Endpoint):**
  1. **Authenticate:** Validate JWT signature, expiry, `is_active = 1`, and (target) `token_version`.
  2. **Role / Permission Check:** `require_permission("<code>")`, `require_admin`, or `require_super_admin`.
  3. **Tenant / Row-Level Security (RLS):** Verify ownership / active org membership / order-party / financier / digital-purchase grant.
  4. **State-Machine Guard:** Verify entity status permits the requested transition.

### Mandatory Security Controls (Target Phase 1–2)
- **CORS:** Explicit origin allowlist only in production (disallow `*` with `allow_credentials=True`).
- **Rate Limiting:**
  - `/api/auth/login`, `/api/auth/password-reset/request`: `5 req / min / IP`
  - `/api/auth/signup`: `10 req / hour / IP`
  - `/api/public/service-requests`, `/api/public/contact`: `10 req / hour / IP`
  - `/api/documents/upload`: `20 req / hour / user`
  - General authenticated API: `120 req / min / user`
- **Security Headers Middleware:** `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Content-Security-Policy`.
- **Token Hygiene:** Never return `verification_token` or `reset_token` in production HTTP JSON responses; always enforce `expires_at > UTC_NOW`.

---

## 3. Standard Request / Response Contracts

### Pagination (Target Standard for All List Endpoints)
**Query Parameters:** `?limit=20&offset=0&sort=created_at:desc&q=<search>` (`limit` capped at `100`).

**Target Response Envelope:**
```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```
*(Note: Existing endpoints currently return raw JSON arrays or `{disclaimer, requests}` objects; migrate via optional `?paginated=true` or `/api/v1/*` to avoid breaking existing clients.)*

### Standard Error Response
FastAPI standard `detail` preserved (Arabic user-facing message):
```json
{
  "detail": "رسالة خطأ واضحة بالعربية"
}
```

| HTTP Code | Meaning | Usage |
|---|---|---|
| `200` | OK | Reads, updates, idempotent replays |
| `201` | Created | New resource created |
| `400` | Bad Request | Invalid state transition, policy violation (e.g., commission before collection) |
| `401` | Unauthorized | Missing, invalid, expired, or revoked token |
| `403` | Forbidden | Missing permission or cross-tenant RLS violation |
| `404` | Not Found | Entity missing or not visible to actor |
| `409` | Conflict | Duplicate unique field (`email`, `(org_id, sku)`, duplicate quote/interest) |
| `413` | Payload Too Large | Upload exceeds `MAX_UPLOAD_BYTES` (10 MB) |
| `422` | Unprocessable Entity | Pydantic validation error (schema, bounds, enum) |
| `429` | Too Many Requests | Rate limit exceeded |
| `500` | Internal Error | Unhandled server error (logged with `request_id`; no stack trace leaked) |

---

## 4. Idempotency Policy

All money-adjacent or order-creating `POST` endpoints accept `idempotency_key` (body field currently; target also `Idempotency-Key` HTTP header):
- `POST /api/marketplace/orders`
- `POST /api/financing/requests`
- `POST /api/financing/requests/{req_id}/transactions`
- `POST /api/financing/requests/{req_id}/settlement`
- `POST /api/affiliate/payouts`

Duplicate keys return the original entity with `"duplicate_prevented": true` instead of creating duplicate ledger rows.

---

## 5. Canonical State Machines

### Commercial Order Lifecycle (`orders.commercial_stage`)
```text
new -> under_review -> quotation -> approved -> processing -> shipped -> delivered -> collected -> completed
(cancelled allowed from new/under_review/quotation/approved/processing by buyer or admin)
```
**Sync Rule (Target Centralized Helper):** Every update to `commercial_stage` or legacy `orders.status` updates **both** columns atomically via `STAGE_TO_LEGACY_STATUS`.

### Order Financing Lifecycle (`financing_requests.status`)
```text
draft -> submitted -> under_review -> approved -> funded -> in_execution -> delivered -> settled -> closed
(rejected allowed from submitted/under_review by admin)
```

### Affiliate Commission Lifecycle (`commissions.status`)
```text
pending_collection --(verified full order collection)--> eligible -> approved -> paid
(cancelled allowed if linked order is cancelled prior to payment)
```

---

## 6. Endpoint Map by Module (`19` Routers + Root)

| Module | Prefix | Methods & Paths |
|---|---|---|
| Root / Health | `/` | `GET /api/health`, `GET /`, `GET /app`, `GET /app/{path}` |
| IAM | `/api/auth` | `POST /signup`, `POST /login`, `POST /logout`, `GET /me`, `PUT /profile`, `POST /verify-email`, `POST /password-reset/request`, `POST /password-reset/confirm` |
| Organizations & Catalog | `/api/orgs` | `GET /mine`, `POST /`, `POST /{org_id}/switch`, `GET /{org_id}`, `PUT /{org_id}`, `GET /{org_id}/members`, `POST /{org_id}/invitations`, `GET /{org_id}/invitations`, `POST /invitations/{token}/accept`, `PUT /{org_id}/members/{uid}`, `POST /catalog`, `GET /catalog/mine` |
| Public Portal | `/api/public` | `GET /overview`, `GET /services-catalog`, `POST /service-requests`, `GET /directory`, `POST /contact` |
| Institutional Ops | `/api/institutional` | `GET /service-requests`, `GET /service-requests/{id}`, `PUT /service-requests/{id}/scope`, `POST /service-requests/{id}/proposals`, `POST /proposals/{id}/decide`, `POST /service-requests/{id}/complete`, `GET /contracts`, `GET /tasks`, `POST /tasks`, `PUT /tasks/{id}` |
| Documents | `/api/documents` | `POST /upload`, `GET /mine`, `GET /{doc_id}/download`, `DELETE /{doc_id}` |
| Business Network | `/api/network` | `GET /companies`, `GET /companies/{org_id}`, `PUT /companies/{org_id}/profile`, `POST /services`, `GET /services/mine`, `POST /companies/{org_id}/inquire`, `GET /inquiries`, `PUT /inquiries/{id}` |
| Marketplace | `/api/marketplace` | `GET /categories`, `POST /categories`, `GET /products`, `PUT /products/{item_id}`, `POST /orders`, `GET /orders/{order_id}/items`, `PUT /orders/{order_id}/stage`, `POST /orders/{order_id}/collect` |
| Procurement & RFQ | `/api/procurement` | `GET/POST /purchase-requests`, `GET/POST /rfqs`, `GET /rfqs/{id}`, `POST /rfqs/{id}/quotations`, `GET /rfqs/{id}/compare`, `POST /rfqs/{id}/award/{quote_id}` |
| Manufacturing | `/api/manufacturing` | `GET /factories`, `PUT /factory-profile`, `GET/POST /requests`, `POST /requests/{id}/assign/{fid}`, `POST /requests/{id}/samples`, `POST /requests/{id}/samples/review`, `POST /requests/{id}/progress`, `POST /requests/{id}/qc`, `GET /requests/{id}/details` |
| Demand Pool | `/api/demand-pools` | `GET /`, `POST /`, `GET /{id}`, `POST /{id}/join`, `POST /{id}/lock` |
| Orders & Logistics | `/api/orders` | `GET /`, `GET /{id}`, `POST /{id}/status`, `POST/PUT /{id}/shipment`, `POST /{id}/confirm-delivery`, `POST /{id}/reviews`, `POST /{id}/disputes` |
| Order Financing | `/api/financing` | `GET /disclaimer`, `GET/PUT /financiers/me`, `GET /financiers`, `PUT /financiers/{id}/verify`, `GET/POST /requests`, `GET /opportunities`, `GET /requests/{id}`, `PUT /requests/{id}/status`, `POST /requests/{id}/interest`, `POST /interests/{id}/accept`, `POST /requests/{id}/transactions`, `POST /requests/{id}/settlement` |
| Digital Products & Calculators | `/api/digital` | `POST /calculators/costing`, `POST /calculators/fabric`, `GET /calculators/logs`, `GET/POST /products`, `GET /products/{id}`, `POST /products/{id}/files`, `POST /products/{id}/request-access`, `PUT /purchases/{id}/grant`, `GET /purchases` |
| Affiliate Network | `/api/affiliate` | `GET /me`, `POST /register`, `GET /products`, `POST /track/{code}`, `POST /referrals`, `POST /payouts`, `GET /admin/overview`, `PUT /admin/commissions/{id}`, `PUT /admin/payouts/{id}` |
| Community | `/api/community` | `GET/POST /posts`, `GET /posts/{id}`, `POST /posts/{id}/comments`, `POST /posts/{id}/react`, `POST /posts/{id}/report`, `GET /admin/reports`, `PUT /admin/reports/{id}`, `PUT /admin/posts/{id}/moderate` |
| Finance Ledger | `/api/finance` | `GET /records`, `PUT /records/{id}/status`, `GET /summary` |
| Notifications | `/api/notifications` | `GET /`, `POST /{id}/read`, `POST /read-all` |
| Admin (Consolidated Target) | `/api/admin` | `GET /dashboard/summary`, `GET /overview`, `GET /analytics`, `GET /users`, `PUT /users/{id}`, `GET /roles`, `GET /organizations`, `PUT /organizations/{id}/verify`, `GET /disputes`, `PUT /disputes/{id}/resolve`, `GET /audit-logs`, `GET /inquiries`, `GET /settings`, `PUT /settings/{key}`, `POST /backup` |

---

## 7. Future Webhook & Integration Endpoints (Not Yet Built)
- `POST /api/webhooks/payments/{provider}` — HMAC-verified payment confirmation callback (Paymob / Fawry).
- `GET /api/finance/export` — Streaming CSV report with `admin` / org-scoped RLS.
- `GET /api/metrics` — Internal Prometheus scrape endpoint (protected / private network only).
