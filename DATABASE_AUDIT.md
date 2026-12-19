# TEXLINK 3.0 — DATABASE AUDIT

**Date:** 2026-12-19  
**Inspected File:** `texlink.db` (opened read-only via `file:texlink.db?mode=ro`)  
**Engine:** SQLite 3 (`PRAGMA journal_mode = WAL`, `PRAGMA foreign_keys = ON`)

---

## 1. Schema Summary (Verified)

| Metric | Value |
|---|---|
| Total Tables (excl. `sqlite_sequence`) | **56** |
| Explicit Indexes (`sql IS NOT NULL`) | **19** |
| Foreign Key Constraints | **128** |
| Foreign Key Columns **Without** Explicit Index | **98** |
| Tables Missing Timestamp Column | **1** (`role_permissions`) |
| Live Demo Records Preserved | `users: 7`, `organizations: 6`, `catalog_items: 4`, `roles: 12`, `permissions: 18`, `role_permissions: 87`, `categories: 19`, `system_settings: 5` |
| Live Transactional Records | `orders: 0`, `financial_records: 0`, `financing_requests: 0`, `documents: 0`, `audit_logs: 0` |

---

## 2. Domain Table Map (56 Tables)

| Domain | Tables | Count |
|---|---|---|
| Identity & Auth | `users`, `email_verifications`, `password_resets` | 3 |
| RBAC | `roles`, `permissions`, `role_permissions` | 3 |
| Organizations & Catalog | `organizations`, `organization_members`, `organization_invitations`, `catalog_items`, `factory_profiles`, `services_directory`, `categories`, `system_settings` | 8 |
| Documents & Networking | `documents`, `collaboration_requests` | 2 |
| Institutional Ops | `service_requests`, `commercial_proposals`, `contracts`, `internal_tasks` | 4 |
| Procurement & RFQ | `purchase_requests`, `rfqs`, `quotations` | 3 |
| Manufacturing | `manufacturing_requests`, `sample_approvals`, `production_updates`, `qc_inspections` | 4 |
| Demand Pool | `demand_pools`, `demand_pool_members` | 2 |
| Orders & Logistics | `orders`, `order_items`, `order_events`, `shipments`, `order_reviews`, `disputes` | 6 |
| Finance Ledger | `financial_records` | 1 |
| Order Financing | `financiers`, `financing_requests`, `financing_interests`, `financing_transactions`, `settlements` | 5 |
| Digital Products | `digital_products`, `pattern_files`, `digital_purchases`, `calculator_logs` | 4 |
| Affiliate Network | `affiliate_accounts`, `referrals`, `commissions`, `affiliate_payouts` | 4 |
| Community | `community_posts`, `community_comments`, `community_reactions`, `community_reports` | 4 |
| Platform Infra | `notifications`, `audit_logs`, `contact_inquiries` | 3 |
| **Total** | | **56** |

---

## 3. Current Migration Mechanism

- **Implementation:** Ad-hoc Python helpers executed on FastAPI startup:
  1. `app/database.py`: `SCHEMA_SQL` (`CREATE TABLE IF NOT EXISTS ...`) + `_safe_migrate(conn)` checking `PRAGMA table_info(financial_records)`.
  2. `app/db_schema_ext.py`: `EXTENDED_SCHEMA_SQL` + `_add_col_if_missing()` adding columns to `users`, `organizations`, `catalog_items`, and `orders` + `INSERT OR IGNORE` seeding for `roles`, `permissions`, `role_permissions`, `categories`, and `system_settings`.
- **Risks:**
  - **No version tracking table** (`schema_migrations` / Alembic `alembic_version`).
  - **No rollback / down migrations**.
  - **Startup race condition** if multiple Uvicorn/Gunicorn workers boot simultaneously against the same database.
  - **SQLite `ALTER TABLE` limitations:** Columns added via `ALTER TABLE ADD COLUMN` cannot easily enforce new `CHECK` constraints or alter existing ones.

---

## 4. Schema Quality & Integrity Issues

### High Priority
1. **98 Unindexed Foreign Key Columns**
   - SQLite does **not** auto-create indexes for FK columns. As tables grow, `JOIN`s and `ON DELETE CASCADE` checks trigger full table scans.
   - Sample unindexed FKs verified directly from `texlink.db`:
     - `commercial_proposals.service_request_id`
     - `contracts.service_request_id`, `contracts.proposal_id`, `contracts.client_org_id`
     - `catalog_items.org_id`
     - `community_posts.author_user_id`, `community_posts.author_org_id`
     - `community_comments.author_user_id`
     - `audit_logs.actor_user_id`, `audit_logs.actor_org_id`
     - `affiliate_payouts.affiliate_id`, `affiliate_payouts.processed_by`
     - `collaboration_requests.from_user_id`, `collaboration_requests.from_org_id`
     - `calculator_logs.user_id`, `calculator_logs.org_id`
2. **Unconstrained Status Columns on Migrated Columns**
   - `orders.commercial_stage`, `orders.payment_status`, `users.account_type`, `organizations.membership_status`, and `organizations.account_status` were added via `ALTER TABLE` without DB-level `CHECK` constraints (relies on Pydantic validation only).
3. **Dual Order Status Synchronization Risk**
   - `orders.status` (`CHECK` allows `created|confirmed|in_production|qc_passed|shipped|delivered|completed|disputed|cancelled`) and `orders.commercial_stage` (`new|under_review|quotation|approved|processing|shipped|delivered|collected|completed|cancelled`) coexist. Updating via legacy `POST /api/orders/{id}/status` does not update `commercial_stage`.

### Medium Priority
4. **Missing Composite Business Uniqueness**
   - `catalog_items.sku` lacks `UNIQUE(org_id, sku)` constraint.
   - `organizations.email` is not validated/indexed for lookups.
5. **Floating-Point Money Columns (`REAL`)**
   - Monetary amounts (`total_amount`, `unit_price`, `platform_fee_amount`, `commission_amount`, `requested_amount`, `collected_amount`, etc.) use SQLite `REAL` (IEEE 754 float). Acceptable for MVP with Python `round(..., 2)`, but **must migrate to `NUMERIC(14, 2)` / `DECIMAL` (or integer piasters)** in PostgreSQL for accounting-grade accuracy.
6. **Soft-Delete vs Hard-Delete Consistency**
   - `organizations` and `users` use `is_active`; `community_posts` uses `status='removed'`; `documents` performs hard `DELETE`. Financial/audit rows should never be hard-deleted.
7. **Notifications Category Constraint**
   - `notifications.category` `CHECK` constraint only allows `('order', 'rfq', 'manufacturing', 'demand_pool', 'system', 'finance', 'service_request')` — lacks `'affiliate'`, `'community'`, `'digital'`, `'financing'`.

### Low Priority
8. **Missing `updated_at` Auto-Trigger**
   - Updates rely on manual `updated_at = datetime('now')` in every `UPDATE` SQL statement.
9. **Backup Strategy**
   - Online backup endpoint (`POST /api/admin/backup`) writes to local `backups/` disk only. No automated cron schedule, retention policy, or off-site upload.

---

## 5. Production Migration Plan (SQLite → PostgreSQL)

1. Introduce **SQLAlchemy 2.0** (or parameterized repository layer) + **Alembic** migrations.
2. Add missing indexes on all high-traffic foreign keys and query filters (`created_at`, `status`, `commercial_stage`, `category`).
3. Convert monetary fields from `REAL` to `NUMERIC(14, 2)`.
4. Convert timestamps from `TEXT` (`datetime('now')`) to `TIMESTAMPTZ`.
5. Replace SQLite `CHECK` + `ALTER TABLE` workarounds with PostgreSQL `CHECK` constraints or enum tables.
6. Add `UNIQUE(org_id, sku)` on `catalog_items` and expand `notifications.category`.
7. Write and verify an idempotent data migration script comparing row counts and financial totals pre/post migration.
