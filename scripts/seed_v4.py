"""TEXLINK 4.0 Additive Seed (Non-production only).

Populates initial professional profiles, social posts, groups, industry media,
academy courses & lessons ONLY when those specific tables are empty.
Never deletes or overwrites existing user or organization data.
"""

from app.config import settings
from app.database import get_db


def seed_v4_if_empty(include_profiles: bool = False) -> None:
    if settings.ENV.lower() == "production":
        return
    with get_db() as db:
        users = db.execute("SELECT id, full_name, email, governorate FROM users ORDER BY id ASC LIMIT 7").fetchall()
        if not users:
            return
        admin_id = users[0]["id"]
        orgs = db.execute("SELECT id, name, org_type FROM organizations ORDER BY id ASC LIMIT 6").fetchall()
        org_map = {o["org_type"]: o["id"] for o in orgs}

        # 1. Enrich member_profiles if empty and explicitly requested
        if include_profiles and db.execute("SELECT COUNT(*) AS c FROM member_profiles").fetchone()["c"] == 0:
            headlines = [
                ("مدير عام المنظومة — TEXLINK 4.0", "إدارة منصات الأعمال", "TEXLINK", "قيادة استراتيجية، سلاسل إمداد، تطوير أعمال"),
                ("مدير مشتريات وتوريد أقمشة", "مشتريات وتوريد", "متاجر النور", "تفاوض، تحليل تكاليف، أقمشة قطنية"),
                ("مهندس خامات ونسيج أول", "هندسة خامات", "النيل للغزل والنسيج", "ميلتون، بولار فليس، فرينش تيري، QC"),
                ("مدير تشغيل خطوط إنتاج", "إدارة تصنيع", "مصنع الدلتا للملابس", "CMT، FOB، تخطيط إنتاج، جودة"),
                ("مؤسس ومدير إبداعي", "تصميم أزياء", "كايرو ستوديو", "ستريت وير، تطوير عينات، براندات خاصة"),
                ("مدير عمليات شحن وتوزيع", "لوجيستيات", "سويفت لوجيستكس", "نقل تجاري، تتبع شحنات، تغليف"),
                ("خبير صباغة وتجهيز", "تجهيز أقمشة", "مصبغة المحلة الحديثة", "صباغة، طباعة، تطريز، ثبات ألوان"),
            ]
            for i, u in enumerate(users):
                hl, jt, comp, sk = headlines[i % len(headlines)]
                db.execute(
                    """
                    INSERT OR IGNORE INTO member_profiles
                        (user_id, profile_type, headline, job_title, company_name, location, skills, looking_for, visibility, bio)
                    VALUES (?, 'specialist', ?, ?, ?, ?, ?, 'networking', 'public', ?)
                    """,
                    (u["id"], hl, jt, comp, u["governorate"] or "القاهرة", sk, f"{hl} في قطاع الملابس والنسيج."),
                )

        # 2. Seed Industry Groups if empty
        group_ids: list[int] = []
        if db.execute("SELECT COUNT(*) AS c FROM social_groups").fetchone()["c"] == 0:
            groups = [
                ("مصنّعو الملابس الجاهزة في مصر", "garment-manufacturers-eg", "manufacturing", "ملتقى مديري المصانع ومهندسي الإنتاج لتبادل خبرات خطوط الإنتاج والـ CMT والـ FOB."),
                ("سوق الأقمشة والخامات والغزول", "fabrics-raw-materials", "sourcing", "مناقشات أسعار الخامات القطنية والميلتون والفليس ومواصفات الأثواب والموردين."),
                ("مؤسسو البراندات والـ Private Label", "private-label-founders", "brands", "مجتمع أصحاب العلامات التجارية الناشئة لتبادل تجارب العينات والتصنيع والتسويق."),
                ("مهندسو الجودة والفحص الفني (QC)", "qc-textile-engineers", "quality", "معايير الفحص الميداني، تقليل نسب الهالك، وضبط الجودة قبل التسليم."),
            ]
            for name, slug, cat, desc in groups:
                cur = db.execute(
                    "INSERT INTO social_groups (name, slug, category, description, privacy, created_by, members_count) VALUES (?, ?, ?, ?, 'public', ?, 1)",
                    (name, slug, cat, desc, admin_id),
                )
                gid = cur.lastrowid
                group_ids.append(gid)
                db.execute("INSERT OR IGNORE INTO social_group_members (group_id, user_id, role, status) VALUES (?, ?, 'admin', 'active')", (gid, admin_id))
        else:
            group_ids = [r["id"] for r in db.execute("SELECT id FROM social_groups ORDER BY id ASC").fetchall()]

        # 3. Seed Social Feed posts if empty
        if db.execute("SELECT COUNT(*) AS c FROM community_posts").fetchone()["c"] == 0:
            sample_posts = [
                (
                    users[0]["id"], None, "insight", "update",
                    "إطلاق شبكة TEXLINK 4.0 المهنية المستقلة",
                    "أهلاً بكم في TEXLINK 4.0 — الشبكة المهنية والمنظومة التجارية المتكاملة لقطاع الملابس والنسيج. يمكنكم الآن بناء ملفاتكم المهنية، التواصل المباشر مع المصانع والموردين، الانضمام للمجموعات التخصصية، والتعلم عبر أكاديمية TEXLINK.",
                    "TEXLINK4,صناعة_الملابس,شبكة_مهنية", group_ids[0] if group_ids else None, 1,
                ),
                (
                    users[min(2, len(users) - 1)]["id"], org_map.get("supplier"), "insight", "showcase",
                    "توافر أثواب ميلتون قطن سبونجي 340 جم جاهزة للتوريد",
                    "يتوفر لدينا دفعة جديدة من قماش الميلتون القطن السبونجي (80% قطن / 20% بوليستر) عرض 180 سم ومعدل فرد 1.70 متر/كجم. مناسب لتشغيلات الهوديز والسويت شيرت الشتوي. للتفاصيل أرسل رسالة مباشرة.",
                    "ميلتون,أقمشة_شتوية,هوديز,توريد", group_ids[1] if len(group_ids) > 1 else None, 0,
                ),
                (
                    users[min(3, len(users) - 1)]["id"], org_map.get("factory"), "job", "rfq",
                    "طاقة إنتاجية متاحة لتشغيلات CMT (تيشيرت وهودي)",
                    "مصنع الدلتا يعلن عن إتاحة خطي إنتاج بطاقة 800 قطعة يومياً للتشغيل بنظام CMT أو FOB خلال الشهر القادم. الحد الأدنى للتشغيل 200 قطعة للموديل مع تقارير فحص جودة QC.",
                    "تصنيع,CMT,FOB,خطوط_إنتاج", group_ids[0] if group_ids else None, 0,
                ),
                (
                    users[min(4, len(users) - 1)]["id"], org_map.get("brand"), "question", "question",
                    "ما أفضل معيار لفحص ثبات الألوان قبل اعتماد عينة الصباغة؟",
                    "نعمل على إطلاق كولكشن خريفي بـ 5 ألوان غامقة من الفرينش تيري. ما هي الاختبارات الميدانية التي تنصحون بها لضمان عدم بهتان اللون بعد الغسيل الأول؟",
                    "فرينش_تيري,صباغة,جودة,QC", group_ids[3] if len(group_ids) > 3 else None, 0,
                ),
            ]
            for uid, oid, cat, ptype, title, content, tags, gid, pinned in sample_posts:
                db.execute(
                    """
                    INSERT INTO community_posts (
                        author_user_id, author_org_id, category, post_type, title, content,
                        tags, group_id, is_pinned, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'published')
                    """,
                    (uid, oid, cat, ptype, title, content, tags, gid, pinned),
                )
                if gid:
                    db.execute("UPDATE social_groups SET posts_count = posts_count + 1 WHERE id = ?", (gid,))

        # 4. Seed Industry Media Articles if empty
        if db.execute("SELECT COUNT(*) AS c FROM media_articles").fetchone()["c"] == 0:
            articles = [
                (
                    "egypt-apparel-export-trends-2026",
                    "مؤشرات نمو صادرات الملابس الجاهزة في مصر 2026",
                    "تحليل مبسط لأبرز التحولات في طلبات التوريد، الأقمشة القطنية المستدامة، ومتطلبات الجودة للمشترين الدوليين.",
                    "يشهد قطاع الملابس الجاهزة والمنسوجات تحولاً واضحاً نحو سرعة الاستجابة (Quick Response) وصغر حجم الطلبات الأولى (Low MOQ) مع التشديد على تقارير الجودة والتتبع الكامل لسلسلة الإمداد.\n\nتركز المصانع الرائدة اليوم على:\n1. توحيد ملفات المواصفات الفنية (Tech Packs) قبل بدء العينات.\n2. تحسين استغلال القماش (Marker Efficiency) لتقليل نسب الهالك بنسبة 4–7%.\n3. اعتماد فحص QC مرحلي أثناء القص والحياكة بدلاً من الفحص النهائي فقط.",
                    "report", "تصدير,تقارير_سوق,صناعة_الملابس", 1,
                ),
                (
                    "cmt-vs-fob-guide",
                    "الفرق العملي بين التصنيع بنظام CMT ونظام FOB لأصحاب البراندات",
                    "متى تختار شراء الخامات بنفسك وإسناد التشغيل للمصنع، ومتى يكون التعاقد الكامل FOB أكثر كفاءة؟",
                    "يواجه مؤسسو العلامات التجارية قراراً محورياً عند بدء التشغيل:\n\n• نظام CMT (قص - حياكة - تشطيب): مناسب عندما تمتلك خبرة في شراء الأقمشة أو لديك مورد خامات محدد وتريد التحكم في كل تفصيلة.\n• نظام FOB (منتج كامل مغلف): يوفر وقت الإدارة ويجمع تكلفة القماش والتشغيل والاكسسوار والتغليف في سعر وحدة واضح مع التزام المصنع بالموعد النهائي.",
                    "case_study", "CMT,FOB,براندات_خاصة", 0,
                ),
                (
                    "cotton-milton-gsm-selection",
                    "دليل اختيار جرام قماش الميلتون والفرينش تيري لموسم الشتاء",
                    "كيف توازن بين التدفئة ومعدل الفرد وتكلفة القطعة النهائية عند تسعير الهوديز والسويت شيرت.",
                    "يحدد وزن القماش (GSM) ومعدل الفرد (متر/كجم) التكلفة الحقيقية للقطعة:\n• 280–300 GSM: مثالي للموديلات الخريفية الخفيفة.\n• 320–350 GSM: المعيار الأكثر طلباً للهوديز الشتوية الثقيلة.\n• 380+ GSM: موجه للبراندات الفاخرة (Heavyweight Streetwear).",
                    "trend", "أقمشة,GSM,ميلتون", 0,
                ),
            ]
            for slug, title, summary, content, cat, tags, feat in articles:
                db.execute(
                    """
                    INSERT INTO media_articles (slug, title, summary, content, category, tags, author_user_id, status, is_featured, published_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'published', ?, datetime('now'))
                    """,
                    (slug, title, summary, content, cat, tags, admin_id, feat),
                )

        # 5. Seed TEXLINK Academy Courses & Lessons if empty
        if db.execute("SELECT COUNT(*) AS c FROM academy_courses").fetchone()["c"] == 0:
            courses = [
                (
                    "launch-apparel-brand-zero-to-first-batch",
                    "تأسيس براند ملابس من الفكرة إلى أول تشغيلة إنتاج",
                    "brands", "beginner",
                    "خطوات عملية لإعداد ملف المواصفات (Tech Pack)، اختيار الخامات، اعتماد العينة الذهبية، وإطلاق أول كمية.",
                    "دورة تطبيقية شاملة لأصحاب العلامات التجارية الجدد والمصممين تغطي كامل رحلة الإنتاج في السوق المصري والإقليمي.",
                    "م. فريق TEXLINK Academy", 90, 1,
                    [
                        ("بناء ملف المواصفات الفنية (Tech Pack)", "يشمل ملف المواصفات جدول المقاسات، نوع القماش ووزنه (GSM)، أماكن الطباعة أو التطريز، وتفاصيل التيكت والتغليف. وضوح هذا الملف يقلل أخطاء العينات بنسبة كبيرة."),
                        ("حساب استهلاك القماش ومعدل الفرد", "تعلم كيفية تحويل وزن الثوب بالكيلوجرام إلى عدد أمتار باستخدام معدل الفرد، وحساب عدد القطع الممكن قصها مع إضافة نسبة هالك واقعية 5% إلى 8%."),
                        ("إدارة العينة الذهبية وفحص الجودة QC", "لا تعتمد بدء القص الكمي قبل توقيع العينة الذهبية (Golden Sample) ومطابقة الانكماش بعد الغسيل وثبات الألوان وقياسات الخياطة."),
                    ],
                ),
                (
                    "fabric-sourcing-and-costing-fundamentals",
                    "أساسيات توريد الأقمشة وحساب تكلفة الوحدة",
                    "sourcing", "intermediate",
                    "فهم أنواع الأقمشة التريكو والمنسوج، شروط الـ MOQ، وتفاصيل التسعير ومقارنة الموردين.",
                    "برنامج تدريبي موجه لفرق المشتريات والتجار لفهم بنية تكلفة القماش وتقليل مخاطر التوريد.",
                    "إدارة التوريد — TEXLINK", 75, 0,
                    [
                        ("التفرقة بين السنجل جيرسي والفرينش تيري والميلتون", "كل خامة تناسب موسماً واستخداماً مختلفاً. افهم نسب الخلط (قطن/بوليستر) وتأثيرها على السعر والانكماش والراحة."),
                        ("هيكلة طلب عرض السعر (RFQ) الاحترافي", "تأكد من ذكر العرض، الوزن، التركيب، اللون (Pantone/كارتة)، الكمية، المحافظة، ومدة التسليم المطلوبة عند طلب أي تسعير."),
                    ],
                ),
            ]
            for slug, title, cat, lvl, summary, desc, instr, dur, feat, lessons in courses:
                cur = db.execute(
                    """
                    INSERT INTO academy_courses (slug, title, category, level, summary, description, instructor_name, instructor_user_id, duration_minutes, status, is_featured)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'published', ?)
                    """,
                    (slug, title, cat, lvl, summary, desc, instr, admin_id, dur, feat),
                )
                cid = cur.lastrowid
                for idx, (lt, lc) in enumerate(lessons, start=1):
                    db.execute(
                        "INSERT INTO academy_lessons (course_id, sort_order, title, content, duration_minutes) VALUES (?, ?, ?, ?, ?)",
                        (cid, idx, lt, lc, max(15, dur // len(lessons))),
                    )

        # 6. Seed Industry Events if empty
        if db.execute("SELECT COUNT(*) AS c FROM events").fetchone()["c"] == 0:
            events_data = [
                (
                    "cairo-textile-networking-2027",
                    "ملتقى صناع الملابس والنسيج — القاهرة",
                    "networking", "offline",
                    "جلسة تواصل مهني تجمع أصحاب المصانع والموردين والبراندات لمناقشة تحديات الخامات والتوريد والتصدير.",
                    "مركز المؤتمرات — مدينة نصر", "القاهرة", "2027-01-20 14:00", 200, 1,
                ),
                (
                    "fabric-quality-online-webinar-2027",
                    "ندوة إلكترونية: فحص جودة الأقمشة وتقليل الهالك",
                    "webinar", "online",
                    "ورشة تطبيقية عن بُعد حول اختبارات الانكماش وثبات الألوان ومعايير الفحص قبل القص.",
                    "بث مباشر عبر الإنترنت", "القاهرة", "2027-01-28 19:00", 500, 0,
                ),
            ]
            for slug, title, etype, mode, desc, loc, gov, sdt, cap, feat in events_data:
                db.execute(
                    """
                    INSERT INTO events (slug, title, event_type, mode, description, location, governorate, start_datetime, capacity, organizer_user_id, status, is_featured)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'published', ?)
                    """,
                    (slug, title, etype, mode, desc, loc, gov, sdt, cap, admin_id, feat),
                )

