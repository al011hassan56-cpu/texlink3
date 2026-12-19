"""TEXLINK 3.0 Extended Schema & Safe Migrations.

Adds full normalized tables covering:
- Roles, Permissions, RolePermissions
- Categories & System Settings
- Documents (secure file uploads)
- Collaboration Requests (Business Profiles)
- Order Items (Marketplace & Commerce)
- Financiers, Financing Requests, Financing Interests, Financing Transactions, Settlements
- Digital Products, Pattern Files, Digital Purchases, Calculator Logs
- Affiliate Accounts, Referrals, Commissions, Affiliate Payouts
- Community Posts, Comments, Reactions, Reports
"""

import sqlite3

EXTENDED_SCHEMA_SQL = """
-- 11. ROLES & PERMISSIONS
CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name_ar TEXT NOT NULL,
    description TEXT DEFAULT '',
    is_system INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    module TEXT NOT NULL,
    name_ar TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_code TEXT NOT NULL REFERENCES roles(code) ON DELETE CASCADE,
    permission_code TEXT NOT NULL REFERENCES permissions(code) ON DELETE CASCADE,
    PRIMARY KEY (role_code, permission_code)
);

-- 12. CATEGORIES & SYSTEM SETTINGS
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_ar TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    scope TEXT NOT NULL DEFAULT 'product' CHECK(scope IN ('product', 'company', 'pattern', 'community', 'service')),
    description TEXT DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS system_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    label_ar TEXT DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 13. SECURE DOCUMENTS & UPLOADS
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    visibility TEXT NOT NULL DEFAULT 'private' CHECK(visibility IN ('public', 'authenticated', 'private', 'admin_only')),
    sha256_hex TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 14. BUSINESS PROFILE COLLABORATION REQUESTS
CREATE TABLE IF NOT EXISTS collaboration_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_number TEXT NOT NULL UNIQUE,
    from_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    from_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    target_org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    sender_name TEXT NOT NULL,
    sender_email TEXT NOT NULL,
    sender_phone TEXT DEFAULT '',
    subject TEXT NOT NULL,
    inquiry_type TEXT NOT NULL DEFAULT 'cooperation' CHECK(inquiry_type IN ('cooperation', 'quotation', 'sample', 'partnership', 'general')),
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new', 'read', 'replied', 'accepted', 'declined', 'closed')),
    reply_notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 15. MARKETPLACE ORDER ITEMS
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    catalog_item_id INTEGER REFERENCES catalog_items(id) ON DELETE SET NULL,
    item_name TEXT NOT NULL,
    sku TEXT DEFAULT '',
    unit TEXT NOT NULL DEFAULT 'قطعة',
    quantity REAL NOT NULL CHECK(quantity > 0),
    unit_price REAL NOT NULL CHECK(unit_price >= 0),
    line_total REAL NOT NULL CHECK(line_total >= 0),
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 16. ORDER FINANCING MODULE
CREATE TABLE IF NOT EXISTS financiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    display_name TEXT NOT NULL,
    financier_type TEXT NOT NULL DEFAULT 'individual' CHECK(financier_type IN ('individual', 'company', 'fund', 'institution')),
    ticket_min REAL NOT NULL DEFAULT 10000 CHECK(ticket_min >= 0),
    ticket_max REAL NOT NULL DEFAULT 500000 CHECK(ticket_max >= 0),
    preferred_sectors TEXT DEFAULT 'ملابس جاهزة، أقمشة، تصنيع',
    verification_status TEXT NOT NULL DEFAULT 'pending' CHECK(verification_status IN ('pending', 'verified', 'suspended')),
    bio TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS financing_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    financing_number TEXT NOT NULL UNIQUE,
    order_id INTEGER REFERENCES orders(id) ON DELETE SET NULL,
    requester_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    buyer_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    supplier_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    financier_id INTEGER REFERENCES financiers(id) ON DELETE SET NULL,
    buyer_name TEXT NOT NULL,
    supplier_name TEXT NOT NULL,
    product_details TEXT NOT NULL,
    quantity REAL NOT NULL DEFAULT 1 CHECK(quantity > 0),
    unit TEXT NOT NULL DEFAULT 'قطعة',
    quotation_ref TEXT DEFAULT '',
    total_order_cost REAL NOT NULL CHECK(total_order_cost > 0),
    additional_expenses REAL NOT NULL DEFAULT 0 CHECK(additional_expenses >= 0),
    expected_revenue REAL NOT NULL DEFAULT 0 CHECK(expected_revenue >= 0),
    expected_profit_margin_pct REAL NOT NULL DEFAULT 0,
    requested_amount REAL NOT NULL CHECK(requested_amount > 0),
    expected_execution_date TEXT DEFAULT '',
    expected_delivery_date TEXT DEFAULT '',
    collection_notes TEXT DEFAULT '',
    collected_amount REAL NOT NULL DEFAULT 0 CHECK(collected_amount >= 0),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN (
        'draft', 'submitted', 'under_review', 'approved',
        'funded', 'in_execution', 'delivered', 'settled', 'closed', 'rejected'
    )),
    admin_notes TEXT DEFAULT '',
    disclaimer_accepted INTEGER NOT NULL DEFAULT 1,
    idempotency_key TEXT UNIQUE,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS financing_interests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    financing_request_id INTEGER NOT NULL REFERENCES financing_requests(id) ON DELETE CASCADE,
    financier_id INTEGER NOT NULL REFERENCES financiers(id) ON DELETE CASCADE,
    proposed_amount REAL NOT NULL CHECK(proposed_amount > 0),
    proposed_terms TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted', 'under_review', 'accepted', 'declined', 'withdrawn')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(financing_request_id, financier_id)
);

CREATE TABLE IF NOT EXISTS financing_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tx_number TEXT NOT NULL UNIQUE,
    financing_request_id INTEGER NOT NULL REFERENCES financing_requests(id) ON DELETE CASCADE,
    financier_id INTEGER REFERENCES financiers(id) ON DELETE SET NULL,
    tx_type TEXT NOT NULL CHECK(tx_type IN ('funding_recorded', 'expense_recorded', 'collection_recorded', 'settlement_recorded', 'fee_recorded')),
    amount REAL NOT NULL CHECK(amount >= 0),
    reference_note TEXT NOT NULL,
    payment_channel TEXT DEFAULT 'تسجيل تشغيلي (خارج المنصة)',
    recorded_by INTEGER NOT NULL REFERENCES users(id),
    idempotency_key TEXT UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settlements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    settlement_number TEXT NOT NULL UNIQUE,
    financing_request_id INTEGER NOT NULL REFERENCES financing_requests(id) ON DELETE CASCADE,
    principal_amount REAL NOT NULL CHECK(principal_amount >= 0),
    collected_amount REAL NOT NULL CHECK(collected_amount >= 0),
    gross_profit REAL NOT NULL DEFAULT 0,
    platform_fee_amount REAL NOT NULL DEFAULT 0,
    financier_share_amount REAL NOT NULL DEFAULT 0,
    operator_share_amount REAL NOT NULL DEFAULT 0,
    net_balance REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'verified', 'settled', 'disputed')),
    notes TEXT DEFAULT '',
    settled_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    idempotency_key TEXT UNIQUE,
    settled_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 17. DIGITAL PRODUCTS, PATTERNS & CALCULATORS
CREATE TABLE IF NOT EXISTS digital_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    product_type TEXT NOT NULL CHECK(product_type IN ('pattern', 'tech_pack', 'guide', 'template', 'calculator_pack')),
    category TEXT NOT NULL DEFAULT 'ملابس جاهزة',
    garment_style TEXT DEFAULT '',
    size_range TEXT DEFAULT '',
    description TEXT NOT NULL,
    usage_rights TEXT NOT NULL DEFAULT 'ترخيص استخدام تجاري لمنشأة واحدة — يُمنع إعادة البيع',
    price REAL NOT NULL DEFAULT 0 CHECK(price >= 0),
    currency TEXT NOT NULL DEFAULT 'EGP',
    preview_document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'published' CHECK(status IN ('draft', 'published', 'archived')),
    downloads_count INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER NOT NULL REFERENCES users(id),
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pattern_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digital_product_id INTEGER NOT NULL REFERENCES digital_products(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    file_label TEXT NOT NULL,
    file_format TEXT NOT NULL,
    version_no TEXT NOT NULL DEFAULT '1.0',
    is_preview INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS digital_purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    purchase_number TEXT NOT NULL UNIQUE,
    digital_product_id INTEGER NOT NULL REFERENCES digital_products(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    amount_paid REAL NOT NULL DEFAULT 0 CHECK(amount_paid >= 0),
    access_status TEXT NOT NULL DEFAULT 'pending_approval' CHECK(access_status IN ('pending_approval', 'granted', 'revoked')),
    payment_note TEXT DEFAULT 'تسجيل طلب شراء / تفعيل صلاحية وصول',
    approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(digital_product_id, user_id)
);

CREATE TABLE IF NOT EXISTS calculator_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    calc_type TEXT NOT NULL CHECK(calc_type IN ('garment_costing', 'fabric_consumption')),
    title TEXT DEFAULT '',
    inputs_json TEXT NOT NULL,
    outputs_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 18. AFFILIATE NETWORK
CREATE TABLE IF NOT EXISTS affiliate_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    referral_code TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    bio TEXT DEFAULT '',
    channels TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    payout_method_note TEXT DEFAULT '',
    commission_rate REAL NOT NULL DEFAULT 0.03 CHECK(commission_rate >= 0 AND commission_rate <= 0.5),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('pending', 'active', 'suspended')),
    total_clicks INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS referrals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    affiliate_id INTEGER NOT NULL REFERENCES affiliate_accounts(id) ON DELETE CASCADE,
    referred_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    referred_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    order_id INTEGER REFERENCES orders(id) ON DELETE SET NULL,
    referral_code TEXT NOT NULL,
    lead_name TEXT DEFAULT '',
    lead_contact TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'tracked' CHECK(status IN ('tracked', 'converted', 'invalid')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS commissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    commission_number TEXT NOT NULL UNIQUE,
    affiliate_id INTEGER NOT NULL REFERENCES affiliate_accounts(id) ON DELETE CASCADE,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    order_amount REAL NOT NULL CHECK(order_amount >= 0),
    commission_rate REAL NOT NULL CHECK(commission_rate >= 0),
    commission_amount REAL NOT NULL CHECK(commission_amount >= 0),
    status TEXT NOT NULL DEFAULT 'pending_collection' CHECK(status IN ('pending_collection', 'eligible', 'approved', 'paid', 'cancelled')),
    notes TEXT DEFAULT '',
    verified_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    verified_at TEXT,
    paid_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(affiliate_id, order_id)
);

CREATE TABLE IF NOT EXISTS affiliate_payouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payout_number TEXT NOT NULL UNIQUE,
    affiliate_id INTEGER NOT NULL REFERENCES affiliate_accounts(id) ON DELETE CASCADE,
    amount REAL NOT NULL CHECK(amount > 0),
    method_note TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'requested' CHECK(status IN ('requested', 'approved', 'paid', 'rejected')),
    admin_notes TEXT DEFAULT '',
    processed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    idempotency_key TEXT UNIQUE,
    processed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 19. PROFESSIONAL COMMUNITY
CREATE TABLE IF NOT EXISTS community_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    author_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    author_org_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
    category TEXT NOT NULL CHECK(category IN ('discussion', 'question', 'training', 'job', 'event', 'insight')),
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    tags TEXT DEFAULT '',
    location TEXT DEFAULT '',
    event_date TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'published' CHECK(status IN ('published', 'hidden', 'removed')),
    is_pinned INTEGER NOT NULL DEFAULT 0,
    reactions_count INTEGER NOT NULL DEFAULT 0,
    comments_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS community_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
    author_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published' CHECK(status IN ('published', 'removed')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS community_reactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reaction_type TEXT NOT NULL DEFAULT 'like' CHECK(reaction_type IN ('like', 'helpful', 'insightful')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(post_id, user_id)
);

CREATE TABLE IF NOT EXISTS community_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
    reporter_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reason TEXT NOT NULL,
    details TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'reviewed', 'dismissed', 'action_taken')),
    resolved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    resolution_notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_at TEXT
);

-- INDEXES
CREATE INDEX IF NOT EXISTS idx_documents_entity ON documents(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_documents_owner ON documents(owner_user_id);
CREATE INDEX IF NOT EXISTS idx_collab_target ON collaboration_requests(target_org_id, status);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_fin_req_status ON financing_requests(status);
CREATE INDEX IF NOT EXISTS idx_fin_req_requester ON financing_requests(requester_user_id);
CREATE INDEX IF NOT EXISTS idx_digital_products_type ON digital_products(product_type, status);
CREATE INDEX IF NOT EXISTS idx_referrals_code ON referrals(referral_code);
CREATE INDEX IF NOT EXISTS idx_commissions_aff ON commissions(affiliate_id, status);
CREATE INDEX IF NOT EXISTS idx_community_cat ON community_posts(category, status);
CREATE INDEX IF NOT EXISTS idx_community_comments_post ON community_comments(post_id);
"""

SYSTEM_ROLES = [
    ("super_admin", "مدير أعلى للنظام", "صلاحيات كاملة لإدارة النظام والإعدادات والأمان والنسخ الاحتياطي"),
    ("admin", "مدير عمليات", "إدارة المستخدمين والشركات والطلبات والتمويل والمحتوى والتقارير"),
    ("factory", "مصنع ملابس", "إدارة ملف المصنع والطاقة الإنتاجية وطلبات التصنيع والمنتجات"),
    ("supplier", "مورد خامات ومستلزمات", "إدارة الكتالوج وعروض الأسعار والتوريد والطلبات"),
    ("wholesaler", "تاجر جملة", "إدارة صفقات الجملة والمشتريات والمبيعات التجارية"),
    ("retailer", "تاجر تجزئة", "شراء المنتجات الجاهزة وتتبع الطلبات التجارية"),
    ("brand_owner", "صاحب براند", "إدارة الكولكشن وطلبات التصنيع والمشتريات والعينات"),
    ("service_provider", "مقدم خدمة صناعية", "إدارة خدمات الصباغة والطباعة والتطريز والفحص والشحن"),
    ("affiliate_marketer", "مسوق بالعمولة", "إنشاء روابط الإحالة وتتبع المبيعات والعمولات المستحقة"),
    ("investor_financier", "مستثمر / ممول", "استعراض فرص تمويل الطلبات وإبداء الاهتمام ومتابعة التسويات"),
    ("student_graduate", "طالب / خريج", "الوصول للمجتمع المهني وفرص التدريب والأدوات الرقمية"),
    ("regular_user", "مستخدم", "استخدام الخدمات الأساسية والحاسبات الرقمية والمجتمع"),
]

SYSTEM_PERMISSIONS = [
    ("admin.dashboard", "admin", "عرض لوحة الإدارة الشاملة"),
    ("admin.users", "admin", "إدارة المستخدمين والأدوار"),
    ("admin.companies", "admin", "مراجعة وتوثيق الشركات"),
    ("admin.orders", "commerce", "إدارة جميع الطلبات وتغيير حالاتها"),
    ("admin.financing", "financing", "مراجعة واعتماد طلبات التمويل والتسويات"),
    ("admin.affiliates", "affiliate", "إدارة المسوقين وصرف العمولات"),
    ("admin.digital", "digital", "إدارة المنتجات الرقمية والباترونات"),
    ("admin.community", "community", "الإشراف على المجتمع والبلاغات"),
    ("admin.settings", "system", "إدارة إعدادات النظام والنسخ الاحتياطي"),
    ("network.manage_own", "network", "إدارة ملف الشركة الخاص وطلبات التعاون"),
    ("commerce.browse", "commerce", "تصفح المنتجات وإنشاء طلبات شراء"),
    ("commerce.manage_catalog", "commerce", "إضافة وتعديل المنتجات والخدمات"),
    ("financing.request", "financing", "إنشاء طلبات تمويل مرتبطة بطلبات"),
    ("financing.invest", "financing", "استعراض فرص التمويل وإبداء الاهتمام"),
    ("digital.use_calculators", "digital", "استخدام الحاسبات الرقمية وحفظها"),
    ("digital.access_patterns", "digital", "تصفح وتحميل الباترونات المصرح بها"),
    ("affiliate.participate", "affiliate", "المشاركة في برنامج التسويق بالعمولة"),
    ("community.participate", "community", "النشر والتعليق والتفاعل في المجتمع"),
]

DEFAULT_CATEGORIES = [
    ("أقمشة شتوية", "winter-fabrics", "product", 1),
    ("أقمشة صيفية", "summer-fabrics", "product", 2),
    ("أقمشة خريفية", "autumn-fabrics", "product", 3),
    ("ملابس جاهزة", "ready-garments", "product", 4),
    ("إكسسوارات وخامات مساعدة", "accessories-trims", "product", 5),
    ("خيوط وغزول", "yarns", "product", 6),
    ("مصانع ملابس جاهزة", "garment-factories", "company", 1),
    ("مصانع غزل ونسيج", "textile-mills", "company", 2),
    ("ورش تشغيل", "workshops", "company", 3),
    ("هوديز وسويت شيرت", "hoodies-patterns", "pattern", 1),
    ("تيشيرتات وبيزك", "tshirts-patterns", "pattern", 2),
    ("بناطيل وجوجرز", "pants-patterns", "pattern", 3),
    ("ملابس حريمي وعبايات", "womens-patterns", "pattern", 4),
    ("ملابس أطفال", "kids-patterns", "pattern", 5),
    ("نقاشات صناعية", "industry-discussion", "community", 1),
    ("أسئلة مهنية", "pro-qa", "community", 2),
    ("فرص تدريب", "training-opps", "community", 3),
    ("فرص عمل", "job-opps", "community", 4),
    ("فعاليات ومعارض", "events", "community", 5),
]

DEFAULT_SETTINGS = [
    ("platform_fee_rate", "0.025", "نسبة رسوم المنصة الافتراضية على الطلبات"),
    ("default_affiliate_rate", "0.03", "نسبة عمولة المسوقين الافتراضية"),
    ("currency", "EGP", "العملة الأساسية"),
    ("financing_disclaimer", "تُدار طلبات التمويل داخل TEXLINK 3.0 كسجل تشغيلي وتنسيقي فقط ولا تتم تحويلات مالية فعلية أو ضمانات قانونية غير موثقة داخل التطبيق.", "إخلاء مسؤولية التمويل"),
    ("demo_data_notice", "السجلات المميزة بشارة (تجريبي) هي بيانات توضيحية لبيئة التشغيل ولا تمثل معاملات تجارية فعلية.", "تنويه البيانات التجريبية"),
]


def _add_col_if_missing(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def apply_extended_migrations(conn: sqlite3.Connection) -> None:
    conn.executescript(EXTENDED_SCHEMA_SQL)

    # Extend users
    _add_col_if_missing(conn, "users", "account_type", "TEXT NOT NULL DEFAULT 'regular_user'")
    _add_col_if_missing(conn, "users", "bio", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "users", "avatar_url", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "users", "governorate", "TEXT DEFAULT 'القاهرة'")
    _add_col_if_missing(conn, "users", "is_demo", "INTEGER NOT NULL DEFAULT 0")

    # Extend organizations
    _add_col_if_missing(conn, "organizations", "country", "TEXT NOT NULL DEFAULT 'مصر'")
    _add_col_if_missing(conn, "organizations", "moq", "INTEGER NOT NULL DEFAULT 0")
    _add_col_if_missing(conn, "organizations", "membership_status", "TEXT NOT NULL DEFAULT 'standard'")
    _add_col_if_missing(conn, "organizations", "account_status", "TEXT NOT NULL DEFAULT 'active'")
    _add_col_if_missing(conn, "organizations", "logo_url", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "organizations", "cover_url", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "organizations", "website", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "organizations", "year_founded", "INTEGER")
    _add_col_if_missing(conn, "organizations", "production_capacity_text", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "organizations", "is_demo", "INTEGER NOT NULL DEFAULT 0")

    # Extend catalog_items
    _add_col_if_missing(conn, "catalog_items", "image_url", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "catalog_items", "affiliate_enabled", "INTEGER NOT NULL DEFAULT 1")
    _add_col_if_missing(conn, "catalog_items", "affiliate_commission_rate", "REAL NOT NULL DEFAULT 0.03")
    _add_col_if_missing(conn, "catalog_items", "is_featured", "INTEGER NOT NULL DEFAULT 0")
    _add_col_if_missing(conn, "catalog_items", "category_id", "INTEGER")
    _add_col_if_missing(conn, "catalog_items", "is_demo", "INTEGER NOT NULL DEFAULT 0")

    # Extend orders (keep status column compatible, add commercial_stage for 9-step commerce workflow)
    _add_col_if_missing(conn, "orders", "commercial_stage", "TEXT NOT NULL DEFAULT 'new'")
    _add_col_if_missing(conn, "orders", "payment_status", "TEXT NOT NULL DEFAULT 'unpaid'")
    _add_col_if_missing(conn, "orders", "collected_amount", "REAL NOT NULL DEFAULT 0")
    _add_col_if_missing(conn, "orders", "collected_at", "TEXT")
    _add_col_if_missing(conn, "orders", "affiliate_code", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "orders", "affiliate_commission_amount", "REAL NOT NULL DEFAULT 0")
    _add_col_if_missing(conn, "orders", "estimated_cost", "REAL NOT NULL DEFAULT 0")
    _add_col_if_missing(conn, "orders", "estimated_profit", "REAL NOT NULL DEFAULT 0")
    _add_col_if_missing(conn, "orders", "source_type", "TEXT NOT NULL DEFAULT 'rfq'")
    _add_col_if_missing(conn, "orders", "notes", "TEXT DEFAULT ''")
    _add_col_if_missing(conn, "orders", "idempotency_key", "TEXT")
    _add_col_if_missing(conn, "orders", "is_demo", "INTEGER NOT NULL DEFAULT 0")

    # Unique index for idempotency_key on orders (nullable safe in SQLite)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_idempotency ON orders(idempotency_key) WHERE idempotency_key IS NOT NULL")

    # Seed roles
    for code, name_ar, desc in SYSTEM_ROLES:
        conn.execute(
            "INSERT OR IGNORE INTO roles (code, name_ar, description) VALUES (?, ?, ?)",
            (code, name_ar, desc),
        )

    # Seed permissions
    for code, module, name_ar in SYSTEM_PERMISSIONS:
        conn.execute(
            "INSERT OR IGNORE INTO permissions (code, module, name_ar) VALUES (?, ?, ?)",
            (code, module, name_ar),
        )

    # Role -> Permission grants
    all_perm_codes = [p[0] for p in SYSTEM_PERMISSIONS]
    role_grants = {
        "super_admin": all_perm_codes,
        "admin": [p for p in all_perm_codes if p != "admin.settings"],
        "factory": ["network.manage_own", "commerce.browse", "commerce.manage_catalog", "financing.request", "digital.use_calculators", "digital.access_patterns", "community.participate"],
        "supplier": ["network.manage_own", "commerce.browse", "commerce.manage_catalog", "financing.request", "digital.use_calculators", "community.participate"],
        "wholesaler": ["network.manage_own", "commerce.browse", "commerce.manage_catalog", "financing.request", "digital.use_calculators", "community.participate"],
        "retailer": ["network.manage_own", "commerce.browse", "financing.request", "digital.use_calculators", "community.participate"],
        "brand_owner": ["network.manage_own", "commerce.browse", "commerce.manage_catalog", "financing.request", "digital.use_calculators", "digital.access_patterns", "community.participate"],
        "service_provider": ["network.manage_own", "commerce.browse", "commerce.manage_catalog", "digital.use_calculators", "community.participate"],
        "affiliate_marketer": ["commerce.browse", "affiliate.participate", "digital.use_calculators", "community.participate"],
        "investor_financier": ["financing.invest", "commerce.browse", "digital.use_calculators", "community.participate"],
        "student_graduate": ["digital.use_calculators", "digital.access_patterns", "community.participate", "commerce.browse"],
        "regular_user": ["commerce.browse", "digital.use_calculators", "digital.access_patterns", "community.participate"],
    }
    for rcode, perms in role_grants.items():
        for pcode in perms:
            conn.execute(
                "INSERT OR IGNORE INTO role_permissions (role_code, permission_code) VALUES (?, ?)",
                (rcode, pcode),
            )

    # Seed categories
    for name_ar, slug, scope, sort_order in DEFAULT_CATEGORIES:
        conn.execute(
            "INSERT OR IGNORE INTO categories (name_ar, slug, scope, sort_order) VALUES (?, ?, ?, ?)",
            (name_ar, slug, scope, sort_order),
        )

    # Seed default settings
    for key, val, label in DEFAULT_SETTINGS:
        conn.execute(
            "INSERT OR IGNORE INTO system_settings (key, value, label_ar) VALUES (?, ?, ?)",
            (key, val, label),
        )

    # Sync existing admin accounts to super_admin account_type if still default
    conn.execute(
        "UPDATE users SET account_type = 'super_admin' WHERE platform_role = 'admin' AND account_type = 'regular_user'"
    )
    # Sync existing org owners' account_type based on their org_type if still default
    conn.execute(
        """
        UPDATE users SET account_type = CASE (
            SELECT o.org_type FROM organizations o WHERE o.id = users.active_org_id
        )
            WHEN 'factory' THEN 'factory'
            WHEN 'supplier' THEN 'supplier'
            WHEN 'wholesaler' THEN 'wholesaler'
            WHEN 'retailer' THEN 'retailer'
            WHEN 'brand' THEN 'brand_owner'
            WHEN 'service_provider' THEN 'service_provider'
            ELSE account_type
        END
        WHERE platform_role = 'user' AND account_type = 'regular_user' AND active_org_id IS NOT NULL
        """
    )
    # Ensure notifications category check supports new categories? Let's leave existing notifications check intact
    # and use 'system' / 'finance' / 'order' for new notifications to avoid rebuilding notifications table.
