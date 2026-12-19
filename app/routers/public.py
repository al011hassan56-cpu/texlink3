import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Query, Request, status
from app.database import get_db
from app.models import ContactInquiryCreate, PublicServiceRequestCreate
from app.security import decode_access_token, extract_token
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/public", tags=["Institutional Public Portal"])

BUSINESS_UNITS = [
    {
        "id": "procurement_sourcing",
        "title": "التوريد والمشتريات (Procurement & Sourcing)",
        "short_desc": "إدارة توريد الأقمشة والخامات ومستلزمات الإنتاج من شبكة موردين معتمدين داخلياً.",
        "scope": [
            "جمع المواصفات الفنية للأقمشة (التركيب، الجرام، العرض، معدل الفرد)",
            "إدارة طلبات الأسعار والتفاوض والمقارنة الفنية والمالية",
            "تأمين التوريد وجدولة التسليم وفحص الجودة قبل الشحن",
        ],
        "sla": "إصدار العرض التجاري خلال 48 ساعة عمل",
    },
    {
        "id": "manufacturing_ops",
        "title": "إدارة التصنيع (Manufacturing Operations)",
        "short_desc": "تشغيل وإدارة خطوط الإنتاج لعملائنا عبر شبكة مصانع خاضعة لإشراف TEXLINK الكامل.",
        "scope": [
            "ترشيح وتخصيص خطوط الإنتاج المناسبة لنوع المنتج والكمية",
            "إدارة العينات والمقاسات والاعتمادات الفنية قبل التشغيل الكامل",
            "متابعة مراحل القص والحياكة والتشطيب وتقارير الجودة (QC)",
        ],
        "sla": "اعتماد العينة خلال 5-7 أيام عمل",
    },
    {
        "id": "wholesale_distribution",
        "title": "التجارة والتوزيع (Wholesale & Distribution)",
        "short_desc": "تنظيم صفقات الجملة وتأمين البضائع الجاهزة وربط الطلبات التجارية بمصادر التوريد.",
        "scope": [
            "توريد كميات الجملة للمتاجر والموزعين بمواصفات موحدة",
            "إدارة التسعير المجمع وتخفيض تكلفة الوحدة عبر الشراء المؤسسي",
            "تنظيم الشحن والتسليم الموثق بين المحافظات",
        ],
        "sla": "تجهيز وشحن الطلبات خلال 3-5 أيام عمل",
    },
    {
        "id": "private_label",
        "title": "البراندات الخاصة (Private Label)",
        "short_desc": "تنفيذ خط إنتاج متكامل للعلامات التجارية من الفكرة والمواصفات حتى المنتج النهائي المغلف.",
        "scope": [
            "ترجمة فكرة الكولكشن إلى مواصفات أقمشة وباترونات ومقاسات",
            "تنفيذ الطباعة والتطريز والتيكت والتغليف باسم العلامة التجارية",
            "إدارة دورة الإنتاج الكاملة بضمان الجودة ومواعيد الإطلاق",
        ],
        "sla": "إطلاق الكولكشن خلال 18-25 يوم عمل",
    },
    {
        "id": "business_development",
        "title": "الشراكات التجارية (Business Development)",
        "short_desc": "هيكلة الشراكات التجارية والمشروعات الصناعية وتطوير فرص التوريد والتصنيع المشترك.",
        "scope": [
            "تصميم هياكل الشراكة بين المستثمرين التجاريين والمصانع والموزعين",
            "تطوير العقود التجارية وجدوى التشغيل للطلبيات الكبيرة",
            "إدارة الحسابات المؤسسية وخطط التوسع الإقليمي",
        ],
        "sla": "جلسة مراجعة وهيكلة خلال 48 ساعة",
    },
]


@router.get("/overview")
def public_overview():
    with get_db() as db:
        verified_partners = db.execute(
            "SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1 AND org_type IN ('factory', 'supplier', 'carrier', 'service_provider')"
        ).fetchone()["c"]
        active_executions = db.execute("SELECT COUNT(*) AS c FROM orders WHERE status != 'cancelled'").fetchone()["c"]
        service_reqs = db.execute("SELECT COUNT(*) AS c FROM service_requests").fetchone()["c"]
        mfg_ops = db.execute("SELECT COUNT(*) AS c FROM manufacturing_requests").fetchone()["c"]
    return {
        "business_units": 5,
        "verified_partners": verified_partners,
        "active_executions": active_executions,
        "service_requests": service_reqs,
        "manufacturing_ops": mfg_ops,
    }


@router.get("/services-catalog")
def get_services_catalog():
    return BUSINESS_UNITS


@router.post("/service-requests", status_code=status.HTTP_201_CREATED)
def submit_public_service_request(payload: PublicServiceRequestCreate, request: Request):
    client_user_id = None
    client_org_id = None
    token = extract_token(request)
    if token:
        try:
            tok_data = decode_access_token(token)
            client_user_id = int(tok_data["sub"])
        except Exception:
            client_user_id = None

    req_number = f"SRV-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"

    with get_db() as db:
        if client_user_id:
            u = db.execute("SELECT active_org_id FROM users WHERE id = ?", (client_user_id,)).fetchone()
            if u:
                client_org_id = u["active_org_id"]

        cur = db.execute(
            """
            INSERT INTO service_requests (
                request_number, business_unit, client_user_id, client_org_id,
                contact_name, contact_email, contact_phone, company_name,
                governorate, title, specifications, quantity, unit,
                target_budget, expected_timeline, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitted')
            """,
            (
                req_number,
                payload.business_unit,
                client_user_id,
                client_org_id,
                payload.contact_name.strip(),
                payload.contact_email,
                payload.contact_phone.strip(),
                payload.company_name.strip(),
                payload.governorate.strip(),
                payload.title.strip(),
                payload.specifications.strip(),
                payload.quantity,
                payload.unit,
                payload.target_budget,
                payload.expected_timeline.strip(),
            ),
        )
        req_id = cur.lastrowid

        admins = db.execute("SELECT id FROM users WHERE platform_role = 'admin' AND is_active = 1").fetchall()
        for adm in admins:
            notify_user(
                db,
                adm["id"],
                "service_request",
                f"طلب خدمة جديد ({req_number})",
                f"وحدة الأعمال: {payload.business_unit} | العميل: {payload.contact_name} — {payload.title}",
                link_target=f"#service-requests/{req_id}",
            )
        if client_user_id:
            notify_user(
                db,
                client_user_id,
                "service_request",
                f"تم استلام طلب الخدمة {req_number}",
                f"يراجع فريق TEXLINK طلبك ({payload.title}) وسيتم تحديد النطاق وإعداد العرض التجاري.",
                org_id=client_org_id,
            )

        log_audit(
            db,
            client_user_id,
            client_org_id,
            "SERVICE_REQUEST_SUBMITTED",
            "service_request",
            req_id,
            f"{req_number}:{payload.business_unit}",
            request.client.host if request.client else "",
        )

    return {
        "id": req_id,
        "request_number": req_number,
        "status": "submitted",
        "message": f"تم استلام طلب الخدمة برقم مرجعي ({req_number}) بنجاح، وسيتم مراجعته من فريق TEXLINK.",
    }


@router.get("/directory")
def business_directory_compat(
    org_type: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    q: str | None = Query(default=None),
):
    """Internal/API compatibility endpoint (no longer exposed in Public Website Navigation)."""
    sql = """
        SELECT o.id, o.name, o.org_type, o.governorate, o.verification_status
        FROM organizations o
        WHERE o.is_active = 1
    """
    params: list = []
    if org_type:
        sql += " AND o.org_type = ?"
        params.append(org_type)
    if governorate:
        sql += " AND o.governorate = ?"
        params.append(governorate)
    if q:
        sql += " AND (o.name LIKE ? OR o.specialties LIKE ?)"
        like = f"%{q.strip()}%"
        params.extend([like, like])
    sql += " ORDER BY o.id DESC"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.post("/contact", status_code=status.HTTP_201_CREATED)
def submit_contact(payload: ContactInquiryCreate):
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO contact_inquiries (name, email, phone, company_name, subject, message)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.email.strip(),
                payload.phone.strip(),
                payload.company_name.strip(),
                payload.subject.strip(),
                payload.message.strip(),
            ),
        )
    return {"id": cur.lastrowid, "message": "تم استلام رسالتك بنجاح وسيتواصل معك فريق TEXLINK قريباً"}
