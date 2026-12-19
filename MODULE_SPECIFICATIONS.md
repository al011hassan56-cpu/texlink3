# TEXLINK 3.0 — MODULE SPECIFICATIONS (18 Modules)

**Date:** 2026-12-19  
**Baseline:** Aligned with [PROJECT_AUDIT.md](PROJECT_AUDIT.md), [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md), and [DATABASE_AUDIT.md](DATABASE_AUDIT.md)  
**Currency / Locale:** `EGP` | Arabic (`RTL`) primary UI  
**Status Legend:** `[EXISTING]` verified in code • `[ENHANCE]` exists with planned hardening/extensions • `[NEW]` planned target capability

---

## Global Roles Reference (12 System Roles)
`super_admin`, `admin`, `factory`, `supplier`, `wholesaler`, `retailer`, `brand_owner`, `service_provider`, `affiliate_marketer`, `investor_financier`, `student_graduate`, `regular_user`.

---

## 1. Identity & Access Management (IAM)
- **Business Purpose:** Authenticate users securely, manage multi-tenant organization memberships, enforce 12-role RBAC + fine-grained permissions, and protect all APIs/files against unauthorized access.
- **User Roles:** All 12 roles (with `super_admin` and `admin` managing users/roles).
- **Core Features:** Signup/login/logout `[EXISTING]`, email verification & password reset with **enforced expiration** `[ENHANCE]`, dev-only token exposure gate `[ENHANCE]`, JWT revocation (`token_version`) `[NEW]`, cookie-first auth + CSRF protection `[NEW]`, rate limiting `[NEW]`, role/permission inspection `[EXISTING]`.
- **Database Entities:** `users`, `roles`, `permissions`, `role_permissions`, `email_verifications`, `password_resets`, `organization_members`, `organization_invitations`.
- **API Endpoints:** `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PUT /api/auth/profile`, `POST /api/auth/verify-email`, `POST /api/auth/password-reset/request`, `POST /api/auth/password-reset/confirm`, `GET /api/admin/roles`, `PUT /api/admin/users/{id}`.
- **Dependencies:** Notifications, Audit Logs.
- **Permissions:** `admin.users`, `admin.settings` (role mutations restricted to `super_admin`/`admin`). Public signup never accepts `admin`/`super_admin`.
- **Validation Rules:** Email format & case-insensitive uniqueness; password `>= 8` chars (recommended `>= 10` with complexity in prod); strict `PublicAccountType` allowlist; verify `expires_at > now()` and `used_at IS NULL` before consuming tokens.
- **Acceptance Criteria:** Expired tokens return `400`; logout revokes session immediately; signup privilege escalation returns `422`; brute-force login triggers `429`; cross-tenant access returns `403`.

---

## 2. Business Directory
- **Business Purpose:** Provide a structured, searchable B2B directory of Egyptian textile and apparel businesses (factories, mills, workshops, wholesalers, retailers, suppliers, brand owners, service providers, trading companies).
- **User Roles:** Public guests (read-only), all authenticated roles (search/filter/connect), `admin`/`super_admin` (verification & moderation).
- **Core Features:** Search by name/specialty/city `[EXISTING]`, filter by activity type/governorate/country/verification `[EXISTING]`, **pagination (`limit`/`offset`/`total`)** `[ENHANCE]`, sorting (verified, rating, newest) `[ENHANCE]`, activity category counts `[NEW]`.
- **Database Entities:** `organizations`, `factory_profiles`, `categories`.
- **API Endpoints:** `GET /api/network/companies` (add pagination), `GET /api/public/directory` (legacy compat alias).
- **Dependencies:** Company Profiles, Product Catalog, Suppliers Management, Admin Dashboard.
- **Permissions:** Public read for active companies; `admin.companies` for verification/suspension.
- **Validation Rules:** `limit` in `[1, 100]`, `offset >= 0`; `org_type` validated against enum; parameterized `LIKE` search; only `is_active = 1 AND account_status = 'active'` returned publicly.
- **Acceptance Criteria:** Filtered search returns deterministic paginated results `< 200ms`; suspended/inactive companies never appear publicly; SQL injection payloads safely parameterized.

---

## 3. Company Profiles
- **Business Purpose:** Give every registered business a credible public storefront profile showcasing capabilities, capacity, MOQ, media, products, services, and reviews while receiving collaboration inquiries.
- **User Roles:** `factory`, `supplier`, `wholesaler`, `retailer`, `brand_owner`, `service_provider` (manage own); all users/guests (view & inquire); `admin` (approve/verify).
- **Core Features:** Public profile page `[EXISTING]`, edit company details/MOQ/capacity `[EXISTING]`, manage factory capacity profile `[EXISTING]`, add/manage industrial services `[EXISTING]`, upload logos/media `[EXISTING]`, send & manage collaboration inquiries `[EXISTING]`, admin review before verification badge `[EXISTING]`, media deletion & logo preview `[ENHANCE]`.
- **Database Entities:** `organizations`, `factory_profiles`, `services_directory`, `documents`, `collaboration_requests`, `order_reviews`.
- **API Endpoints:** `GET /api/network/companies/{org_id}`, `PUT /api/network/companies/{org_id}/profile`, `POST /api/network/services`, `GET /api/network/services/mine`, `POST /api/network/companies/{org_id}/inquire`, `GET /api/network/inquiries`, `PUT /api/network/inquiries/{inquiry_id}`, `POST /api/documents/upload`.
- **Dependencies:** IAM, Documents, Product Catalog, Notifications, Audit Logs.
- **Permissions:** `network.manage_own` (owner/manager only for updates); `admin.companies` for verification status changes.
- **Validation Rules:** `moq >= 0`; valid email/URL formats; allowed file extensions + magic-byte validation (`<= 10MB`); inquiry status restricted to allowed enum; RLS prevents viewing another org's incoming inquiries.
- **Acceptance Criteria:** Owners can update profiles and upload media; other orgs receive `403` on update/inquiry access; unverified orgs visibly show `pending` until admin approves.

---

## 4. Product Catalog
- **Business Purpose:** Maintain structured B2B product and raw-material SKUs (fabrics, garments, trims, yarns) with technical specs (composition, GSM, width, yield), MOQ, stock status, reference pricing, and affiliate eligibility.
- **User Roles:** `supplier`, `factory`, `wholesaler`, `brand_owner`, `service_provider` (manage own SKUs); `admin` (moderate/feature); all others (read public items).
- **Core Features:** SKU CRUD `[EXISTING/ENHANCE]`, categories taxonomy `[EXISTING]`, technical textile fields (GSM, width, yield m/kg) `[EXISTING]`, stock status & lead times `[EXISTING]`, affiliate opt-in & commission rate `[EXISTING]`, product images upload `[ENHANCE]`, soft delete/archive `[NEW]`, **unique `(org_id, sku)`** `[ENHANCE]`.
- **Database Entities:** `catalog_items`, `categories`, `documents`.
- **API Endpoints:** `POST /api/orgs/catalog`, `GET /api/orgs/catalog/mine`, `GET /api/marketplace/categories`, `POST /api/marketplace/categories`, `GET /api/marketplace/products`, `PUT /api/marketplace/products/{item_id}`, `DELETE /api/marketplace/products/{item_id}` `[NEW]`.
- **Dependencies:** IAM, Company Profiles, Documents, Affiliate Management.
- **Permissions:** `commerce.manage_catalog` (scoped to caller's org); `admin.orders` / `admin` for featured/category management.
- **Validation Rules:** `sku` unique per `org_id`; `moq > 0`; `reference_price >= 0`; `lead_time_days >= 1`; `affiliate_commission_rate` in `[0, 0.5]`.
- **Acceptance Criteria:** Duplicate SKU within same org returns `409`; org cannot edit another org's product (`403`); hidden (`is_public = 0`) items never appear in Marketplace.

---

## 5. Marketplace
- **Business Purpose:** Enable buyers, brands, wholesalers, and retailers to discover products across verified suppliers/factories, filter by price/stock/category/affiliate eligibility, and initiate commercial purchase orders cleanly.
- **User Roles:** All authenticated buyers/traders/brands/affiliates; guests (read-only browse); `admin` (featured placement & moderation).
- **Core Features:** Search, multi-facet filtering (category, supplier, stock, price range, affiliate-only) `[EXISTING]`, **pagination & sorting** `[ENHANCE]`, direct order checkout modal `[EXISTING]`, affiliate referral code attribution `[EXISTING]`, **saved favorites/wishlist** `[NEW]`.
- **Database Entities:** `catalog_items`, `categories`, `organizations`, `order_items`, `orders`, `referrals`.
- **API Endpoints:** `GET /api/marketplace/products` (add `limit`, `offset`, `sort`), `POST /api/marketplace/orders`.
- **Dependencies:** Product Catalog, Suppliers Management, Orders & Quotations, Affiliate Management.
- **Permissions:** `commerce.browse` for ordering; public read for catalog discovery.
- **Validation Rules:** `min_price <= max_price`; `order_items` non-empty; positive quantities/prices; valid active `seller_org_id`; idempotent `idempotency_key` deduplication.
- **Acceptance Criteria:** Repeating the same `POST /api/marketplace/orders` with identical `idempotency_key` returns the original order without duplicating rows; affiliate code links a `pending_collection` commission only.

---

## 6. Orders & Quotations
- **Business Purpose:** Manage the full commercial lifecycle from purchase request (`PR`) and `RFQ` bidding through quotation comparison, awarding, multi-item orders, logistics/shipments, collection verification, reviews, and disputes.
- **User Roles:** `buyer`/traders/`brand_owner`, `supplier`, `factory`, `service_provider` (carrier), `admin`/`super_admin`.
- **Core Features:** PR & RFQ creation `[EXISTING]`, automated supplier matching `[EXISTING]`, quotation submission & side-by-side compare `[EXISTING]`, award RFQ → Order `[EXISTING]`, multi-item direct orders `[EXISTING]`, unified 9-stage commercial lifecycle (`new → under_review → quotation → approved → processing → shipped → delivered → collected → completed`) `[ENHANCE: enforce valid state transitions & sync legacy status]`, shipment assignment & tracking `[EXISTING]`, delivery confirmation `[EXISTING]`, verified collection recording `[EXISTING]`, post-delivery reviews & disputes `[EXISTING]`.
- **Database Entities:** `purchase_requests`, `rfqs`, `quotations`, `orders`, `order_items`, `order_events`, `shipments`, `order_reviews`, `disputes`, `financial_records`.
- **API Endpoints:** `/api/procurement/*` (8), `/api/orders/*` (8), `/api/marketplace/orders*` (4).
- **Dependencies:** IAM, Marketplace, Suppliers Management, Financial Reporting, Affiliate Management, Order Financing, Notifications, Audit Logs.
- **Permissions:** Org-party RLS for order visibility; only buyer/admin confirms delivery; only admin records verified collection & resolves disputes.
- **Validation Rules:** `quantity > 0`, `unit_price > 0`; one quotation per `(rfq_id, supplier_org_id)`; valid transition map in centralized state machine; `collected_amount` cannot be negative; reviews allowed only after `delivered`/`completed`.
- **Acceptance Criteria:** Legacy `POST /api/orders/{id}/status` and `PUT /api/marketplace/orders/{id}/stage` always keep `status` and `commercial_stage` in sync; every transition writes an `order_events` and `audit_logs` record; non-party orgs get `403`.

---

## 7. Suppliers Management
- **Business Purpose:** Track, match, evaluate, and govern suppliers, textile mills, factories, and industrial service partners powering sourcing, RFQ bidding, and manufacturing execution.
- **User Roles:** `admin`/`super_admin` (verification, performance monitoring), `supplier`/`factory`/`service_provider` (self-profile & capacity), buyers/brands (discovery & rating).
- **Core Features:** Supplier/factory verification workflow `[EXISTING]`, automated RFQ supplier matching (`services/matching.py`) `[EXISTING]`, factory line/capacity tracking `[EXISTING]`, performance scorecards (orders, volume, ratings, completed jobs) `[EXISTING]`, **supplier compliance docs checklist** `[NEW]`, **preferred/approved vendor lists** `[NEW]`.
- **Database Entities:** `organizations`, `factory_profiles`, `services_directory`, `catalog_items`, `order_reviews`, `documents`.
- **API Endpoints:** `GET /api/manufacturing/factories`, `PUT /api/manufacturing/factory-profile`, `GET /api/admin/organizations`, `PUT /api/admin/organizations/{org_id}/verify`, `GET /api/admin/analytics`.
- **Dependencies:** Company Profiles, Product Catalog, Orders & Quotations, Admin Dashboard.
- **Permissions:** `admin.companies` for verification/suspension; `network.manage_own` for supplier capacity updates.
- **Validation Rules:** `available_capacity_pct` in `[0, 100]`; `production_lines >= 1`; `daily_capacity_units >= 1`; `verification_status` enum enforced.
- **Acceptance Criteria:** Admin verification changes immediately reflect in directory badges and notifications; unverified/suspended suppliers cannot be prioritized in matching.

---

## 8. Order Financing
- **Business Purpose:** Coordinate operational tracking of financing requests tied to real commercial purchase orders, connecting vetted businesses with investors/financiers without custodying funds or making unverified legal guarantees.
- **User Roles:** Buyers/brands/factories/suppliers (`financing.request`), `investor_financier` (`financing.invest`), `admin`/`super_admin` (`admin.financing`).
- **Core Features:** Mandatory non-custodial disclaimer `[EXISTING]`, financier profile registration & admin verification `[EXISTING]`, financing request CRUD linked to real `orders` `[EXISTING]`, 9-stage lifecycle (`draft → submitted → under_review → approved → funded → in_execution → delivered → settled → closed`), opportunities board `[EXISTING]`, expression of interest & admin match acceptance `[EXISTING]`, private financing document uploads `[EXISTING]`, operational transaction ledger & settlement calculation `[EXISTING]`, **state-transition guard** `[ENHANCE]`.
- **Database Entities:** `financiers`, `financing_requests`, `financing_interests`, `financing_transactions`, `settlements`, `documents`.
- **API Endpoints:** All `14` endpoints under `/api/financing/*`.
- **Dependencies:** IAM, Orders & Quotations, Documents, Financial Reporting, Notifications, Audit Logs.
- **Permissions:** `financing.request`, `financing.invest`, `admin.financing`; strict party RLS on request details & documents.
- **Validation Rules:** `disclaimer_accepted` must be `true`; `total_order_cost > 0`, `requested_amount > 0`; `ticket_max >= ticket_min`; idempotency key on requests, transactions, and settlements; one interest per `(financing_request_id, financier_id)`.
- **Acceptance Criteria:** Non-participants get `403` on private financing details/docs; settlement math (`gross_profit`, `platform_fee`, `financier_share`, `operator_share`, `net_balance`) passes exact unit tests; duplicate submissions prevented; zero real fund transfers claimed.

---

## 9. Digital Products
- **Business Purpose:** Manage sellable and free digital assets (patterns, tech packs, industry guides, templates, tool packs) with controlled licensing, access requests, and download authorization.
- **User Roles:** All users/guests (browse catalog & free items), authenticated users (request access / download granted), `admin`/`super_admin` (CRUD & grant/revoke).
- **Core Features:** Catalog listing with honest count notice `[EXISTING]`, search/filter by type & category `[EXISTING]`, usage rights metadata `[EXISTING]`, purchase/access request workflow `[EXISTING]`, admin grant/revoke access `[EXISTING]`, **product update/archive endpoint & download counter increment** `[ENHANCE]`.
- **Database Entities:** `digital_products`, `pattern_files`, `digital_purchases`, `documents`.
- **API Endpoints:** `GET /api/digital/products`, `GET /api/digital/products/{id}`, `POST /api/digital/products`, `PUT /api/digital/products/{id}` `[NEW]`, `POST /api/digital/products/{id}/request-access`, `GET /api/digital/purchases`, `PUT /api/digital/purchases/{id}/grant`.
- **Dependencies:** IAM, Documents, Digital Patterns Library, Audit Logs.
- **Permissions:** `digital.access_patterns` for browsing/downloading authorized items; `admin.digital` for CRUD and granting paid access.
- **Validation Rules:** `price >= 0`; unique `(digital_product_id, user_id)` purchase record; free items (`price == 0`) auto-grant; paid items require admin approval (or future payment gateway webhook).
- **Acceptance Criteria:** Unpurchased paid products deny file downloads (`403`); granting access unlocks downloads immediately; no fake/placeholder product counts displayed.

---

## 10. Garment Cost Calculator
- **Business Purpose:** Give apparel manufacturers, brands, and students a reliable EGP costing and margin-based pricing tool with persistent calculation history.
- **User Roles:** All roles (guests can compute; authenticated users can save/retrieve logs).
- **Core Features:** Inputs (fabric, accessories, labor, overhead, packaging, extra batch expenses, quantity, desired margin %) `[EXISTING]`, outputs (unit cost, total cost, suggested selling price, profit/unit, total revenue, total profit) `[EXISTING]`, optional save to personal history `[EXISTING]`, **export/CSV & delete log** `[NEW]`.
- **Database Entities:** `calculator_logs` (`calc_type = 'garment_costing'`).
- **API Endpoints:** `POST /api/digital/calculators/costing`, `GET /api/digital/calculators/logs`, `DELETE /api/digital/calculators/logs/{id}` `[NEW]`.
- **Dependencies:** IAM (optional for guest; required for saving), Digital Products.
- **Permissions:** `digital.use_calculators` (save/read own logs only).
- **Validation Rules:** All costs `>= 0`; `quantity >= 1`; `0 <= desired_margin_pct < 100` (formula: `price = unit_cost / (1 - margin / 100)`).
- **Acceptance Criteria:** Server-side calculations match verified financial formulas to `2` decimal places; users can only view/delete their own logs.

---

## 11. Fabric Consumption Calculator
- **Business Purpose:** Compute exact net fabric consumption, cutting waste allowance, total required fabric (kg or meter), and material cost per piece and per batch.
- **User Roles:** All roles (guests compute; authenticated users save/retrieve logs).
- **Core Features:** Inputs (product type, consumption/piece, unit `kg`/`meter`, piece count, waste %, unit price) `[EXISTING]`, outputs (net, waste qty, required qty, total cost, cost/piece) `[EXISTING]`, saveable log `[EXISTING]`, **GSM/width yield converter preset** `[NEW]`.
- **Database Entities:** `calculator_logs` (`calc_type = 'fabric_consumption'`).
- **API Endpoints:** `POST /api/digital/calculators/fabric`, `GET /api/digital/calculators/logs`.
- **Dependencies:** IAM (optional for save), Digital Products, Product Catalog (future GSM preset integration).
- **Permissions:** `digital.use_calculators`.
- **Validation Rules:** `consumption_per_piece > 0`; `pieces_count >= 1`; `0 <= waste_pct <= 50`; `unit_price >= 0`; `unit_type` in `('kg', 'meter')`.
- **Acceptance Criteria:** Formula `required = (consumption * pieces) * (1 + waste_pct / 100)` verified accurately to `3` decimals; negative/zero invalid inputs rejected (`422`).

---

## 12. Digital Patterns Library
- **Business Purpose:** Host real, downloadable apparel patterns (`DXF`, `PDF`, `AI`, `SVG`, `ZIP`) with garment categorization, size ranges, preview assets, version numbers, and usage-rights enforcement.
- **User Roles:** `admin`/`super_admin` (upload/attach/manage); all authorized users/buyers (preview & download licensed files).
- **Core Features:** Category filtering & search `[EXISTING]`, preview vs protected private files `[EXISTING]`, file versioning metadata `[EXISTING]`, attach uploaded `documents` to `digital_products` `[EXISTING]`, **content checksum display & download counter increment** `[ENHANCE]`.
- **Database Entities:** `digital_products`, `pattern_files`, `digital_purchases`, `documents`.
- **API Endpoints:** `GET /api/digital/products?product_type=pattern`, `GET /api/digital/products/{id}`, `POST /api/digital/products/{id}/files`, `GET /api/documents/{doc_id}/download`.
- **Dependencies:** Digital Products, Documents, IAM, Audit Logs.
- **Permissions:** `digital.access_patterns`; `admin.digital` for uploading/attaching/publishing.
- **Validation Rules:** Allowlist formats only (`.pdf`, `.dxf`, `.ai`, `.svg`, `.zip`, `.png`, `.jpg`, `.webp`); magic-byte validation `[NEW]`; private files served only to admin, owner, or `access_status='granted'` buyers.
- **Acceptance Criteria:** Library accurately reports exact count of uploaded real products (`0` if empty); unauthorized download returns `403`; preview file is accessible without leaking paid pattern files.

---

## 13. Affiliate Management
- **Business Purpose:** Operate a verifiable B2B referral and commission network that rewards marketers strictly on **fully collected and verified commercial orders**.
- **User Roles:** `affiliate_marketer` (and eligible users enrolling), `admin`/`super_admin` (verify commissions & process payouts).
- **Core Features:** Self-registration with unique `TEX-XXXXXX` code `[EXISTING]`, affiliate-enabled product catalog `[EXISTING]`, referral click tracking `[EXISTING]`, manual lead logging `[EXISTING]`, automatic order attribution `[EXISTING]`, strict `pending_collection → eligible → approved → paid` commission lifecycle `[EXISTING]`, payout requests capped by approved balance + idempotency `[EXISTING]`, **rate-limited click tracking & duplicate-click protection** `[ENHANCE]`.
- **Database Entities:** `affiliate_accounts`, `referrals`, `commissions`, `affiliate_payouts`, `orders`.
- **API Endpoints:** All `9` endpoints under `/api/affiliate/*`.
- **Dependencies:** IAM, Marketplace, Orders & Quotations, Financial Reporting, Notifications, Audit Logs.
- **Permissions:** `affiliate.participate`; `admin.affiliates` for approving/paying commissions and payouts.
- **Validation Rules:** Self-referral blocked (`affiliate.user_id != buyer.user_id`); `commission_rate` in `[0, 0.5]`; cannot approve/pay commission unless order is fully collected; payout `amount <= approved_unpaid_balance`.
- **Acceptance Criteria:** Attempting to approve commission on uncollected order returns `400`; full collection unlocks `eligible`; over-balance payout returns `400`; duplicate payout request prevented by `idempotency_key`.

---

## 14. Community
- **Business Purpose:** Build a specialized professional hub for Egypt's apparel & textile sector (discussions, Q&A, training, jobs, events, industry insights) rather than a generic social feed.
- **User Roles:** All authenticated roles (post, comment, react, report); guests (read-only published feed); `admin`/`super_admin` (pin, hide, remove, resolve reports).
- **Core Features:** Category-filtered feed (`discussion`, `question`, `training`, `job`, `event`, `insight`) `[EXISTING]`, post details & comments `[EXISTING]`, toggleable reactions (`like`, `helpful`, `insightful`) `[EXISTING]`, abuse reporting `[EXISTING]`, admin moderation & pinning `[EXISTING]`, **pagination & edit/delete own post** `[ENHANCE]`.
- **Database Entities:** `community_posts`, `community_comments`, `community_reactions`, `community_reports`.
- **API Endpoints:** All `9` endpoints under `/api/community/*` + `PUT/DELETE /api/community/posts/{id}` `[NEW]`.
- **Dependencies:** IAM, Audit Logs, Notifications (future reply alerts).
- **Permissions:** `community.participate`; `admin.community` for moderation/reports.
- **Validation Rules:** Title `4–200` chars; content `10–4000` chars; category enum; one reaction per `(post_id, user_id)`; hidden/removed posts excluded from public feed.
- **Acceptance Criteria:** Moderated/hidden posts disappear immediately from public listings; duplicate reactions toggle cleanly without inflating count; report actions log audit entries.

---

## 15. Notifications
- **Business Purpose:** Deliver timely, role-targeted operational alerts across orders, RFQs, manufacturing, financing, affiliates, service requests, and system events.
- **User Roles:** All authenticated users (own inbox only).
- **Core Features:** In-app notification inbox with unread count `[EXISTING]`, mark single/all as read `[EXISTING]`, org-member fan-out helper (`notify_org_members`) `[EXISTING]`, **expanded categories (`affiliate`, `community`, `digital`, `financing`) + pagination** `[ENHANCE]`, **email/WhatsApp dispatch via async worker** `[NEW]`.
- **Database Entities:** `notifications`.
- **API Endpoints:** `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all`.
- **Dependencies:** IAM, all business modules (event producer), future SMTP/Queue worker.
- **Permissions:** User-scoped RLS (`user_id == current_user.id`).
- **Validation Rules:** Mark-read verifies ownership (`404` otherwise); bounded `LIMIT` with pagination `[ENHANCE]`.
- **Acceptance Criteria:** User cannot read or mutate another user's notification; unread count decrements atomically when marked read.

---

## 16. Admin Dashboard
- **Business Purpose:** Provide centralized operational governance across users, 12 roles, companies, products, orders, financing, affiliates, digital products, community moderation, system settings, and backups.
- **User Roles:** `admin` (operations) and `super_admin` (settings, backups, privilege changes).
- **Core Features:** Unified KPI overview `[EXISTING]`, user/role management `[EXISTING]`, company verification `[EXISTING]`, dispute resolution `[EXISTING]`, financing approvals & settlements `[EXISTING]`, affiliate commission/payout management `[EXISTING]`, digital access grants `[EXISTING]`, community report moderation `[EXISTING]`, settings & SQLite online backup `[EXISTING]`, **consolidate `admin.py` + `admin_ext.py` & add pagination/search** `[ENHANCE]`.
- **Database Entities:** Reads/manages all platform entities + `system_settings`.
- **API Endpoints:** `/api/dashboard/summary`, `/api/admin/*` (`15` combined endpoints).
- **Dependencies:** All 17 other modules.
- **Permissions:** `admin.dashboard`, `admin.users`, `admin.companies`, `admin.orders`, `admin.financing`, `admin.affiliates`, `admin.digital`, `admin.community`, `admin.settings` (`super_admin` only for settings & backups).
- **Validation Rules:** Admin cannot deactivate own active account; role changes sync `platform_role` ↔ `account_type`; demo rows visibly tagged (`is_demo = 1`).
- **Acceptance Criteria:** Non-admin receives `403` on every `/api/admin/*` route; `admin` (non-super) receives `403` on `PUT /api/admin/settings/*` and `POST /api/admin/backup`; backup creates readable `.db` snapshot.

---

## 17. Financial Reporting
- **Business Purpose:** Maintain accurate, non-custodial financial records and executive reporting that strictly separates `GMV`, `Revenue`, `Commission`, and `Profit` while clearly flagging demo data.
- **User Roles:** `admin`/`super_admin` (platform-wide reports); org owners/managers (own order financial records only).
- **Core Features:** Non-custodial reference ledger (`financial_records`) `[EXISTING]`, KPI separation (`gmv`, `collected_orders_total`, `revenue_booked`, `revenue_actual`, `financing_fees_settled`, `commission_pending_collection`, `commission_eligible_approved`, `commission_paid`, `profit_estimated`) `[EXISTING]`, **date-range filtering & CSV export** `[NEW]`, **reconciliation reports** `[NEW]`.
- **Database Entities:** `financial_records`, `orders`, `settlements`, `commissions`, `affiliate_payouts`.
- **API Endpoints:** `GET /api/finance/records`, `PUT /api/finance/records/{id}/status`, `GET /api/finance/summary`, `GET /api/admin/overview`, `GET /api/finance/export` `[NEW]`.
- **Dependencies:** Orders & Quotations, Order Financing, Affiliate Management, Admin Dashboard.
- **Permissions:** Org RLS for `/api/finance/*`; `admin.dashboard` for platform-wide aggregations.
- **Validation Rules:** Monetary calculations use rounded precision now (target: `NUMERIC(14, 2)` in PostgreSQL); explicit separation of booked vs collected revenue; `is_demo` excluded from real financial totals when filtered `[NEW]`.
- **Acceptance Criteria:** `GMV != Revenue != Commission != Profit` strictly documented and computed from distinct SQL queries; org sees only records where it is buyer or seller.

---

## 18. Audit Logs
- **Business Purpose:** Record an immutable chronological trail of security, identity, administrative, commercial, financing, document, and moderation events for accountability and incident investigation.
- **User Roles:** `admin`/`super_admin` (read-only); system/routers (append-only writer).
- **Core Features:** Structured event logging (`actor_user_id`, `actor_org_id`, `action`, `entity_type`, `entity_id`, `details`, `ip_address`, `created_at`) `[EXISTING]`, recent activity feed on Admin Hub `[EXISTING]`, **filter by actor/action/entity/date + pagination + export** `[ENHANCE]`, **log retention/archival policy** `[NEW]`.
- **Database Entities:** `audit_logs`.
- **API Endpoints:** `GET /api/admin/audit-logs` (add filters & pagination), `GET /api/admin/overview` (`recent_activity`).
- **Dependencies:** IAM (actor context), all mutating modules.
- **Permissions:** `admin.dashboard` / `super_admin` read-only. **No `PUT`/`DELETE` API exposed (append-only).**
- **Validation Rules:** Never log raw passwords, JWTs, reset tokens, or sensitive secret values in `details`.
- **Acceptance Criteria:** Every sensitive action (login, signup, role change, verification, order stage, collection, financing decision, settlement, commission approval, document upload/delete, backup) creates an audit record; non-admins get `403`.
