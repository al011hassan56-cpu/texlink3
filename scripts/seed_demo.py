import os
import secrets
from app.config import settings
from app.database import get_db, init_db
from app.security import hash_password


def seed_if_empty() -> None:
    if settings.ENV.lower() == "production":
        return
    init_db()
    with get_db() as db:
        cnt = db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        if cnt > 0:
            return

        # 1. Users for all core roles (Demo password loaded from TEXLINK_DEMO_PASSWORD env var)
        demo_pw = os.getenv("TEXLINK_DEMO_PASSWORD") or secrets.token_urlsafe(12)
        if not os.getenv("TEXLINK_DEMO_PASSWORD"):
            print(f"[TEXLINK] Generated one-time demo seed password (set TEXLINK_DEMO_PASSWORD to customize): {demo_pw}")
        pw = hash_password(demo_pw)
        users = [
            ("أحمد المنشاوي (مدير المنصة)", "admin@texlink.eg", "01000000001", pw, "admin", 1),
            ("كريم عبد الرحمن (مشتري)", "buyer@texlink.eg", "01011112222", pw, "user", 1),
            ("شركة النيل للغزل والنسيج", "supplier@texlink.eg", "01022223333", pw, "user", 1),
            ("مصنع الدلتا للملابس الجاهزة", "factory@texlink.eg", "01033334444", pw, "user", 1),
            ("براند كايرو ستوديو", "brand@texlink.eg", "01044445555", pw, "user", 1),
            ("شركة سويفت لوجيستكس للشحن", "carrier@texlink.eg", "01055556666", pw, "user", 1),
            ("مصبغة المحلة الحديثة", "service@texlink.eg", "01066667777", pw, "user", 1),
        ]
        user_ids = {}
        for full_name, email, phone, p_hash, role, verified in users:
            cur = db.execute(
                """
                INSERT INTO users (full_name, email, phone, password_hash, platform_role, is_verified)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (full_name, email, phone, p_hash, role, verified),
            )
            user_ids[email] = cur.lastrowid

        # 2. Organizations
        orgs = [
            ("متاجر النور للتجارة والتوزيع", "alnoor-retail", "buyer", "القاهرة", "مدينة نصر", "توزيع جملة وتجزئة ملابس قطنية وشتوية", "ملابس رجالي، هوديز، تيشيرتات", "verified", 4.7, 12, user_ids["buyer@texlink.eg"]),
            ("النيل للخامات والأقمشة (TEX-NILE)", "nile-textiles", "supplier", "القليوبية", "شبرا الخيمة", "مورد معتمد لأقمشة الميلتون والفليس والفرينش تيري", "ميلتون قطن، بولار فليس، فرينش تيري، سنجل جيرسي", "verified", 4.9, 28, user_ids["supplier@texlink.eg"]),
            ("مصنع الدلتا المتكامل للملابس", "delta-garments", "factory", "الغربية", "المحلة الكبرى", "تصنيع وتشغيل للغير وتصدير بأعلى معايير الجودة", "هوديز، سويت شيرت، تيشيرت، بنطلون ميلتون", "verified", 4.8, 19, user_ids["factory@texlink.eg"]),
            ("كايرو ستوديو للأزياء العصرية", "cairo-studio", "brand", "الجيزة", "المهندسين", "براند أزياء شبابية يبحث عن مصانع وخامات عالية الجودة", "ستريت وير، أوفر سايز، كولكشن شتوي", "verified", 4.6, 8, user_ids["brand@texlink.eg"]),
            ("سويفت لوجيستكس لنقل البضائع", "swift-logistics", "carrier", "القاهرة", "العبور", "شحن وتوزيع تجاري بين المحافظات والمناطق الصناعية", "نقل أثواب قماش، كراتين ملابس، تتبع فوري", "verified", 4.8, 15, user_ids["carrier@texlink.eg"]),
            ("مصبغة المحلة الحديثة للتجهيز", "mahalla-dyeing", "service_provider", "الغربية", "المحلة الكبرى", "صباغة وتجهيز ومعالجة الأقمشة القطنية والمخلوطة", "صباغة، طباعة، تطريز، فحص جودة", "verified", 4.5, 9, user_ids["service@texlink.eg"]),
        ]
        org_ids = {}
        for name, slug, otype, gov, city, desc, spec, ver, r_avg, r_cnt, owner_uid in orgs:
            cur = db.execute(
                """
                INSERT INTO organizations (
                    name, slug, org_type, governorate, city, description,
                    specialties, verification_status, verified_by, verified_at,
                    rating_avg, rating_count, created_by
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), ?, ?, ?)
                """,
                (name, slug, otype, gov, city, desc, spec, ver, user_ids["admin@texlink.eg"], r_avg, r_cnt, owner_uid),
            )
            oid = cur.lastrowid
            org_ids[otype] = oid
            db.execute(
                "INSERT INTO organization_members (org_id, user_id, role, status) VALUES (?, ?, 'owner', 'active')",
                (oid, owner_uid),
            )
            db.execute("UPDATE users SET active_org_id = ? WHERE id = ?", (oid, owner_uid))

        # 3. Factory Profile
        db.execute(
            """
            INSERT INTO factory_profiles (
                org_id, production_lines, total_machines, daily_capacity_units,
                available_capacity_pct, min_order_qty, specialties, certifications,
                sample_lead_days, bulk_lead_days
            )
            VALUES (?, 6, 85, 2400, 65, 200, 'هوديز أوفر سايز، سويت شيرت، تيشيرت قطن، بنطلون ميلتون', 'ISO 9001, OEKO-TEX', 5, 18)
            """,
            (org_ids["factory"],),
        )

        # 4. Catalog Items (including authentic TEXLINK textile SKUs)
        catalog = [
            (org_ids["supplier"], "TX-004", "ميلتون قطن سبونجي (Spongy Cotton Milton)", "أقمشة شتوية", "80% قطن / 20% بوليستر", "كجم", 180, 340, 1.70, 50, 265.0, 5, "in_stock", "أثواب 22-27 كجم، معدل فرد 1.70 متر/كجم، مناسب للهوديز والسويت شيرت"),
            (org_ids["supplier"], "TX-003", "بولار فليس سادة (Plain Polar Fleece)", "أقمشة شتوية", "100% بوليستر معالج", "كجم", 180, 280, 2.00, 45, 215.0, 4, "in_stock", "أثواب 40-50 كجم، معدل فرد 2.00 متر/كجم، مقاوم للوبرة"),
            (org_ids["supplier"], "TX-013", "فرينش تيري (French Terry)", "أقمشة خريفية", "100% قطن ممشط", "كجم", 200, 290, 1.50, 50, 285.0, 7, "in_stock", "أثواب 20-25 كجم، عرض 200 سم، معدل فرد 1.50 متر/كجم"),
            (org_ids["supplier"], "TX-021", "سنجل جيرسي قطن 24/1", "أقمشة صيفية", "100% قطن مصري", "كجم", 185, 175, 3.10, 40, 240.0, 5, "in_stock", "مناسب للتيشيرتات والبيزك عالي الجودة"),
        ]
        for item in catalog:
            db.execute(
                """
                INSERT INTO catalog_items (
                    org_id, sku, name, category, material_composition, unit,
                    width_cm, gsm, yield_m_per_kg, moq, reference_price,
                    lead_time_days, stock_status, description
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                item,
            )

        # 5. Services Directory
        services = [
            (org_ids["service_provider"], "صباغة أقمشة قطنية ومخلوطة", "dyeing", "الغربية", "بالكيلو (ابتداءً من 35 ج.م/كجم)", 4, "ثبات ألوان عالي ومعالجة ضد الانكماش"),
            (org_ids["service_provider"], "طباعة سلك سكرين وDTF للبراندات", "printing", "القاهرة", "بالقطعة حسب عدد الألوان", 3, "طباعة عالية الدقة تتحمل الغسيل المتكرر"),
            (org_ids["carrier"], "شحن تجاري سريع بين المحافظات", "shipping", "القاهرة", "بالطرد أو النقلة الكاملة", 2, "تغطية 26 محافظة مع تتبع لحظي للشحنات"),
        ]
        for svc in services:
            db.execute(
                """
                INSERT INTO services_directory (org_id, service_name, service_type, governorate, pricing_model, turnaround_days, description)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                svc,
            )

        # 6. Initial Open RFQ + Demand Pool so new users see live marketplace activity
        db.execute(
            """
            INSERT INTO rfqs (
                rfq_number, buyer_org_id, created_by, title, category,
                specifications, quantity, unit, target_budget,
                delivery_governorate, deadline_date, status
            )
            VALUES (
                'RFQ-2612-DEMO1', ?, ?, 'توريد 500 كجم ميلتون قطن أسود وأوف وايت',
                'أقمشة شتوية', 'ميلتون قطن 340 جم عرض 180 سم مع ريب مطابق للون',
                500, 'كجم', 130000, 'القاهرة', '2026-12-30', 'open'
            )
            """,
            (org_ids["buyer"], user_ids["buyer@texlink.eg"]),
        )

        cur_pool = db.execute(
            """
            INSERT INTO demand_pools (
                pool_code, pool_type, creator_org_id, created_by, title,
                category, specifications, unit, target_quantity,
                current_quantity, estimated_unit_price, deadline_date, status
            )
            VALUES (
                'POOL-2612-MILTON', 'group_purchasing', ?, ?,
                'شراء جماعي: 1000 كجم فرينش تيري قطن 100%',
                'أقمشة خريفية', 'عرض 200 سم، 290 جم، ألوان أساسية (أسود / رمادي ميلانج)',
                'كجم', 1000, 350, 260, '2026-12-28', 'open'
            )
            """,
            (org_ids["brand"], user_ids["brand@texlink.eg"]),
        )
        db.execute(
            """
            INSERT INTO demand_pool_members (pool_id, org_id, user_id, committed_quantity, notes)
            VALUES (?, ?, ?, 350, 'الدفعة الأولى لكولكشن الشتاء')
            """,
            (cur_pool.lastrowid, org_ids["brand"], user_ids["brand@texlink.eg"]),
        )

        db.execute(
            """
            INSERT INTO manufacturing_requests (
                mfg_number, client_org_id, factory_org_id, created_by,
                title, garment_type, fabric_spec, quantity, target_price_per_unit,
                sample_required, sample_status, production_stage, progress_pct, due_date
            )
            VALUES (
                'MFG-2612-DEMO1', ?, ?, ?, 'تصنيع 600 هودي أوفر سايز سادة ومطبوع',
                'هوديز', 'ميلتون قطن 340 جم + ريب ليكرا', 600, 310,
                1, 'requested', 'assigned', 15, '2027-01-10'
            )
            """,
            (org_ids["brand"], org_ids["factory"], user_ids["brand@texlink.eg"]),
        )


if __name__ == "__main__":
    seed_if_empty()
    print("Seed completed successfully.")
