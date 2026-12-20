# TEXLINK 2.0 — DATABASE SCHEMA

**Engine:** SQLite 3 (`PRAGMA journal_mode = WAL`, `PRAGMA foreign_keys = ON`)  
**Migrations:** `schema_migrations` (`001` through `007`)

## New Tables Added in Migration `007_texlink2_enhancements`
- `saved_products` — `UNIQUE(user_id, catalog_item_id)`
- `saved_businesses` — `UNIQUE(user_id, org_id)`
- `recently_viewed_products` — `UNIQUE(user_id, catalog_item_id)`
- `product_price_tiers` — quantity-based wholesale pricing (`min_qty`, `max_qty`, `unit_price`)
- `quotation_negotiations` — counter-offers (`proposed_unit_price`, `proposed_lead_time_days`, `status`)
- `verification_requests` — formal company verification workflow (`document_ids_json`, `status`, `reviewed_by`)
- `order_messages` — order-specific conversation threads with read tracking & optional document attachment
- `notification_preferences` — per-user notification channel/category toggles
- `subscription_plans` — template plans (`billing_enabled = 0`)
- `company_subscriptions` — per-company entitlements (`UNIQUE(org_id)`, `billing_enabled = 0`)

## Existing Core Tables (`001`–`006`)
Users, Roles, Permissions, RolePermissions, Organizations, OrganizationMembers, OrganizationInvitations, CatalogItems, FactoryProfiles, ServicesDirectory, Categories, SystemSettings, Documents, CollaborationRequests, ServiceRequests, CommercialProposals, Contracts, InternalTasks, PurchaseRequests, RFQs, Quotations, ManufacturingRequests, SampleApprovals, ProductionUpdates, QCInspections, DemandPools, DemandPoolMembers, Orders, OrderItems, OrderEvents, Shipments, OrderReviews, Disputes, FinancialRecords, Financiers, FinancingRequests, FinancingInterests, FinancingTransactions, Settlements, DigitalProducts, PatternFiles, DigitalPurchases, CalculatorLogs, AffiliateAccounts, Referrals, Commissions, AffiliatePayouts, AffiliateCampaigns, CommunityPosts, CommunityComments, CommunityReactions, CommunityReports, MemberProfiles, CartItems, Notifications, AuditLogs, ContactInquiries, EmailVerifications, PasswordResets, SchemaMigrations.

*(Total: **70 tables** after migration `007`.)*
