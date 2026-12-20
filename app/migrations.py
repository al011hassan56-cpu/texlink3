"""Versioned SQLite Migrations for TEXLINK 3.0.

Tracks applied versions in `schema_migrations` and applies each migration
transactionally and idempotently without deleting or corrupting existing data.
"""

import sqlite3
from typing import Callable


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )


def _col_exists(conn: sqlite3.Connection, table: str, col: str) -> bool:
    return col in {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _mig_001_user_token_version(conn: sqlite3.Connection) -> None:
    if not _col_exists(conn, "users", "token_version"):
        conn.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1")


def _mig_002_fk_and_query_indexes(conn: sqlite3.Connection) -> None:
    index_statements = [
        "CREATE INDEX IF NOT EXISTS idx_catalog_org_pub ON catalog_items(org_id, is_public, category)",
        "CREATE INDEX IF NOT EXISTS idx_orders_stage_pay ON orders(commercial_stage, payment_status, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_orders_created_by ON orders(created_by)",
        "CREATE INDEX IF NOT EXISTS idx_order_events_order ON order_events(order_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_fin_records_order ON financial_records(order_id, payment_status)",
        "CREATE INDEX IF NOT EXISTS idx_fin_records_buyer_seller ON financial_records(buyer_org_id, seller_org_id)",
        "CREATE INDEX IF NOT EXISTS idx_fin_req_order_fin ON financing_requests(order_id, financier_id)",
        "CREATE INDEX IF NOT EXISTS idx_fin_req_orgs ON financing_requests(buyer_org_id, supplier_org_id)",
        "CREATE INDEX IF NOT EXISTS idx_fin_interests_req ON financing_interests(financing_request_id, financier_id)",
        "CREATE INDEX IF NOT EXISTS idx_fin_tx_req ON financing_transactions(financing_request_id)",
        "CREATE INDEX IF NOT EXISTS idx_settlements_req ON settlements(financing_request_id)",
        "CREATE INDEX IF NOT EXISTS idx_comm_order ON commissions(order_id)",
        "CREATE INDEX IF NOT EXISTS idx_referrals_aff ON referrals(affiliate_id, order_id)",
        "CREATE INDEX IF NOT EXISTS idx_payouts_aff_status ON affiliate_payouts(affiliate_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_comm_posts_author ON community_posts(author_user_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_comm_comments_author ON community_comments(author_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_comm_reports_post ON community_reports(post_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_logs(entity_type, entity_id)",
        "CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_logs(actor_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_proposals_sr ON commercial_proposals(service_request_id)",
        "CREATE INDEX IF NOT EXISTS idx_contracts_sr ON contracts(service_request_id)",
        "CREATE INDEX IF NOT EXISTS idx_email_ver_user ON email_verifications(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_pw_reset_user ON password_resets(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_org_inv_org ON organization_invitations(org_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_collab_from ON collaboration_requests(from_user_id, from_org_id)",
        "CREATE INDEX IF NOT EXISTS idx_calc_logs_user ON calculator_logs(user_id, calc_type)",
        "CREATE INDEX IF NOT EXISTS idx_dig_purchases_user ON digital_purchases(user_id, access_status)",
        "CREATE INDEX IF NOT EXISTS idx_pattern_files_prod ON pattern_files(digital_product_id, document_id)",
        "CREATE INDEX IF NOT EXISTS idx_orgs_directory ON organizations(is_active, account_status, org_type, governorate)",
    ]
    for stmt in index_statements:
        conn.execute(stmt)

    # Add UNIQUE(org_id, sku) only if no existing duplicates block it
    dup = conn.execute(
        "SELECT org_id, sku, COUNT(*) AS c FROM catalog_items GROUP BY org_id, sku HAVING c > 1 LIMIT 1"
    ).fetchone()
    if not dup:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_catalog_org_sku ON catalog_items(org_id, sku)")


def _mig_003_demo_flags_and_audit_indexes(conn: sqlite3.Connection) -> None:
    if not _col_exists(conn, "financial_records", "is_demo"):
        conn.execute("ALTER TABLE financial_records ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
    if not _col_exists(conn, "commissions", "is_demo"):
        conn.execute("ALTER TABLE commissions ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_action_created ON audit_logs(action, created_at)")


def _mig_004_cart_and_order_reasons(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            catalog_item_id INTEGER NOT NULL REFERENCES catalog_items(id) ON DELETE CASCADE,
            quantity REAL NOT NULL CHECK(quantity > 0),
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, catalog_item_id)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cart_user ON cart_items(user_id)")
    if not _col_exists(conn, "orders", "cancel_reason"):
        conn.execute("ALTER TABLE orders ADD COLUMN cancel_reason TEXT DEFAULT ''")
    if not _col_exists(conn, "orders", "reject_reason"):
        conn.execute("ALTER TABLE orders ADD COLUMN reject_reason TEXT DEFAULT ''")
    if not _col_exists(conn, "orders", "delivery_record_notes"):
        conn.execute("ALTER TABLE orders ADD COLUMN delivery_record_notes TEXT DEFAULT ''")
    if not _col_exists(conn, "orders", "delivered_at"):
        conn.execute("ALTER TABLE orders ADD COLUMN delivered_at TEXT")
    if not _col_exists(conn, "orders", "received_by_name"):
        conn.execute("ALTER TABLE orders ADD COLUMN received_by_name TEXT DEFAULT ''")


def _mig_005_financing_uniqueness(conn: sqlite3.Connection) -> None:
    if not _col_exists(conn, "financing_requests", "agreement_notes"):
        conn.execute("ALTER TABLE financing_requests ADD COLUMN agreement_notes TEXT DEFAULT ''")
    if not _col_exists(conn, "financing_requests", "approved_financier_share_pct"):
        conn.execute("ALTER TABLE financing_requests ADD COLUMN approved_financier_share_pct REAL")
    if not _col_exists(conn, "financing_requests", "approved_platform_fee_rate"):
        conn.execute("ALTER TABLE financing_requests ADD COLUMN approved_platform_fee_rate REAL")

    dup_stl = conn.execute(
        "SELECT financing_request_id, COUNT(*) AS c FROM settlements GROUP BY financing_request_id HAVING c > 1 LIMIT 1"
    ).fetchone()
    if not dup_stl:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_settlements_unique_req ON settlements(financing_request_id)")

    dup_fund = conn.execute(
        "SELECT financing_request_id, COUNT(*) AS c FROM financing_transactions WHERE tx_type = 'funding_recorded' GROUP BY financing_request_id HAVING c > 1 LIMIT 1"
    ).fetchone()
    if not dup_fund:
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_fin_tx_unique_funding ON financing_transactions(financing_request_id) WHERE tx_type = 'funding_recorded'"
        )


def _mig_006_affiliate_campaigns_and_community_profiles(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS affiliate_campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            catalog_item_id INTEGER REFERENCES catalog_items(id) ON DELETE SET NULL,
            commission_rate REAL NOT NULL CHECK(commission_rate >= 0 AND commission_rate <= 0.5),
            description TEXT DEFAULT '',
            starts_at TEXT DEFAULT '',
            ends_at TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('draft', 'active', 'paused', 'ended')),
            created_by INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS member_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            profile_type TEXT NOT NULL DEFAULT 'specialist' CHECK(profile_type IN ('student', 'graduate', 'specialist', 'recruiter', 'other')),
            university TEXT DEFAULT '',
            major TEXT DEFAULT '',
            graduation_year INTEGER,
            skills TEXT DEFAULT '',
            portfolio_url TEXT DEFAULT '',
            looking_for TEXT NOT NULL DEFAULT 'networking' CHECK(looking_for IN ('training', 'job', 'freelance', 'networking', 'hiring')),
            visibility TEXT NOT NULL DEFAULT 'authenticated' CHECK(visibility IN ('public', 'authenticated', 'private')),
            bio TEXT DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_aff_camp_status ON affiliate_campaigns(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_member_prof_vis ON member_profiles(visibility, profile_type)")
    dup_ref = conn.execute(
        "SELECT order_id, COUNT(*) AS c FROM referrals WHERE order_id IS NOT NULL GROUP BY order_id HAVING c > 1 LIMIT 1"
    ).fetchone()
    if not dup_ref:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_referrals_unique_order ON referrals(order_id) WHERE order_id IS NOT NULL")


def _mig_007_texlink2_enhancements(conn: sqlite3.Connection) -> None:
    # 1. Saved products, saved businesses, recently viewed
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            catalog_item_id INTEGER NOT NULL REFERENCES catalog_items(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, catalog_item_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_businesses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, org_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS recently_viewed_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            catalog_item_id INTEGER NOT NULL REFERENCES catalog_items(id) ON DELETE CASCADE,
            viewed_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, catalog_item_id)
        )
        """
    )

    # 2. Wholesale price tiers & quotation negotiations
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS product_price_tiers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            catalog_item_id INTEGER NOT NULL REFERENCES catalog_items(id) ON DELETE CASCADE,
            min_qty REAL NOT NULL CHECK(min_qty > 0),
            max_qty REAL,
            unit_price REAL NOT NULL CHECK(unit_price > 0),
            currency TEXT NOT NULL DEFAULT 'EGP',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS quotation_negotiations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quotation_id INTEGER NOT NULL REFERENCES quotations(id) ON DELETE CASCADE,
            sender_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            proposed_unit_price REAL NOT NULL CHECK(proposed_unit_price > 0),
            proposed_lead_time_days INTEGER,
            message TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'rejected', 'countered')),
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    if not _col_exists(conn, "quotations", "expires_at"):
        conn.execute("ALTER TABLE quotations ADD COLUMN expires_at TEXT")

    # 3. Enhanced Manufacturing (CMT / FOB specs)
    if not _col_exists(conn, "manufacturing_requests", "service_mode"):
        conn.execute("ALTER TABLE manufacturing_requests ADD COLUMN service_mode TEXT NOT NULL DEFAULT 'CMT'")
    if not _col_exists(conn, "manufacturing_requests", "colors_spec"):
        conn.execute("ALTER TABLE manufacturing_requests ADD COLUMN colors_spec TEXT DEFAULT ''")
    if not _col_exists(conn, "manufacturing_requests", "sizes_spec"):
        conn.execute("ALTER TABLE manufacturing_requests ADD COLUMN sizes_spec TEXT DEFAULT ''")
    if not _col_exists(conn, "manufacturing_requests", "target_delivery_date"):
        conn.execute("ALTER TABLE manufacturing_requests ADD COLUMN target_delivery_date TEXT DEFAULT ''")

    # 4. Formal company verification requests
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS verification_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            submitted_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            document_ids_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'under_review', 'approved', 'rejected')),
            reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            review_notes TEXT DEFAULT '',
            reviewed_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 5. Order-specific messages & notification preferences
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS order_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            sender_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            message TEXT NOT NULL,
            attachment_document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS notification_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            email_enabled INTEGER NOT NULL DEFAULT 1,
            order_updates INTEGER NOT NULL DEFAULT 1,
            quote_updates INTEGER NOT NULL DEFAULT 1,
            inquiry_updates INTEGER NOT NULL DEFAULT 1,
            message_updates INTEGER NOT NULL DEFAULT 1,
            whatsapp_enabled INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 6. Monetization foundation (DISABLED billing by default — zero automatic charges!)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS subscription_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name_ar TEXT NOT NULL,
            monthly_price_egp REAL NOT NULL DEFAULT 0 CHECK(monthly_price_egp >= 0),
            max_products INTEGER NOT NULL DEFAULT 10,
            featured_slots INTEGER NOT NULL DEFAULT 0,
            commission_rate REAL NOT NULL DEFAULT 0.025,
            features_json TEXT NOT NULL DEFAULT '[]',
            is_active INTEGER NOT NULL DEFAULT 1,
            billing_enabled INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS company_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            plan_code TEXT NOT NULL REFERENCES subscription_plans(code),
            status TEXT NOT NULL DEFAULT 'inactive' CHECK(status IN ('inactive', 'trial', 'active', 'expired', 'cancelled')),
            starts_at TEXT DEFAULT '',
            ends_at TEXT DEFAULT '',
            billing_enabled INTEGER NOT NULL DEFAULT 0,
            notes TEXT DEFAULT '',
            updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(org_id)
        )
        """
    )

    # Indexes
    for stmt in (
        "CREATE INDEX IF NOT EXISTS idx_saved_prod_user ON saved_products(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_saved_biz_user ON saved_businesses(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_recent_prod_user ON recently_viewed_products(user_id, viewed_at)",
        "CREATE INDEX IF NOT EXISTS idx_price_tiers_item ON product_price_tiers(catalog_item_id, min_qty)",
        "CREATE INDEX IF NOT EXISTS idx_quote_neg_qid ON quotation_negotiations(quotation_id)",
        "CREATE INDEX IF NOT EXISTS idx_ver_req_org ON verification_requests(org_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_ord_msg_order ON order_messages(order_id, created_at)",
    ):
        conn.execute(stmt)

    # Seed template monetization plans with billing_enabled=0 (no automatic charges)
    seed_plans = [
        ("starter", "الباقة الأساسية (مجانية)", 0, 15, 0, 0.025, '["ملف شركة أساسي","عرض حتى 15 منتج","استقبال طلبات التعاون"]'),
        ("business", "باقة الأعمال (غير مفعّلة للفوترة)", 0, 100, 3, 0.02, '["شارة تميز بعد المراجعة","أولوية في البحث","حتى 100 منتج"]'),
        ("enterprise", "الباقة المؤسسية (غير مفعّلة للفوترة)", 0, 1000, 10, 0.015, '["إدارة حساب مخصصة","تقارير تحليلية متقدمة","ظهور مميز"]'),
    ]
    for code, name_ar, price, max_p, slots, comm, feats in seed_plans:
        conn.execute(
            """
            INSERT OR IGNORE INTO subscription_plans
                (code, name_ar, monthly_price_egp, max_products, featured_slots, commission_rate, features_json, is_active, billing_enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0)
            """,
            (code, name_ar, price, max_p, slots, comm, feats),
        )


MIGRATIONS: list[tuple[str, str, Callable[[sqlite3.Connection], None]]] = [
    ("001", "add_user_token_version", _mig_001_user_token_version),
    ("002", "add_fk_and_query_indexes", _mig_002_fk_and_query_indexes),
    ("003", "add_demo_flags_and_audit_action_index", _mig_003_demo_flags_and_audit_indexes),
    ("004", "add_cart_and_order_reasons", _mig_004_cart_and_order_reasons),
    ("005", "add_financing_uniqueness_and_agreement_fields", _mig_005_financing_uniqueness),
    ("006", "add_affiliate_campaigns_and_member_profiles", _mig_006_affiliate_campaigns_and_community_profiles),
    ("007", "add_texlink2_enhancements", _mig_007_texlink2_enhancements),
]


def run_migrations(conn: sqlite3.Connection) -> list[str]:
    _ensure_migrations_table(conn)
    applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    newly_applied: list[str] = []
    for version, name, fn in MIGRATIONS:
        if version in applied:
            continue
        fn(conn)
        conn.execute(
            "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
            (version, name),
        )
        newly_applied.append(f"{version}_{name}")
    return newly_applied
