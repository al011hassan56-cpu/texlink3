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


def _mig_008_master_control_center(conn: sqlite3.Connection) -> None:
    """TEXLINK Master Control Center — DEMO Order Financing, Dynamic Market, Wallet, Ledger, Risk, Settlement & Audit."""

    # 1. Global market & pricing engine settings (single row id=1)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_market_settings (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            market_open INTEGER NOT NULL DEFAULT 1,
            pricing_mode TEXT NOT NULL DEFAULT 'manual' CHECK(pricing_mode IN ('automatic', 'manual')),
            default_platform_fee_rate REAL NOT NULL DEFAULT 0.025 CHECK(default_platform_fee_rate >= 0 AND default_platform_fee_rate <= 0.5),
            default_trading_fee_rate REAL NOT NULL DEFAULT 0.005 CHECK(default_trading_fee_rate >= 0 AND default_trading_fee_rate <= 0.2),
            max_upside_pct REAL NOT NULL DEFAULT 40.0,
            max_downside_pct REAL NOT NULL DEFAULT 60.0,
            delay_impact_pct REAL NOT NULL DEFAULT -2.0,
            cost_overrun_impact_pct REAL NOT NULL DEFAULT -3.0,
            completion_bonus_pct REAL NOT NULL DEFAULT 5.0,
            delivery_bonus_pct REAL NOT NULL DEFAULT 4.0,
            settlement_rule TEXT NOT NULL DEFAULT 'proportional_by_net_collection',
            risk_delay_days INTEGER NOT NULL DEFAULT 7,
            risk_cost_variance_pct REAL NOT NULL DEFAULT 10.0,
            is_demo INTEGER NOT NULL DEFAULT 1,
            updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute("INSERT OR IGNORE INTO demo_market_settings (id) VALUES (1)")

    # 2. Demo order financing & market listing linked to existing orders(id)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_order_listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER UNIQUE REFERENCES orders(id) ON DELETE SET NULL,
            ticker TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            factory_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            product_specs TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            financing_target REAL NOT NULL DEFAULT 0 CHECK(financing_target >= 0),
            financing_raised REAL NOT NULL DEFAULT 0 CHECK(financing_raised >= 0),
            total_units INTEGER NOT NULL DEFAULT 1 CHECK(total_units > 0),
            units_sold INTEGER NOT NULL DEFAULT 0 CHECK(units_sold >= 0),
            initial_unit_price REAL NOT NULL CHECK(initial_unit_price > 0),
            current_unit_price REAL NOT NULL CHECK(current_unit_price > 0),
            target_unit_price REAL NOT NULL CHECK(target_unit_price > 0),
            high_price REAL NOT NULL CHECK(high_price > 0),
            low_price REAL NOT NULL CHECK(low_price > 0),
            trading_volume REAL NOT NULL DEFAULT 0 CHECK(trading_volume >= 0),
            platform_fee_rate REAL NOT NULL DEFAULT 0.025 CHECK(platform_fee_rate >= 0),
            estimated_cost REAL NOT NULL DEFAULT 0 CHECK(estimated_cost >= 0),
            actual_cost REAL NOT NULL DEFAULT 0 CHECK(actual_cost >= 0),
            collected_amount REAL NOT NULL DEFAULT 0 CHECK(collected_amount >= 0),
            start_date TEXT DEFAULT '',
            end_date TEXT DEFAULT '',
            financing_open INTEGER NOT NULL DEFAULT 0,
            approval_status TEXT NOT NULL DEFAULT 'pending' CHECK(approval_status IN ('pending', 'approved', 'rejected')),
            trading_status TEXT NOT NULL DEFAULT 'paused' CHECK(trading_status IN ('active', 'paused', 'trading_suspended', 'settled', 'archived')),
            order_state TEXT NOT NULL DEFAULT 'draft' CHECK(order_state IN ('draft', 'open_financing', 'in_production', 'delayed', 'defaulted', 'delivered', 'settled', 'archived')),
            is_visible INTEGER NOT NULL DEFAULT 1,
            is_archived INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 1,
            risk_level TEXT NOT NULL DEFAULT 'low' CHECK(risk_level IN ('low', 'medium', 'high', 'critical')),
            risk_notes TEXT DEFAULT '',
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 3. Production milestones per listing
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_order_milestones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES demo_order_listings(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            weight_pct REAL NOT NULL DEFAULT 0 CHECK(weight_pct >= 0 AND weight_pct <= 100),
            due_date TEXT DEFAULT '',
            proof_url TEXT DEFAULT '',
            proof_notes TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'submitted', 'approved', 'rejected', 'reopened')),
            is_delayed INTEGER NOT NULL DEFAULT 0,
            delay_days INTEGER NOT NULL DEFAULT 0 CHECK(delay_days >= 0),
            delay_reason TEXT DEFAULT '',
            price_impact_applied INTEGER NOT NULL DEFAULT 0,
            approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            approved_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 4. Demo Wallets & Holdings (linked to existing users)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_wallets (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            demo_cash_balance REAL NOT NULL DEFAULT 0 CHECK(demo_cash_balance >= 0),
            reserved_cash REAL NOT NULL DEFAULT 0 CHECK(reserved_cash >= 0),
            realized_pnl REAL NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_holdings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            listing_id INTEGER NOT NULL REFERENCES demo_order_listings(id) ON DELETE CASCADE,
            owned_units INTEGER NOT NULL DEFAULT 0 CHECK(owned_units >= 0),
            reserved_units INTEGER NOT NULL DEFAULT 0 CHECK(reserved_units >= 0),
            avg_cost REAL NOT NULL DEFAULT 0 CHECK(avg_cost >= 0),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, listing_id)
        )
        """
    )

    # 5. IMMUTABLE Demo Ledger (append-only enforced via SQLite triggers!)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            listing_id INTEGER REFERENCES demo_order_listings(id) ON DELETE SET NULL,
            entry_type TEXT NOT NULL CHECK(entry_type IN (
                'opening_grant', 'admin_credit', 'admin_debit',
                'trade_reserve', 'trade_release', 'trade_buy', 'trade_sell',
                'platform_fee', 'trading_fee', 'settlement_payout', 'pnl_adjustment'
            )),
            amount REAL NOT NULL,
            units_delta INTEGER NOT NULL DEFAULT 0,
            balance_after REAL NOT NULL DEFAULT 0,
            reason TEXT NOT NULL,
            reference_type TEXT DEFAULT '',
            reference_id TEXT DEFAULT '',
            actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            is_demo INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_demo_ledger_no_update
        BEFORE UPDATE ON demo_ledger
        BEGIN
            SELECT RAISE(ABORT, 'demo_ledger is immutable');
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_demo_ledger_no_delete
        BEFORE DELETE ON demo_ledger
        BEGIN
            SELECT RAISE(ABORT, 'demo_ledger is immutable');
        END;
        """
    )

    # 6. Demo Trades (executed trades cannot be altered or deleted!)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_code TEXT NOT NULL UNIQUE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            listing_id INTEGER NOT NULL REFERENCES demo_order_listings(id) ON DELETE CASCADE,
            side TEXT NOT NULL CHECK(side IN ('buy', 'sell')),
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            price REAL NOT NULL CHECK(price > 0),
            gross_amount REAL NOT NULL CHECK(gross_amount > 0),
            fee_amount REAL NOT NULL DEFAULT 0 CHECK(fee_amount >= 0),
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'executed', 'cancelled')),
            executed_at TEXT,
            cancelled_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            cancelled_at TEXT,
            cancel_reason TEXT DEFAULT '',
            is_demo INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_demo_trades_no_delete_executed
        BEFORE DELETE ON demo_trades
        WHEN OLD.status = 'executed'
        BEGIN
            SELECT RAISE(ABORT, 'executed demo_trades cannot be deleted');
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_demo_trades_no_update_executed
        BEFORE UPDATE ON demo_trades
        WHEN OLD.status = 'executed'
        BEGIN
            SELECT RAISE(ABORT, 'executed demo_trades cannot be modified');
        END;
        """
    )

    # 7. Pricing Engine change proposals & history
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_price_changes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES demo_order_listings(id) ON DELETE CASCADE,
            old_price REAL NOT NULL,
            new_price REAL NOT NULL CHECK(new_price > 0),
            mode TEXT NOT NULL CHECK(mode IN ('automatic', 'manual')),
            status TEXT NOT NULL DEFAULT 'pending_review' CHECK(status IN ('applied', 'pending_review', 'rejected')),
            reason TEXT NOT NULL,
            actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            decided_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 8. Settlements
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_settlements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL UNIQUE REFERENCES demo_order_listings(id) ON DELETE CASCADE,
            total_units INTEGER NOT NULL,
            gross_collected REAL NOT NULL,
            actual_cost REAL NOT NULL,
            platform_fee REAL NOT NULL,
            net_distributable REAL NOT NULL,
            payout_per_unit REAL NOT NULL,
            simulated_pnl REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'approved', 'settled')),
            notes TEXT DEFAULT '',
            reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            settled_at TEXT,
            is_demo INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 9. Isolated Simulation Lab runs (NEVER touches real orders/wallets/ledger)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS demo_simulation_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scenario_key TEXT NOT NULL,
            label TEXT NOT NULL,
            inputs_json TEXT NOT NULL,
            results_json TEXT NOT NULL,
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 10. IMMUTABLE Master Admin Audit Log (append-only enforced via triggers!)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS master_audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            actor_email TEXT NOT NULL,
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT DEFAULT '',
            before_json TEXT DEFAULT '{}',
            after_json TEXT DEFAULT '{}',
            reason TEXT DEFAULT '',
            approved INTEGER NOT NULL DEFAULT 1,
            is_demo INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_master_audit_no_update
        BEFORE UPDATE ON master_audit_logs
        BEGIN
            SELECT RAISE(ABORT, 'master_audit_logs is immutable');
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_master_audit_no_delete
        BEFORE DELETE ON master_audit_logs
        BEGIN
            SELECT RAISE(ABORT, 'master_audit_logs is immutable');
        END;
        """
    )

    # Grant admin/super_admin role if texlink108@gmail.com already exists (never invents a password)
    conn.execute(
        """
        UPDATE users SET platform_role = 'admin', account_type = 'super_admin'
        WHERE lower(email) = 'texlink108@gmail.com'
        """
    )

    for stmt in (
        "CREATE INDEX IF NOT EXISTS idx_demo_listings_status ON demo_order_listings(order_state, trading_status)",
        "CREATE INDEX IF NOT EXISTS idx_demo_milestones_listing ON demo_order_milestones(listing_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_demo_ledger_user ON demo_ledger(user_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_demo_trades_listing ON demo_trades(listing_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_demo_price_changes_listing ON demo_price_changes(listing_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_master_audit_created ON master_audit_logs(created_at)",
    ):
        conn.execute(stmt)


def _mig_009_texlink4_platform(conn: sqlite3.Connection) -> None:
    # 1. Enrich individual member_profiles for full professional profiles
    for col_def in (
        "headline TEXT DEFAULT ''",
        "job_title TEXT DEFAULT ''",
        "company_name TEXT DEFAULT ''",
        "location TEXT DEFAULT ''",
        "cover_url TEXT DEFAULT ''",
        "experience_json TEXT DEFAULT '[]'",
        "open_to TEXT DEFAULT ''",
        "is_featured INTEGER NOT NULL DEFAULT 0",
    ):
        col_name = col_def.split()[0]
        if not _col_exists(conn, "member_profiles", col_name):
            conn.execute(f"ALTER TABLE member_profiles ADD COLUMN {col_def}")

    # 2. Enrich community_posts for rich social feed (media, groups, reposts, visibility)
    for col_def in (
        "post_type TEXT NOT NULL DEFAULT 'update'",
        "media_url TEXT DEFAULT ''",
        "media_type TEXT DEFAULT ''",
        "group_id INTEGER",
        "original_post_id INTEGER",
        "visibility TEXT NOT NULL DEFAULT 'public'",
        "shares_count INTEGER NOT NULL DEFAULT 0",
        "saves_count INTEGER NOT NULL DEFAULT 0",
    ):
        col_name = col_def.split()[0]
        if not _col_exists(conn, "community_posts", col_name):
            conn.execute(f"ALTER TABLE community_posts ADD COLUMN {col_def}")

    if not _col_exists(conn, "community_comments", "parent_comment_id"):
        conn.execute("ALTER TABLE community_comments ADD COLUMN parent_comment_id INTEGER")

    # 3. Saved social posts
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, post_id)
        )
        """
    )

    # 4. Professional Connections (mutual accept flow)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_connections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            requester_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'declined', 'blocked')),
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            responded_at TEXT,
            UNIQUE(requester_id, recipient_id)
        )
        """
    )

    # 5. Follows (users following users or organizations)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS follows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            follower_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            target_type TEXT NOT NULL CHECK(target_type IN ('user', 'org')),
            target_id INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(follower_user_id, target_type, target_id)
        )
        """
    )

    # 6. Direct 1-to-1 Messaging
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS dm_conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_a_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            user_b_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            last_message_at TEXT NOT NULL DEFAULT (datetime('now')),
            last_message_preview TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_a_id, user_b_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS dm_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL REFERENCES dm_conversations(id) ON DELETE CASCADE,
            sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            attachment_doc_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            read_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 7. Professional Industry Groups
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS social_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL DEFAULT 'general',
            description TEXT DEFAULT '',
            rules TEXT DEFAULT '',
            cover_url TEXT DEFAULT '',
            privacy TEXT NOT NULL DEFAULT 'public' CHECK(privacy IN ('public', 'private')),
            created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            members_count INTEGER NOT NULL DEFAULT 1,
            posts_count INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS social_group_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL REFERENCES social_groups(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL DEFAULT 'member' CHECK(role IN ('admin', 'moderator', 'member')),
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('pending', 'active', 'banned')),
            joined_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(group_id, user_id)
        )
        """
    )

    # 8. Industry Media (News, Reports, Trends, Case Studies)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS media_articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            summary TEXT DEFAULT '',
            content TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'news' CHECK(category IN ('news', 'report', 'trend', 'case_study', 'interview', 'video')),
            cover_url TEXT DEFAULT '',
            external_media_url TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            author_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            author_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'pending_review' CHECK(status IN ('draft', 'pending_review', 'published', 'archived', 'rejected')),
            is_featured INTEGER NOT NULL DEFAULT 0,
            views_count INTEGER NOT NULL DEFAULT 0,
            likes_count INTEGER NOT NULL DEFAULT 0,
            published_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS media_bookmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            article_id INTEGER NOT NULL REFERENCES media_articles(id) ON DELETE CASCADE,
            is_like INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, article_id, is_like)
        )
        """
    )

    # 9. TEXLINK Academy (Courses, Lessons, Enrollments, Certificates)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS academy_courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'manufacturing',
            level TEXT NOT NULL DEFAULT 'beginner' CHECK(level IN ('beginner', 'intermediate', 'advanced')),
            summary TEXT DEFAULT '',
            description TEXT DEFAULT '',
            cover_url TEXT DEFAULT '',
            instructor_name TEXT DEFAULT '',
            instructor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            duration_minutes INTEGER NOT NULL DEFAULT 60,
            status TEXT NOT NULL DEFAULT 'published' CHECK(status IN ('draft', 'published', 'archived')),
            is_featured INTEGER NOT NULL DEFAULT 0,
            enrollments_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS academy_lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL REFERENCES academy_courses(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL DEFAULT 1,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            video_url TEXT DEFAULT '',
            duration_minutes INTEGER NOT NULL DEFAULT 10,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS academy_enrollments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL REFERENCES academy_courses(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            progress_pct INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'completed')),
            certificate_code TEXT,
            enrolled_at TEXT NOT NULL DEFAULT (datetime('now')),
            completed_at TEXT,
            UNIQUE(course_id, user_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS academy_lesson_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            enrollment_id INTEGER NOT NULL REFERENCES academy_enrollments(id) ON DELETE CASCADE,
            lesson_id INTEGER NOT NULL REFERENCES academy_lessons(id) ON DELETE CASCADE,
            completed_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(enrollment_id, lesson_id)
        )
        """
    )

    # 10. Unified Individual & Company Verification Center
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS v4_verification_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_type TEXT NOT NULL CHECK(subject_type IN ('user', 'org')),
            subject_id INTEGER NOT NULL,
            requested_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            tier TEXT NOT NULL DEFAULT 'standard' CHECK(tier IN ('standard', 'business', 'enterprise')),
            notes TEXT DEFAULT '',
            document_ids_json TEXT DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'under_review', 'approved', 'rejected')),
            reviewer_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            reviewer_notes TEXT DEFAULT '',
            reviewed_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 11. Advertising & Sponsorship Campaigns
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ad_campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            headline TEXT NOT NULL,
            body_text TEXT DEFAULT '',
            cta_label TEXT DEFAULT 'عرض التفاصيل',
            target_url TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            placement TEXT NOT NULL DEFAULT 'feed' CHECK(placement IN ('feed', 'directory', 'market', 'sidebar')),
            target_roles TEXT DEFAULT '',
            target_governorate TEXT DEFAULT '',
            budget_egp REAL NOT NULL DEFAULT 0 CHECK(budget_egp >= 0),
            billing_note TEXT DEFAULT 'فوترة مباشرة خارج المنصة (لا توجد بوابة دفع مفعلة)',
            start_date TEXT DEFAULT '',
            end_date TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending_review' CHECK(status IN ('draft', 'pending_review', 'active', 'paused', 'rejected', 'completed')),
            impressions_count INTEGER NOT NULL DEFAULT 0,
            clicks_count INTEGER NOT NULL DEFAULT 0,
            approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            admin_notes TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ad_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER NOT NULL REFERENCES ad_campaigns(id) ON DELETE CASCADE,
            event_type TEXT NOT NULL CHECK(event_type IN ('impression', 'click')),
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            placement TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 12. Discovery / AI Query Logs (for analytics)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS discovery_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            query_text TEXT NOT NULL,
            scope TEXT NOT NULL DEFAULT 'all',
            intent_detected TEXT DEFAULT '',
            results_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # Indexes
    for stmt in (
        "CREATE INDEX IF NOT EXISTS idx_saved_posts_user ON saved_posts(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_conn_users ON user_connections(requester_id, recipient_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_follows_target ON follows(target_type, target_id)",
        "CREATE INDEX IF NOT EXISTS idx_follows_follower ON follows(follower_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_dm_conv_users ON dm_conversations(user_a_id, user_b_id)",
        "CREATE INDEX IF NOT EXISTS idx_dm_msg_conv ON dm_messages(conversation_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_groups_cat ON social_groups(category, is_active)",
        "CREATE INDEX IF NOT EXISTS idx_group_members_user ON social_group_members(user_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_media_status ON media_articles(status, category, is_featured)",
        "CREATE INDEX IF NOT EXISTS idx_academy_status ON academy_courses(status, category)",
        "CREATE INDEX IF NOT EXISTS idx_ver_req_status ON v4_verification_requests(status, subject_type)",
        "CREATE INDEX IF NOT EXISTS idx_ads_status_place ON ad_campaigns(status, placement)",
        "CREATE INDEX IF NOT EXISTS idx_posts_group ON community_posts(group_id, status)",
    ):
        conn.execute(stmt)


def _mig_010_texlink4_master(conn: sqlite3.Connection) -> None:
    # 1. Views counter on community_posts + edit/pin support
    if not _col_exists(conn, "community_posts", "views_count"):
        conn.execute("ALTER TABLE community_posts ADD COLUMN views_count INTEGER NOT NULL DEFAULT 0")

    # 2. Polls inside feed posts
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS post_polls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL UNIQUE REFERENCES community_posts(id) ON DELETE CASCADE,
            question TEXT NOT NULL,
            expires_at TEXT,
            total_votes INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS poll_options (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            poll_id INTEGER NOT NULL REFERENCES post_polls(id) ON DELETE CASCADE,
            option_text TEXT NOT NULL,
            votes_count INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS poll_votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            poll_id INTEGER NOT NULL REFERENCES post_polls(id) ON DELETE CASCADE,
            option_id INTEGER NOT NULL REFERENCES poll_options(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(poll_id, user_id)
        )
        """
    )

    # 3. User Blocks (privacy & abuse prevention)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_blocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            blocker_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            blocked_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            reason TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(blocker_user_id, blocked_user_id)
        )
        """
    )

    # 4. Unified Reports & Moderation Queue
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS v4_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reporter_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            target_type TEXT NOT NULL CHECK(target_type IN ('post', 'comment', 'user', 'company', 'group', 'event', 'message', 'article')),
            target_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            details TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'reviewed', 'action_taken', 'dismissed')),
            moderator_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            moderator_notes TEXT DEFAULT '',
            action_taken TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            resolved_at TEXT
        )
        """
    )

    # 5. Business Inquiries (discovery-only, no payment/order execution)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS business_inquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            target_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            listing_type TEXT NOT NULL DEFAULT 'company' CHECK(listing_type IN ('company', 'product', 'service')),
            listing_id INTEGER,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            contact_email TEXT DEFAULT '',
            contact_phone TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new', 'read', 'replied', 'closed')),
            reply_text TEXT DEFAULT '',
            replied_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            replied_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 6. Industry Events & Registrations
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            event_type TEXT NOT NULL DEFAULT 'networking' CHECK(event_type IN ('trade_event', 'exhibition', 'workshop', 'webinar', 'networking', 'training', 'conference')),
            mode TEXT NOT NULL DEFAULT 'offline' CHECK(mode IN ('online', 'offline', 'hybrid')),
            description TEXT DEFAULT '',
            location TEXT DEFAULT '',
            governorate TEXT DEFAULT '',
            meeting_url TEXT DEFAULT '',
            cover_url TEXT DEFAULT '',
            start_datetime TEXT NOT NULL,
            end_datetime TEXT DEFAULT '',
            capacity INTEGER NOT NULL DEFAULT 100 CHECK(capacity > 0),
            registered_count INTEGER NOT NULL DEFAULT 0,
            organizer_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            organizer_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'published' CHECK(status IN ('draft', 'published', 'cancelled', 'completed')),
            is_featured INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS event_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'registered' CHECK(status IN ('registered', 'attended', 'cancelled')),
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(event_id, user_id)
        )
        """
    )

    # 7. User Onboarding Preferences & Privacy Settings
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            language TEXT NOT NULL DEFAULT 'ar' CHECK(language IN ('ar', 'en')),
            interests_json TEXT DEFAULT '[]',
            industries_json TEXT DEFAULT '[]',
            profile_visibility TEXT NOT NULL DEFAULT 'public' CHECK(profile_visibility IN ('public', 'authenticated', 'private')),
            show_email INTEGER NOT NULL DEFAULT 0,
            show_phone INTEGER NOT NULL DEFAULT 0,
            allow_dm_from TEXT NOT NULL DEFAULT 'everyone' CHECK(allow_dm_from IN ('everyone', 'connections')),
            onboarding_completed INTEGER NOT NULL DEFAULT 0,
            deletion_requested INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # 8. Account & Platform Analytics Events (sanitized, no private DM text)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS analytics_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            event_name TEXT NOT NULL,
            entity_type TEXT DEFAULT '',
            entity_id INTEGER,
            meta_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    # Indexes
    for stmt in (
        "CREATE INDEX IF NOT EXISTS idx_poll_votes_poll ON poll_votes(poll_id)",
        "CREATE INDEX IF NOT EXISTS idx_user_blocks_blocker ON user_blocks(blocker_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_v4_reports_status ON v4_reports(status, target_type)",
        "CREATE INDEX IF NOT EXISTS idx_biz_inq_org ON business_inquiries(target_org_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_biz_inq_sender ON business_inquiries(sender_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_events_status_date ON events(status, start_datetime)",
        "CREATE INDEX IF NOT EXISTS idx_event_regs_user ON event_registrations(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_analytics_name_date ON analytics_events(event_name, created_at)",
    ):
        conn.execute(stmt)


def _add_col_if_missing(conn: sqlite3.Connection, table: str, column: str, col_ddl: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_ddl}")


def _mig_011_texlink4_growth_engine(conn: sqlite3.Connection) -> None:
    """TEXLINK 4.0 Community Seeding, Real Acquisition, Referral & Growth Engine (Strictly Ethical)."""
    _add_col_if_missing(
        conn, "users", "identity_type",
        "TEXT NOT NULL DEFAULT 'real_user' CHECK(identity_type IN ('real_user', 'official_editorial', 'community_manager', 'test_account'))",
    )
    _add_col_if_missing(conn, "users", "acquisition_source", "TEXT DEFAULT 'organic'")
    _add_col_if_missing(conn, "users", "campaign_code", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "users", "referred_by_user_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL")

    _add_col_if_missing(conn, "community_posts", "is_official", "INTEGER NOT NULL DEFAULT 0")
    _add_col_if_missing(conn, "community_posts", "campaign_code", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "community_posts", "editorial_type", "TEXT DEFAULT ''")

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            audience_slug TEXT NOT NULL,
            name TEXT NOT NULL,
            target_role TEXT NOT NULL DEFAULT 'regular_user',
            channel TEXT NOT NULL DEFAULT 'organic',
            value_prop_ar TEXT DEFAULT '',
            value_prop_en TEXT DEFAULT '',
            first_action_prompt TEXT DEFAULT '',
            recommended_group_cat TEXT DEFAULT '',
            followup_message TEXT DEFAULT '',
            budget_egp REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('draft', 'active', 'paused', 'completed')),
            starts_at TEXT DEFAULT '',
            ends_at TEXT DEFAULT '',
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_invitations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            inviter_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            invite_type TEXT NOT NULL DEFAULT 'personal' CHECK(invite_type IN ('personal', 'company', 'team', 'campaign')),
            campaign_code TEXT DEFAULT '',
            label TEXT DEFAULT '',
            max_uses INTEGER NOT NULL DEFAULT 100,
            uses_count INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            expires_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_referral_attributions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invitation_id INTEGER REFERENCES growth_invitations(id) ON DELETE SET NULL,
            referral_code TEXT NOT NULL,
            inviter_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            invited_user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            campaign_code TEXT DEFAULT '',
            signup_ip_hash TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending_verification' CHECK(status IN ('pending_verification', 'verified', 'rejected_abuse')),
            abuse_reason TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            verified_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_scheduled_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            author_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
            editorial_type TEXT NOT NULL DEFAULT 'discussion' CHECK(editorial_type IN (
                'discussion', 'education', 'company_intro', 'question', 'market_observation',
                'interview', 'product_discovery', 'poll', 'announcement', 'challenge', 'founder_update'
            )),
            category TEXT NOT NULL DEFAULT 'discussion',
            target_audience TEXT DEFAULT 'all',
            title TEXT DEFAULT '',
            content TEXT NOT NULL,
            poll_options_json TEXT DEFAULT '[]',
            tags TEXT DEFAULT '',
            media_url TEXT DEFAULT '',
            campaign_code TEXT DEFAULT '',
            group_id INTEGER REFERENCES social_groups(id) ON DELETE SET NULL,
            is_official INTEGER NOT NULL DEFAULT 1,
            is_pinned INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'scheduled', 'published', 'cancelled')),
            scheduled_for TEXT,
            published_post_id INTEGER REFERENCES community_posts(id) ON DELETE SET NULL,
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            published_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_content_calendar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day_number INTEGER NOT NULL DEFAULT 1,
            week_number INTEGER NOT NULL DEFAULT 1,
            pillar TEXT NOT NULL CHECK(pillar IN (
                'industry_education', 'market_intelligence', 'community_discussions',
                'business_discovery', 'product_education'
            )),
            platform TEXT NOT NULL DEFAULT 'TEXLINK',
            target_audience TEXT DEFAULT 'all',
            hook TEXT NOT NULL,
            caption TEXT NOT NULL,
            creative_direction TEXT DEFAULT '',
            cta TEXT DEFAULT '',
            hashtags TEXT DEFAULT '',
            destination_link TEXT DEFAULT '/',
            campaign_code TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned', 'ready', 'published', 'skipped')),
            scheduled_date TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_expert_outreach (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contact_name TEXT NOT NULL,
            role_title TEXT DEFAULT '',
            org_name TEXT DEFAULT '',
            segment TEXT DEFAULT 'factory',
            channel TEXT DEFAULT 'linkedin',
            contact_ref TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'identified' CHECK(status IN ('identified', 'contacted', 'interested', 'joined', 'declined', 'active_contributor')),
            owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            notes TEXT DEFAULT '',
            next_followup_date TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_experiments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            hypothesis TEXT NOT NULL,
            target_segment TEXT DEFAULT 'all',
            channel TEXT DEFAULT 'organic',
            expected_outcome TEXT DEFAULT '',
            budget_egp REAL NOT NULL DEFAULT 0,
            duration_days INTEGER NOT NULL DEFAULT 14,
            primary_kpi TEXT NOT NULL DEFAULT 'verified_registrations',
            baseline_value TEXT DEFAULT '',
            actual_result TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned', 'running', 'completed', 'stopped')),
            decision TEXT NOT NULL DEFAULT 'pending' CHECK(decision IN ('pending', 'scale', 'iterate', 'kill')),
            campaign_code TEXT DEFAULT '',
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS growth_discussion_insights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
            summary_text TEXT NOT NULL,
            is_highlighted INTEGER NOT NULL DEFAULT 1,
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    for stmt in (
        "CREATE INDEX IF NOT EXISTS idx_growth_inv_user ON growth_invitations(inviter_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_growth_inv_code ON growth_invitations(code)",
        "CREATE INDEX IF NOT EXISTS idx_growth_ref_inviter ON growth_referral_attributions(inviter_user_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_growth_ref_campaign ON growth_referral_attributions(campaign_code)",
        "CREATE INDEX IF NOT EXISTS idx_growth_sched_status ON growth_scheduled_posts(status, scheduled_for)",
        "CREATE INDEX IF NOT EXISTS idx_growth_cal_week ON growth_content_calendar(week_number, day_number)",
        "CREATE INDEX IF NOT EXISTS idx_growth_exp_status ON growth_experiments(status)",
        "CREATE INDEX IF NOT EXISTS idx_users_campaign ON users(campaign_code)",
        "CREATE INDEX IF NOT EXISTS idx_users_acq_src ON users(acquisition_source)",
    ):
        conn.execute(stmt)


def _mig_012_conversion_order_fields(conn: sqlite3.Connection) -> None:
    """Non-destructive conversion, A/B testing & UTM attribution fields on service_requests."""
    _add_col_if_missing(conn, "service_requests", "attachment_doc_id", "INTEGER REFERENCES documents(id) ON DELETE SET NULL")
    _add_col_if_missing(conn, "service_requests", "ab_variant", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "service_requests", "utm_source", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "service_requests", "utm_campaign", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "service_requests", "utm_content", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "service_requests", "visitor_id", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "service_requests", "idempotency_key", "TEXT DEFAULT ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_srv_req_ab ON service_requests(ab_variant, business_unit, status)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_srv_req_idem ON service_requests(idempotency_key) WHERE idempotency_key != ''")


def _mig_013_enterprise_admin_rbac(conn: sqlite3.Connection) -> None:
    """Enterprise Admin Control Center RBAC roles, granular permissions, and default non-secret settings."""
    ent_roles = [
        ("content_manager", "مدير المحتوى والمجتمع", "إدارة المنشورات والتعليقات والمجتمعات والمقالات والفعاليات والبلاغات"),
        ("verification_manager", "مدير التوثيق", "مراجعة وتوثيق حسابات الأفراد والمصانع والموردين والمنشآت"),
        ("marketplace_manager", "مدير السوق والطلبات", "إدارة المنتجات والخدمات والطلبات التجارية وطلبات التصنيع وفرص التعاون"),
        ("support_manager", "مدير الدعم والشكاوى", "إدارة البلاغات والاستفسارات ومتابعة المستخدمين غير الإداريين"),
        ("analyst", "محلل بيانات (قراءة فقط)", "عرض لوحة المؤشرات والتقارير وتصدير CSV دون صلاحية تعديل"),
    ]
    for code, name_ar, desc in ent_roles:
        conn.execute(
            "INSERT OR IGNORE INTO roles (code, name_ar, description, is_system) VALUES (?, ?, ?, 1)",
            (code, name_ar, desc),
        )

    ent_perms = [
        ("ent.overview", "enterprise", "عرض لوحة المؤشرات المركزية"),
        ("ent.users.view", "enterprise", "عرض وبحث المستخدمين"),
        ("ent.users.manage", "enterprise", "تعديل وتفعيل وتعليق المستخدمين"),
        ("ent.orgs.view", "enterprise", "عرض المصانع والموردين والمنشآت"),
        ("ent.orgs.manage", "enterprise", "توثيق وإدارة المصانع والموردين"),
        ("ent.marketplace.view", "enterprise", "عرض المنتجات والخدمات والطلبات"),
        ("ent.marketplace.manage", "enterprise", "إدارة السوق وتحديث حالات الطلبات"),
        ("ent.content.view", "enterprise", "عرض المحتوى والمجتمع والفعاليات"),
        ("ent.content.manage", "enterprise", "إدارة وتنقيح وتثبيت المحتوى والبلاغات"),
        ("ent.opportunities.view", "enterprise", "عرض فرص التعاون والاستفسارات"),
        ("ent.opportunities.manage", "enterprise", "تحديث حالة فرص التعاون والاستفسارات"),
        ("ent.admins.manage", "enterprise", "إنشاء وتعديل المديرين وتوزيع الصلاحيات"),
        ("ent.audit.view", "enterprise", "عرض سجل العمليات الإدارية والأمنية"),
        ("ent.settings.manage", "enterprise", "تعديل إعدادات المنصة"),
        ("ent.notifications.view", "enterprise", "عرض مركز إشعارات الإدارة"),
        ("ent.analytics.view", "enterprise", "عرض التقارير والتحليلات"),
        ("ent.analytics.export", "enterprise", "تصدير التقارير إلى CSV"),
    ]
    for code, module, name_ar in ent_perms:
        conn.execute(
            "INSERT OR IGNORE INTO permissions (code, module, name_ar) VALUES (?, ?, ?)",
            (code, module, name_ar),
        )

    all_ent = [p[0] for p in ent_perms]
    grants = {
        "super_admin": all_ent,
        "admin": [p for p in all_ent if p not in ("ent.admins.manage", "ent.settings.manage")],
        "content_manager": ["ent.overview", "ent.content.view", "ent.content.manage", "ent.notifications.view", "ent.analytics.view"],
        "verification_manager": ["ent.overview", "ent.users.view", "ent.orgs.view", "ent.orgs.manage", "ent.notifications.view", "ent.analytics.view"],
        "marketplace_manager": ["ent.overview", "ent.orgs.view", "ent.marketplace.view", "ent.marketplace.manage", "ent.opportunities.view", "ent.opportunities.manage", "ent.notifications.view", "ent.analytics.view"],
        "support_manager": ["ent.overview", "ent.users.view", "ent.users.manage", "ent.content.view", "ent.content.manage", "ent.opportunities.view", "ent.opportunities.manage", "ent.notifications.view", "ent.audit.view"],
        "analyst": ["ent.overview", "ent.users.view", "ent.orgs.view", "ent.marketplace.view", "ent.content.view", "ent.opportunities.view", "ent.analytics.view", "ent.analytics.export", "ent.audit.view"],
    }
    for rcode, pcodes in grants.items():
        for pcode in pcodes:
            conn.execute(
                "INSERT OR IGNORE INTO role_permissions (role_code, permission_code) VALUES (?, ?)",
                (rcode, pcode),
            )

    default_ent_settings = [
        ("platform_name", "TEXLINK", "اسم المنصة"),
        ("platform_logo_url", "/favicon.svg", "رابط شعار المنصة"),
        ("contact_email", "support@texlink.eg", "البريد الرسمي للتواصل"),
        ("contact_phone", "", "رقم التواصل الرسمي"),
        ("registration_open", "true", "فتح التسجيل العام للمستخدمين الجدد"),
        ("require_email_verification", "false", "اشتراط تفعيل البريد قبل النشر"),
        ("content_moderation_mode", "post_publish", "سياسة مراجعة المحتوى (pre_publish / post_publish)"),
        ("privacy_default_profile", "public", "الخصوصية الافتراضية للملفات الشخصية"),
        ("security_max_login_attempts", "15", "الحد الأقصى لمحاولات تسجيل الدخول في الدقيقة"),
        ("notifications_admin_alerts", "true", "تفعيل تنبيهات الإدارة الفورية"),
        ("verification_auto_badge_org", "false", "منح شارة التوثيق تلقائياً للمنشآت (غير موصى به)"),
    ]
    for key, val, label in default_ent_settings:
        conn.execute(
            "INSERT OR IGNORE INTO system_settings (key, value, label_ar) VALUES (?, ?, ?)",
            (key, val, label),
        )


MIGRATIONS: list[tuple[str, str, Callable[[sqlite3.Connection], None]]] = [
    ("001", "add_user_token_version", _mig_001_user_token_version),
    ("002", "add_fk_and_query_indexes", _mig_002_fk_and_query_indexes),
    ("003", "add_demo_flags_and_audit_action_index", _mig_003_demo_flags_and_audit_indexes),
    ("004", "add_cart_and_order_reasons", _mig_004_cart_and_order_reasons),
    ("005", "add_financing_uniqueness_and_agreement_fields", _mig_005_financing_uniqueness),
    ("006", "add_affiliate_campaigns_and_member_profiles", _mig_006_affiliate_campaigns_and_community_profiles),
    ("007", "add_texlink2_enhancements", _mig_007_texlink2_enhancements),
    ("008", "add_master_control_center", _mig_008_master_control_center),
    ("009", "add_texlink4_platform", _mig_009_texlink4_platform),
    ("010", "add_texlink4_master", _mig_010_texlink4_master),
    ("011", "add_texlink4_growth_engine", _mig_011_texlink4_growth_engine),
    ("012", "add_conversion_order_fields", _mig_012_conversion_order_fields),
    ("013", "add_enterprise_admin_rbac", _mig_013_enterprise_admin_rbac),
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
