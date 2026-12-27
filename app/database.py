import os
import sqlite3
from contextlib import contextmanager
from typing import Generator
from app.config import settings


def is_postgres_configured() -> bool:
    dsn = (os.getenv("DATABASE_URL") or "").strip().lower()
    return dsn.startswith("postgres://") or dsn.startswith("postgresql://")


def get_connection(db_path: str | None = None):
    if db_path is None and is_postgres_configured():
        from app.pg_adapter import get_pg_connection
        return get_pg_connection((os.getenv("DATABASE_URL") or "").strip())
    path = db_path or settings.DB_PATH
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def check_db_health() -> dict:
    """Real live DB ping returning safe non-secret health status."""
    using_pg = is_postgres_configured()
    db_path = str(settings.DB_PATH)
    ephemeral = (not using_pg) and (db_path.startswith("/tmp") or os.getenv("VERCEL") == "1")
    try:
        with get_db() as db:
            db.execute("SELECT 1").fetchone()
        return {
            "engine": "postgresql" if using_pg else "sqlite",
            "connected": True,
            "persistent": not ephemeral,
        }
    except Exception:
        return {
            "engine": "postgresql" if using_pg else "sqlite",
            "connected": False,
            "persistent": not ephemeral,
        }


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
-- 1. USERS & AUTHENTICATION
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone TEXT,
    password_hash TEXT NOT NULL,
    platform_role TEXT NOT NULL DEFAULT 'user' CHECK(platform_role IN ('user', 'admin')),
    is_verified INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    active_org_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS email_verifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 2. ORGANIZATIONS (CLIENTS & INTERNAL OPERATIONAL PARTNERS)
CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    org_type TEXT NOT NULL CHECK(org_type IN ('buyer', 'supplier', 'factory', 'brand', 'wholesaler', 'retailer', 'carrier', 'service_provider')),
    governorate TEXT NOT NULL DEFAULT 'القاهرة',
    city TEXT DEFAULT '',
    address TEXT DEFAULT '',
    commercial_reg_no TEXT DEFAULT '',
    tax_id TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    description TEXT DEFAULT '',
    specialties TEXT DEFAULT '',
    verification_status TEXT NOT NULL DEFAULT 'pending' CHECK(verification_status IN ('pending', 'verified', 'rejected', 'suspended')),
    verified_by INTEGER REFERENCES users(id),
    verified_at TEXT,
    rating_avg REAL NOT NULL DEFAULT 0.0,
    rating_count INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS organization_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK(role IN ('owner', 'manager', 'operator', 'viewer')),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'suspended')),
    joined_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(org_id, user_id)
);

CREATE TABLE IF NOT EXISTS organization_invitations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email TEXT NOT NULL COLLATE NOCASE,
    role TEXT NOT NULL CHECK(role IN ('manager', 'operator', 'viewer')),
    token TEXT NOT NULL UNIQUE,
    invited_by INTEGER NOT NULL REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'declined', 'expired')),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 3. INTERNAL CATALOG, SERVICES & FACTORY CAPABILITIES
CREATE TABLE IF NOT EXISTS catalog_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    sku TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    material_composition TEXT DEFAULT '',
    unit TEXT NOT NULL DEFAULT 'كجم',
    width_cm REAL,
    gsm REAL,
    yield_m_per_kg REAL,
    moq REAL NOT NULL DEFAULT 50,
    reference_price REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'EGP',
    lead_time_days INTEGER NOT NULL DEFAULT 7,
    stock_status TEXT NOT NULL DEFAULT 'in_stock' CHECK(stock_status IN ('in_stock', 'made_to_order', 'low_stock', 'out_of_stock')),
    description TEXT DEFAULT '',
    is_public INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS factory_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    production_lines INTEGER NOT NULL DEFAULT 1,
    total_machines INTEGER NOT NULL DEFAULT 10,
    daily_capacity_units INTEGER NOT NULL DEFAULT 500,
    available_capacity_pct INTEGER NOT NULL DEFAULT 50 CHECK(available_capacity_pct BETWEEN 0 AND 100),
    min_order_qty INTEGER NOT NULL DEFAULT 100,
    specialties TEXT NOT NULL DEFAULT '',
    certifications TEXT DEFAULT '',
    sample_lead_days INTEGER NOT NULL DEFAULT 5,
    bulk_lead_days INTEGER NOT NULL DEFAULT 21,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS services_directory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_name TEXT NOT NULL,
    service_type TEXT NOT NULL CHECK(service_type IN ('dyeing', 'printing', 'embroidery', 'pattern_making', 'qc_inspection', 'shipping', 'packaging', 'other')),
    governorate TEXT NOT NULL DEFAULT 'القاهرة',
    pricing_model TEXT DEFAULT '',
    turnaround_days INTEGER DEFAULT 3,
    description TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 4. INSTITUTIONAL SERVICE REQUESTS, COMMERCIAL PROPOSALS & CONTRACTS
CREATE TABLE IF NOT EXISTS service_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_number TEXT NOT NULL UNIQUE,
    business_unit TEXT NOT NULL CHECK(business_unit IN (
        'procurement_sourcing',
        'manufacturing_ops',
        'wholesale_distribution',
        'private_label',
        'business_development'
    )),
    client_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    client_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    contact_name TEXT NOT NULL,
    contact_email TEXT NOT NULL,
    contact_phone TEXT DEFAULT '',
    company_name TEXT DEFAULT '',
    governorate TEXT NOT NULL DEFAULT 'القاهرة',
    title TEXT NOT NULL,
    specifications TEXT NOT NULL,
    quantity REAL,
    unit TEXT DEFAULT 'قطعة',
    target_budget REAL,
    expected_timeline TEXT DEFAULT '',
    scope_summary TEXT DEFAULT '',
    assigned_owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN (
        'submitted',
        'under_review',
        'scoped',
        'proposal_sent',
        'client_approved',
        'in_execution',
        'delivered',
        'closed',
        'rejected'
    )),
    linked_rfq_id INTEGER,
    linked_mfg_id INTEGER,
    linked_order_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS commercial_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proposal_number TEXT NOT NULL UNIQUE,
    service_request_id INTEGER NOT NULL REFERENCES service_requests(id) ON DELETE CASCADE,
    prepared_by INTEGER NOT NULL REFERENCES users(id),
    scope_of_work TEXT NOT NULL,
    deliverables TEXT NOT NULL,
    total_amount REAL NOT NULL CHECK(total_amount > 0),
    estimated_cost REAL NOT NULL DEFAULT 0 CHECK(estimated_cost >= 0),
    currency TEXT NOT NULL DEFAULT 'EGP',
    lead_time_days INTEGER NOT NULL DEFAULT 14 CHECK(lead_time_days >= 1),
    payment_terms TEXT NOT NULL DEFAULT '50% عند التعاقد و50% عند التسليم',
    valid_until TEXT,
    status TEXT NOT NULL DEFAULT 'sent' CHECK(status IN ('draft', 'sent', 'approved', 'revision_requested', 'rejected')),
    client_notes TEXT DEFAULT '',
    approved_by INTEGER REFERENCES users(id),
    approved_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contract_number TEXT NOT NULL UNIQUE,
    service_request_id INTEGER NOT NULL REFERENCES service_requests(id) ON DELETE CASCADE,
    proposal_id INTEGER NOT NULL REFERENCES commercial_proposals(id) ON DELETE CASCADE,
    client_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    terms_summary TEXT NOT NULL,
    contract_value REAL NOT NULL CHECK(contract_value > 0),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'completed', 'terminated')),
    signed_by_client INTEGER REFERENCES users(id),
    signed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 5. PROCUREMENT (INTERNAL SOURCING & SUPPLIER QUOTES)
CREATE TABLE IF NOT EXISTS purchase_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pr_number TEXT NOT NULL UNIQUE,
    buyer_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    specifications TEXT NOT NULL,
    quantity REAL NOT NULL CHECK(quantity > 0),
    unit TEXT NOT NULL DEFAULT 'قطعة',
    target_unit_price REAL,
    governorate TEXT NOT NULL DEFAULT 'القاهرة',
    required_by_date TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('draft', 'open', 'rfq_published', 'awarded', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS rfqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rfq_number TEXT NOT NULL UNIQUE,
    purchase_request_id INTEGER REFERENCES purchase_requests(id) ON DELETE SET NULL,
    buyer_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    specifications TEXT NOT NULL,
    quantity REAL NOT NULL CHECK(quantity > 0),
    unit TEXT NOT NULL DEFAULT 'كجم',
    target_budget REAL,
    delivery_governorate TEXT NOT NULL DEFAULT 'القاهرة',
    deadline_date TEXT NOT NULL,
    visibility TEXT NOT NULL DEFAULT 'public' CHECK(visibility IN ('public', 'verified_only')),
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'evaluating', 'awarded', 'closed', 'cancelled')),
    awarded_quote_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS quotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quote_number TEXT NOT NULL UNIQUE,
    rfq_id INTEGER NOT NULL REFERENCES rfqs(id) ON DELETE CASCADE,
    supplier_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    submitted_by INTEGER NOT NULL REFERENCES users(id),
    unit_price REAL NOT NULL CHECK(unit_price > 0),
    total_price REAL NOT NULL CHECK(total_price > 0),
    moq REAL NOT NULL DEFAULT 1,
    lead_time_days INTEGER NOT NULL CHECK(lead_time_days > 0),
    payment_terms TEXT NOT NULL DEFAULT 'تحويل بنكي 50% مقدم و50% عند التسليم',
    notes TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted', 'shortlisted', 'accepted', 'rejected', 'withdrawn')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(rfq_id, supplier_org_id)
);

-- 6. MANUFACTURING NETWORK
CREATE TABLE IF NOT EXISTS manufacturing_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mfg_number TEXT NOT NULL UNIQUE,
    client_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    factory_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    created_by INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    garment_type TEXT NOT NULL,
    fabric_spec TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    target_price_per_unit REAL,
    sample_required INTEGER NOT NULL DEFAULT 1,
    sample_status TEXT NOT NULL DEFAULT 'not_started' CHECK(sample_status IN ('not_started', 'requested', 'in_progress', 'submitted', 'approved', 'revision_requested')),
    production_stage TEXT NOT NULL DEFAULT 'pending_assignment' CHECK(production_stage IN ('pending_assignment', 'assigned', 'cutting', 'sewing', 'finishing', 'qc_inspection', 'completed', 'cancelled')),
    progress_pct INTEGER NOT NULL DEFAULT 0 CHECK(progress_pct BETWEEN 0 AND 100),
    due_date TEXT,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sample_approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manufacturing_request_id INTEGER NOT NULL REFERENCES manufacturing_requests(id) ON DELETE CASCADE,
    submitted_by_org_id INTEGER NOT NULL REFERENCES organizations(id),
    version_no INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted', 'approved', 'revision_requested')),
    factory_notes TEXT DEFAULT '',
    client_feedback TEXT DEFAULT '',
    reviewed_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    reviewed_at TEXT
);

CREATE TABLE IF NOT EXISTS production_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manufacturing_request_id INTEGER NOT NULL REFERENCES manufacturing_requests(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    progress_pct INTEGER NOT NULL CHECK(progress_pct BETWEEN 0 AND 100),
    units_completed INTEGER NOT NULL DEFAULT 0,
    notes TEXT DEFAULT '',
    logged_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qc_inspections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manufacturing_request_id INTEGER NOT NULL REFERENCES manufacturing_requests(id) ON DELETE CASCADE,
    inspector_org_id INTEGER REFERENCES organizations(id),
    inspected_by INTEGER NOT NULL REFERENCES users(id),
    sample_size INTEGER NOT NULL DEFAULT 50,
    defects_found INTEGER NOT NULL DEFAULT 0,
    result TEXT NOT NULL CHECK(result IN ('passed', 'conditional', 'failed')),
    report_notes TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 7. DEMAND POOL
CREATE TABLE IF NOT EXISTS demand_pools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pool_code TEXT NOT NULL UNIQUE,
    pool_type TEXT NOT NULL CHECK(pool_type IN ('group_purchasing', 'group_manufacturing')),
    creator_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    specifications TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT 'كجم',
    target_quantity REAL NOT NULL CHECK(target_quantity > 0),
    current_quantity REAL NOT NULL DEFAULT 0,
    estimated_unit_price REAL NOT NULL CHECK(estimated_unit_price > 0),
    deadline_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'target_reached', 'locked', 'converted_to_order', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS demand_pool_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pool_id INTEGER NOT NULL REFERENCES demand_pools(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    committed_quantity REAL NOT NULL CHECK(committed_quantity > 0),
    notes TEXT DEFAULT '',
    joined_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(pool_id, org_id)
);

-- 8. EXECUTION FILES (ORDERS, LOGISTICS, REVIEWS & DISPUTES)
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number TEXT NOT NULL UNIQUE,
    rfq_id INTEGER REFERENCES rfqs(id) ON DELETE SET NULL,
    quotation_id INTEGER REFERENCES quotations(id) ON DELETE SET NULL,
    buyer_org_id INTEGER NOT NULL REFERENCES organizations(id),
    seller_org_id INTEGER NOT NULL REFERENCES organizations(id),
    carrier_org_id INTEGER REFERENCES organizations(id),
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    quantity REAL NOT NULL CHECK(quantity > 0),
    unit TEXT NOT NULL,
    unit_price REAL NOT NULL CHECK(unit_price > 0),
    subtotal_amount REAL NOT NULL CHECK(subtotal_amount > 0),
    platform_fee_rate REAL NOT NULL DEFAULT 0.025,
    platform_fee_amount REAL NOT NULL DEFAULT 0,
    total_amount REAL NOT NULL CHECK(total_amount > 0),
    delivery_governorate TEXT NOT NULL,
    delivery_address TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'created' CHECK(status IN ('created', 'confirmed', 'in_production', 'qc_passed', 'shipped', 'delivered', 'completed', 'disputed', 'cancelled')),
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS internal_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_request_id INTEGER REFERENCES service_requests(id) ON DELETE CASCADE,
    order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    department TEXT NOT NULL DEFAULT 'sourcing' CHECK(department IN ('sourcing', 'manufacturing', 'wholesale', 'private_label', 'bd', 'finance', 'qc')),
    assigned_to_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    requires_approval INTEGER NOT NULL DEFAULT 0,
    approval_status TEXT NOT NULL DEFAULT 'none' CHECK(approval_status IN ('none', 'pending', 'approved', 'rejected')),
    status TEXT NOT NULL DEFAULT 'todo' CHECK(status IN ('todo', 'in_progress', 'done', 'blocked')),
    due_date TEXT,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS order_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    actor_user_id INTEGER REFERENCES users(id),
    actor_org_id INTEGER REFERENCES organizations(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS shipments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE CASCADE,
    carrier_org_id INTEGER NOT NULL REFERENCES organizations(id),
    tracking_number TEXT NOT NULL UNIQUE,
    driver_name TEXT DEFAULT '',
    driver_phone TEXT DEFAULT '',
    pickup_governorate TEXT DEFAULT '',
    destination_governorate TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'assigned' CHECK(status IN ('assigned', 'picked_up', 'in_transit', 'out_for_delivery', 'delivered')),
    estimated_delivery TEXT,
    delivered_at TEXT,
    delivery_notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS order_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    reviewer_org_id INTEGER NOT NULL REFERENCES organizations(id),
    reviewed_org_id INTEGER NOT NULL REFERENCES organizations(id),
    reviewer_user_id INTEGER NOT NULL REFERENCES users(id),
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    quality_rating INTEGER CHECK(quality_rating BETWEEN 1 AND 5),
    timeliness_rating INTEGER CHECK(timeliness_rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(order_id, reviewer_org_id)
);

CREATE TABLE IF NOT EXISTS disputes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dispute_number TEXT NOT NULL UNIQUE,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    opened_by_org_id INTEGER NOT NULL REFERENCES organizations(id),
    opened_by_user_id INTEGER NOT NULL REFERENCES users(id),
    reason TEXT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'under_review', 'resolved', 'closed')),
    resolution_notes TEXT DEFAULT '',
    resolved_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_at TEXT
);

-- 9. FINANCIAL MANAGEMENT (NON-CUSTODIAL LEDGER, COSTS & REVENUES)
CREATE TABLE IF NOT EXISTS financial_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_number TEXT NOT NULL UNIQUE,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    service_request_id INTEGER REFERENCES service_requests(id) ON DELETE SET NULL,
    buyer_org_id INTEGER NOT NULL REFERENCES organizations(id),
    seller_org_id INTEGER NOT NULL REFERENCES organizations(id),
    invoice_reference TEXT NOT NULL,
    gross_amount REAL NOT NULL,
    platform_fee_amount REAL NOT NULL,
    net_seller_reference REAL NOT NULL,
    direct_cost REAL NOT NULL DEFAULT 0,
    operational_margin REAL NOT NULL DEFAULT 0,
    net_result REAL NOT NULL DEFAULT 0,
    payment_method_note TEXT NOT NULL DEFAULT 'دفع مباشر بين الأطراف (خارج المنصة)',
    payment_status TEXT NOT NULL DEFAULT 'pending_direct' CHECK(payment_status IN ('pending_direct', 'invoiced', 'paid_direct', 'fee_settled', 'disputed')),
    due_date TEXT,
    settled_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 10. NOTIFICATIONS, AUDIT LOGS & CONTACT INQUIRIES
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id INTEGER REFERENCES organizations(id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK(category IN ('order', 'rfq', 'manufacturing', 'demand_pool', 'system', 'finance', 'service_request')),
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    link_target TEXT DEFAULT '',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    details TEXT DEFAULT '',
    ip_address TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS contact_inquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT DEFAULT '',
    company_name TEXT DEFAULT '',
    subject TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new', 'reviewed', 'responded')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_org_members_user ON organization_members(user_id);
CREATE INDEX IF NOT EXISTS idx_rfqs_status ON rfqs(status);
CREATE INDEX IF NOT EXISTS idx_orders_buyer ON orders(buyer_org_id);
CREATE INDEX IF NOT EXISTS idx_orders_seller ON orders(seller_org_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_srv_req_status ON service_requests(status);
"""


def _safe_migrate(conn: sqlite3.Connection) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(financial_records)").fetchall()}
    if "service_request_id" not in cols:
        conn.execute("ALTER TABLE financial_records ADD COLUMN service_request_id INTEGER REFERENCES service_requests(id) ON DELETE SET NULL")
    if "direct_cost" not in cols:
        conn.execute("ALTER TABLE financial_records ADD COLUMN direct_cost REAL NOT NULL DEFAULT 0")
    if "operational_margin" not in cols:
        conn.execute("ALTER TABLE financial_records ADD COLUMN operational_margin REAL NOT NULL DEFAULT 0")
    if "net_result" not in cols:
        conn.execute("ALTER TABLE financial_records ADD COLUMN net_result REAL NOT NULL DEFAULT 0")
    from app.db_schema_ext import apply_extended_migrations
    apply_extended_migrations(conn)
    from app.migrations import run_migrations
    run_migrations(conn)


def init_db(db_path: str | None = None) -> None:
    use_pg_lock = (db_path is None) and is_postgres_configured()
    conn = get_connection(db_path)
    try:
        if use_pg_lock:
            from app.pg_adapter import pg_advisory_lock
            with pg_advisory_lock(conn):
                conn.executescript(SCHEMA_SQL)
                _safe_migrate(conn)
                conn.commit()
        else:
            conn.executescript(SCHEMA_SQL)
            _safe_migrate(conn)
            conn.commit()
    finally:
        conn.close()
