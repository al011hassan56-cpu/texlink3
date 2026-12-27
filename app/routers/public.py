import hashlib
import json
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field
from app.config import settings
from app.database import get_db
from app.models import ContactInquiryCreate, PublicServiceRequestCreate
from app.routers.documents import _check_magic_bytes
from app.security import decode_access_token, extract_token
from app.services.audit import log_audit, notify_user
from app.services import storage as obj_storage
from app.services.email_service import send_admin_order_alert

router = APIRouter(prefix="/api/public", tags=["Institutional Public Portal"])

_ORDER_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_MAX_ORDER_IMAGE_BYTES = 5 * 1024 * 1024
_EG_PHONE_RE = re.compile(r"^(?:\+?20)?(01[0125]\d{8})$")
_EG_PHONE_NO_ZERO_RE = re.compile(r"^\+?20(1[0125]\d{8})$")
_PII_PATTERN = re.compile(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}|(?:\+?20|0)1[0125]\d{8})")


def _normalize_eg_whatsapp(raw: str) -> str | None:
    cleaned = re.sub(r"[\s\-()]+", "", (raw or "").strip())
    m = _EG_PHONE_RE.match(cleaned)
    if m:
        return f"+2{m.group(1)}"
    m2 = _EG_PHONE_NO_ZERO_RE.match(cleaned)
    if m2:
        return f"+20{m2.group(1)}"
    return None


def _sanitize_meta_str(val: str, max_len: int = 80) -> str:
    s = (val or "").strip()[:max_len]
    if _PII_PATTERN.search(s):
        return ""
    return s


class PublicAnalyticsEvent(BaseModel):
    event_name: Literal["page_view", "cta_click", "form_start", "form_submit"]
    variant: Literal["A", "B", ""] = ""
    utm_source: str = Field(default="", max_length=80)
    utm_campaign: str = Field(default="", max_length=80)
    utm_content: str = Field(default="", max_length=80)
    visitor_id: str = Field(default="", max_length=80)
    dedupe_key: str = Field(default="", max_length=80)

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


@router.post("/order-requests", status_code=status.HTTP_201_CREATED)
async def submit_guest_order_request(
    request: Request,
    product_type: str = Form(...),
    quantity: float = Form(...),
    delivery_date: str = Form(...),
    whatsapp_number: str = Form(...),
    notes: str = Form(""),
    website: str = Form(""),  # Honeypot anti-spam field
    idempotency_key: str = Form(""),
    ab_variant: str = Form(""),
    utm_source: str = Form(""),
    utm_campaign: str = Form(""),
    utm_content: str = Form(""),
    visitor_id: str = Form(""),
    attachment: UploadFile | None = File(None),
):
    # Honeypot spam rejection (do not reveal mechanism details)
    if (website or "").strip():
        raise HTTPException(status_code=400, detail="تعذر إرسال الطلب، يرجى التحقق من البيانات والمحاولة مجدداً")

    ptype = product_type.strip()
    if len(ptype) < 2 or len(ptype) > 160:
        raise HTTPException(status_code=422, detail="يرجى إدخال نوع القطعة بشكل واضح (حرفان إلى 160 حرفاً)")
    if quantity <= 0 or quantity > 10_000_000:
        raise HTTPException(status_code=422, detail="يرجى إدخال كمية صالحة أكبر من صفر")
    ddate = delivery_date.strip()
    if len(ddate) < 6 or len(ddate) > 40:
        raise HTTPException(status_code=422, detail="يرجى تحديد ميعاد التسليم المطلوب")
    norm_phone = _normalize_eg_whatsapp(whatsapp_number)
    if not norm_phone:
        raise HTTPException(status_code=422, detail="يرجى إدخال رقم واتساب مصري صحيح (مثال: 01012345678)")
    clean_notes = notes.strip()[:2000]
    clean_variant = ab_variant.strip().upper()
    if clean_variant not in ("A", "B"):
        clean_variant = ""
    idem = idempotency_key.strip()[:80]
    src = _sanitize_meta_str(utm_source)
    camp = _sanitize_meta_str(utm_campaign)
    cont = _sanitize_meta_str(utm_content)
    vid = _sanitize_meta_str(visitor_id)

    client_user_id = None
    token = extract_token(request)
    if token:
        try:
            client_user_id = int(decode_access_token(token)["sub"])
        except Exception:
            client_user_id = None

    # Validate optional image attachment before opening DB transaction
    img_raw: bytes | None = None
    img_ext = ""
    img_orig = ""
    img_ct = ""
    if attachment and attachment.filename:
        img_orig = (attachment.filename or "ref").replace("\\", "/").split("/")[-1][:160]
        img_ext = Path(img_orig).suffix.lower()
        if img_ext not in _ORDER_IMAGE_EXTS:
            raise HTTPException(status_code=400, detail="يُسمح فقط برفع صور بصيغة PNG أو JPG أو JPEG أو WEBP")
        img_ct = (attachment.content_type or "application/octet-stream").lower()
        if img_ct not in ("image/png", "image/jpeg", "image/webp", "application/octet-stream"):
            raise HTTPException(status_code=400, detail="نوع محتوى الصورة غير مسموح به")
        img_raw = await attachment.read()
        if not img_raw:
            raise HTTPException(status_code=400, detail="ملف الصورة فارغ")
        if len(img_raw) > _MAX_ORDER_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="حجم الصورة يتجاوز الحد الأقصى (5 ميجابايت)")
        if not _check_magic_bytes(img_ext, img_raw):
            raise HTTPException(status_code=400, detail="محتوى الصورة لا يطابق صيغتها")

    with get_db() as db:
        # Idempotency check prevents duplicate orders on double-submit/retry
        if idem:
            dup = db.execute(
                "SELECT id, request_number, status FROM service_requests WHERE idempotency_key = ?",
                (idem,),
            ).fetchone()
            if dup:
                return {
                    "id": dup["id"],
                    "request_number": dup["request_number"],
                    "status": dup["status"],
                    "duplicate": True,
                    "message": "تم استلام طلبك بالفعل بنجاح.",
                }

        client_org_id = None
        if client_user_id:
            u = db.execute("SELECT active_org_id FROM users WHERE id = ?", (client_user_id,)).fetchone()
            if u:
                client_org_id = u["active_org_id"]

        admins = db.execute("SELECT id FROM users WHERE platform_role = 'admin' AND is_active = 1 ORDER BY id ASC").fetchall()
        attachment_doc_id = None
        stored_key: str | None = None
        if img_raw is not None:
            owner_id = client_user_id or (admins[0]["id"] if admins else None)
            if not owner_id:
                raise HTTPException(status_code=400, detail="تعذر حفظ المرفق حالياً، يرجى الإرسال بدون صورة")
            stored_key = f"{uuid.uuid4().hex}{img_ext}"
            real_ct = img_ct if img_ct.startswith("image/") else f"image/{img_ext.lstrip('.').replace('jpg','jpeg')}"
            try:
                obj_storage.put_object(stored_key, img_raw, real_ct, allow_ephemeral=False)
            except Exception as exc:
                raise HTTPException(status_code=503 if "Cloudflare R2" in str(exc) else 502, detail=str(exc) if "Cloudflare R2" in str(exc) else "تعذر حفظ صورة المرفق حالياً، يرجى المحاولة مجدداً") from exc
            dcur = db.execute(
                """
                INSERT INTO documents (
                    owner_user_id, org_id, entity_type, entity_id,
                    original_filename, stored_filename, mime_type, file_size, visibility, sha256_hex
                )
                VALUES (?, ?, 'order_request', NULL, ?, ?, ?, ?, 'admin_only', ?)
                """,
                (owner_id, client_org_id, img_orig, stored_key, real_ct, len(img_raw), hashlib.sha256(img_raw).hexdigest()),
            )
            attachment_doc_id = dcur.lastrowid

        req_number = f"SRV-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"
        specs = f"نوع القطعة: {ptype}\nالكمية: {quantity:g} قطعة\nميعاد التسليم المطلوب: {ddate}"
        if clean_notes:
            specs += f"\nملاحظات: {clean_notes}"

        try:
            cur = db.execute(
                """
                INSERT INTO service_requests (
                    request_number, business_unit, client_user_id, client_org_id,
                    contact_name, contact_email, contact_phone, company_name,
                    governorate, title, specifications, quantity, unit,
                    expected_timeline, status, attachment_doc_id, ab_variant,
                    utm_source, utm_campaign, utm_content, visitor_id, idempotency_key
                )
                VALUES (?, 'manufacturing_ops', ?, ?, 'عميل طلب تصنيع', '', ?, '', 'مصر', ?, ?, ?, 'قطعة', ?, 'submitted', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    req_number,
                    client_user_id,
                    client_org_id,
                    norm_phone,
                    f"طلب تصنيع: {ptype}"[:180],
                    specs,
                    quantity,
                    ddate,
                    attachment_doc_id,
                    clean_variant,
                    src,
                    camp,
                    cont,
                    vid,
                    idem,
                ),
            )
        except Exception:
            if stored_key:
                obj_storage.delete_object(stored_key)
            raise

        req_id = cur.lastrowid
        if attachment_doc_id:
            db.execute("UPDATE documents SET entity_id = ? WHERE id = ?", (req_id, attachment_doc_id))

        for adm in admins:
            notify_user(
                db,
                adm["id"],
                "service_request",
                f"طلب تصنيع جديد ({req_number})",
                f"{ptype} — الكمية: {quantity:g} — التسليم: {ddate}",
                link_target="#admin4",
            )

        # Log non-PII analytics event & audit entry (never store WhatsApp number in analytics!)
        db.execute(
            "INSERT INTO analytics_events (user_id, event_name, entity_type, entity_id, meta_json) VALUES (?, 'form_submit', 'service_request', ?, ?)",
            (
                client_user_id,
                req_id,
                json.dumps({"variant": clean_variant, "utm_source": src, "utm_campaign": camp, "utm_content": cont, "visitor_id": vid}, ensure_ascii=False),
            ),
        )
        log_audit(
            db,
            client_user_id,
            client_org_id,
            "ORDER_REQUEST_SUBMITTED",
            "service_request",
            req_id,
            f"{req_number}:variant={clean_variant}:has_img={bool(attachment_doc_id)}",
            request.client.host if request.client else "",
        )

    # Optional real admin email notification (never contains customer WhatsApp number)
    import os as _os
    alert_email = (_os.getenv("TEXLINK_ADMIN_ALERT_EMAIL") or "").strip()
    if alert_email:
        send_admin_order_alert(alert_email, req_number, ptype, quantity, ddate)

    return {
        "id": req_id,
        "request_number": req_number,
        "status": "submitted",
        "variant": clean_variant,
        "has_attachment": bool(attachment_doc_id),
        "message": f"تم استلام طلب التصنيع بنجاح برقم ({req_number})، وسيتم مراجعته والتواصل معك عبر واتساب.",
    }


@router.post("/analytics/event", status_code=status.HTTP_201_CREATED)
def record_public_analytics_event(payload: PublicAnalyticsEvent, request: Request):
    vid = _sanitize_meta_str(payload.visitor_id)
    src = _sanitize_meta_str(payload.utm_source)
    camp = _sanitize_meta_str(payload.utm_campaign)
    cont = _sanitize_meta_str(payload.utm_content)
    dkey = _sanitize_meta_str(payload.dedupe_key)
    meta = {
        "variant": payload.variant,
        "utm_source": src,
        "utm_campaign": camp,
        "utm_content": cont,
        "visitor_id": vid,
        "dedupe_key": dkey,
    }
    meta_json = json.dumps(meta, ensure_ascii=False)
    with get_db() as db:
        if vid and dkey:
            dup = db.execute(
                """
                SELECT id FROM analytics_events
                WHERE event_name = ? AND created_at >= datetime('now', '-10 minutes')
                  AND meta_json LIKE ? AND meta_json LIKE ?
                LIMIT 1
                """,
                (payload.event_name, f'%"visitor_id": "{vid}"%', f'%"dedupe_key": "{dkey}"%'),
            ).fetchone()
            if dup:
                return {"ok": True, "deduped": True}
        db.execute(
            "INSERT INTO analytics_events (user_id, event_name, entity_type, entity_id, meta_json) VALUES (NULL, ?, 'conversion', NULL, ?)",
            (payload.event_name, meta_json),
        )
    return {"ok": True, "deduped": False}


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
