# TEXLINK 3.0 — DATABASE SCHEMA PLAN

**Date:** 2026-12-19  
**Current Engine:** SQLite 3 (WAL, `56` tables, `128` FKs, `19` explicit indexes)  
**Target Production Engine:** PostgreSQL 15+ managed with **SQLAlchemy 2.0 + Alembic**

---

## 1. Core Entity Relationship Diagram (Target Commercial Core)

```mermaid
erDiagram
    USERS ||--o{ ORGANIZATION_MEMBERS : joins
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : has
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : mapped
    ORGANIZATIONS ||--o| FACTORY_PROFILES : defines
    ORGANIZATIONS ||--o{ CATALOG_ITEMS : lists
    ORGANIZATIONS ||--o{ SERVICES_DIRECTORY : offers
    ORGANIZATIONS ||--o{ COLLABORATION_REQUESTS : receives
    ORGANIZATIONS ||--o{ ORDERS : buyer_or_seller
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ ORDER_EVENTS : logs
    ORDERS ||--o| SHIPMENTS : ships_via
    ORDERS ||--o{ FINANCIAL_RECORDS : records
    ORDERS ||--o{ FINANCING_REQUESTS : finances
    FINANCIERS ||--o{ FINANCING_REQUESTS : funds
    FINANCING_REQUESTS ||--o{ FINANCING_INTERESTS : attracts
    FINANCING_REQUESTS ||--o{ FINANCING_TRANSACTIONS : tracks
    FINANCING_REQUESTS ||--o| SETTLEMENTS : settles
    DIGITAL_PRODUCTS ||--o{ PATTERN_FILES : includes
    DIGITAL_PRODUCTS ||--o{ DIGITAL_PURCHASES : licenses
    DOCUMENTS ||--o{ PATTERN_FILES : stores
    AFFILIATE_ACCOUNTS ||--o{ REFERRALS : drives
    AFFILIATE_ACCOUNTS ||--o{ COMMISSIONS : earns
    ORDERS ||--o{ COMMISSIONS : triggers
    AFFILIATE_ACCOUNTS ||--o{ AFFILIATE_PAYOUTS : withdraws
    USERS ||--o{ COMMUNITY_POSTS : authors
    COMMUNITY_POSTS ||--o{ COMMUNITY_COMMENTS : has
    COMMUNITY_POSTS ||--o{ COMMUNITY_REACTIONS : has
    COMMUNITY_POSTS ||--o{ COMMUNITY_REPORTS : flagged
```

---

## 2. Schema Mapping to the 18 Modules

| # | Module | Primary Tables | Key Enhancements Planned |
|---|---|---|---|
| 1 | IAM | `users`, `roles`, `permissions`, `role_permissions`, `email_verifications`, `password_resets` | Add `users.token_version INT DEFAULT 1`; `CHECK` on `account_type`; index `email_verifications.user_id`, `password_resets.user_id` |
| 2 | Business Directory | `organizations`, `categories` | Add composite index `(is_active, account_status, org_type, governorate)` |
| 3 | Company Profiles | `organizations`, `factory_profiles`, `services_directory`, `collaboration_requests`, `documents` | Add `CHECK` on `membership_status`, `account_status`; index `collaboration_requests(from_user_id, from_org_id)` |
| 4 | Product Catalog | `catalog_items`, `categories`, `documents` | Add **`UNIQUE(org_id, sku)`**; index `catalog_items(org_id, category, is_public, stock_status)` |
| 5 | Marketplace | `catalog_items`, `order_items`, `orders` | Optional `wishlists(user_id, catalog_item_id)` `[NEW]` |
| 6 | Orders & Quotations | `purchase_requests`, `rfqs`, `quotations`, `orders`, `order_items`, `order_events`, `shipments`, `order_reviews`, `disputes` | Enforce `CHECK` on `commercial_stage` & `payment_status`; index all FK columns |
| 7 | Suppliers Management | `organizations`, `factory_profiles`, `services_directory`, `order_reviews` | Optional `preferred_suppliers(buyer_org_id, supplier_org_id)` `[NEW]` |
| 8 | Order Financing | `financiers`, `financing_requests`, `financing_interests`, `financing_transactions`, `settlements` | Index `order_id`, `financier_id`, `buyer_org_id`, `supplier_org_id`; `NUMERIC(14,2)` money |
| 9 | Digital Products | `digital_products`, `digital_purchases`, `documents` | Index `digital_purchases(user_id, access_status)` |
| 10–11 | Cost & Fabric Calculators | `calculator_logs` | Index `user_id`, `org_id`, `calc_type` |
| 12 | Digital Patterns Library | `digital_products`, `pattern_files`, `documents` | Index `pattern_files(digital_product_id, document_id)` |
| 13 | Affiliate Management | `affiliate_accounts`, `referrals`, `commissions`, `affiliate_payouts` | Index `referrals(affiliate_id, order_id)`, `affiliate_payouts(affiliate_id, status)` |
| 14 | Community | `community_posts`, `community_comments`, `community_reactions`, `community_reports` | Index `community_posts(author_user_id, created_at)`, `community_comments(author_user_id)` |
| 15 | Notifications | `notifications` | Expand `CHECK(category)` to include `affiliate`, `community`, `digital`, `financing` |
| 16 | Admin Dashboard | `system_settings` (+ reads across all tables) | Audit-safe soft deletes; `system_settings.value_type` `[NEW]` |
| 17 | Financial Reporting | `financial_records`, `orders`, `settlements`, `commissions`, `affiliate_payouts` | Add `is_demo` flag on `financial_records` & `commissions` for clean real-vs-demo filtering |
| 18 | Audit Logs | `audit_logs` | Index `(entity_type, entity_id)`, `actor_user_id`, `(action, created_at)`; append-only DB role in PG |

---

## 3. Priority Indexing Plan (Closing the 98 Unindexed FKs)

Create explicit indexes in **Batch 1** (immediate SQLite migration) before moving to PostgreSQL:
- `idx_catalog_org_pub` on `catalog_items(org_id, is_public, category)`
- `idx_catalog_org_sku` **UNIQUE** on `catalog_items(org_id, sku)`
- `idx_orders_stage_pay` on `orders(commercial_stage, payment_status, created_at)`
- `idx_orders_created_by` on `orders(created_by)`
- `idx_order_events_order` on `order_events(order_id, created_at)`
- `idx_fin_records_order` on `financial_records(order_id, payment_status)`
- `idx_fin_req_order_fin` on `financing_requests(order_id, financier_id)`
- `idx_fin_tx_req` on `financing_transactions(financing_request_id)`
- `idx_settlements_req` on `settlements(financing_request_id)`
- `idx_comm_order` on `commissions(order_id)`
- `idx_referrals_aff` on `referrals(affiliate_id, order_id)`
- `idx_payouts_aff_status` on `affiliate_payouts(affiliate_id, status)`
- `idx_comm_posts_author` on `community_posts(author_user_id, created_at)`
- `idx_comm_comments_author` on `community_comments(author_user_id)`
- `idx_audit_entity` on `audit_logs(entity_type, entity_id)`
- `idx_audit_actor` on `audit_logs(actor_user_id)`
- `idx_proposals_sr` on `commercial_proposals(service_request_id)`
- `idx_contracts_sr` on `contracts(service_request_id)`
- `idx_email_ver_user` on `email_verifications(user_id)`
- `idx_pw_reset_user` on `password_resets(user_id)`

---

## 4. Data Type Normalization (SQLite → PostgreSQL)

| Concept | Current (SQLite) | Target (PostgreSQL) | Reason |
|---|---|---|---|
| Primary Keys | `INTEGER PRIMARY KEY AUTOINCREMENT` | `BIGINT GENERATED BY DEFAULT AS IDENTITY` | Scale headroom |
| Monetary Values | `REAL` (IEEE float) | `NUMERIC(14, 2)` | Exact decimal arithmetic (no rounding drift) |
| Percentages / Rates | `REAL` | `NUMERIC(6, 4)` | Exact fee/commission rates |
| Quantities | `REAL` | `NUMERIC(12, 3)` | Precise kg/meter fabric measurements |
| Timestamps | `TEXT` (`datetime('now')`) | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Timezone-safe sorting & comparisons |
| Booleans | `INTEGER` (`0`/`1`) | `BOOLEAN` | Native type safety |
| JSON Payloads | `TEXT` (`inputs_json`) | `JSONB` | Indexable & validated JSON |

---

## 5. Deletion, Retention & Data Integrity Policies

1. **Append-Only / Never Hard-Delete:** `audit_logs`, `order_events`, `financial_records`, `financing_transactions`, `settlements`, `commissions`, `affiliate_payouts`.
2. **Soft Delete (`is_active = 0` or `status = 'archived'/'removed'`):** `users`, `organizations`, `catalog_items`, `digital_products`, `community_posts`, `community_comments`.
3. **Hard Delete Permitted:** Unreferenced `documents` (with file removal from disk/S3), expired unused `email_verifications` / `password_resets`, own `calculator_logs`.
4. **Demo Data Segregation:** Every seeded demo record carries `is_demo = 1`; production KPI dashboards explicitly filter `is_demo = 0` (or toggle separately).
5. **Migration Tooling:** Adopt **Alembic** with tracked `alembic_version` table, sequential forward/rollback scripts, and CI verification on a clean DB + populated staging copy.
