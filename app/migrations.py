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


MIGRATIONS: list[tuple[str, str, Callable[[sqlite3.Connection], None]]] = [
    ("001", "add_user_token_version", _mig_001_user_token_version),
    ("002", "add_fk_and_query_indexes", _mig_002_fk_and_query_indexes),
    ("003", "add_demo_flags_and_audit_action_index", _mig_003_demo_flags_and_audit_indexes),
    ("004", "add_cart_and_order_reasons", _mig_004_cart_and_order_reasons),
    ("005", "add_financing_uniqueness_and_agreement_fields", _mig_005_financing_uniqueness),
    ("006", "add_affiliate_campaigns_and_member_profiles", _mig_006_affiliate_campaigns_and_community_profiles),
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
