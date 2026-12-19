"""Business Network & Public Business Profiles Router."""

import secrets
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import assert_org_role, get_current_user, is_admin_user, optional_current_user, require_active_org
from app.services.audit import log_audit, notify_org_members
from app.services.common import normalize_pagination

router = APIRouter(prefix="/api/network", tags=["Business Network & Profiles"])


class CollaborationRequestCreate(BaseModel):
    sender_name: str = Field(..., min_length=2, max_length=120)
    sender_email: str = Field(..., min_length=5, max_length=160)
    sender_phone: str = Field(default="", max_length=30)
    subject: str = Field(..., min_length=3, max_length=200)
    inquiry_type: Literal["cooperation", "quotation", "sample", "partnership", "general"] = "cooperation"
    message: str = Field(..., min_length=5, max_length=2000)


class CollaborationReplyUpdate(BaseModel):
    status: Literal["read", "replied", "accepted", "declined", "closed"]
    reply_notes: str = Field(default="", max_length=1500)


class ServiceCreate(BaseModel):
    service_name: str = Field(..., min_length=2, max_length=160)
    service_type: Literal["dyeing", "printing", "embroidery", "pattern_making", "qc_inspection", "shipping", "packaging", "other"] = "other"
    governorate: str = Field(default="القاهرة", max_length=60)
    pricing_model: str = Field(default="", max_length=160)
    turnaround_days: int = Field(default=3, ge=1, le=365)
    description: str = Field(default="", max_length=1000)


class ExtendedOrgUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    governorate: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    description: Optional[str] = None
    specialties: Optional[str] = None
    moq: Optional[int] = Field(default=None, ge=0)
    production_capacity_text: Optional[str] = None
    logo_url: Optional[str] = None


@router.get("/companies")
def list_network_companies(
    org_type: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    country: str | None = Query(default=None),
    verified_only: bool = Query(default=False),
    q: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
    paginated: bool = Query(default=False),
):
    from_where = """
        FROM organizations o
        LEFT JOIN factory_profiles fp ON fp.org_id = o.id
        WHERE o.is_active = 1 AND o.account_status = 'active'
    """
    params: list = []
    if org_type:
        from_where += " AND o.org_type = ?"
        params.append(org_type)
    if governorate:
        from_where += " AND o.governorate = ?"
        params.append(governorate)
    if country:
        from_where += " AND o.country = ?"
        params.append(country)
    if verified_only:
        from_where += " AND o.verification_status = 'verified'"
    if q and q.strip():
        like = f"%{q.strip()}%"
        from_where += " AND (o.name LIKE ? OR o.specialties LIKE ? OR o.description LIKE ? OR o.city LIKE ?)"
        params.extend([like, like, like, like])

    select_sql = """
        SELECT o.id, o.name, o.slug, o.org_type, o.governorate, o.country, o.city,
               o.description, o.specialties, o.verification_status, o.membership_status,
               o.account_status, o.moq, o.production_capacity_text, o.logo_url,
               o.rating_avg, o.rating_count, o.is_demo, o.created_at,
               fp.daily_capacity_units, fp.available_capacity_pct, fp.min_order_qty,
               (SELECT COUNT(*) FROM catalog_items c WHERE c.org_id = o.id AND c.is_public = 1) AS products_count,
               (SELECT COUNT(*) FROM services_directory s WHERE s.org_id = o.id AND s.is_active = 1) AS services_count
    """
    order_sql = " ORDER BY (o.verification_status = 'verified') DESC, o.rating_avg DESC, o.id DESC"
    lim, off = normalize_pagination(limit, offset, default_limit=50)
    with get_db() as db:
        if paginated:
            total = int(db.execute(f"SELECT COUNT(*) AS c {from_where}", params).fetchone()["c"])
            rows = db.execute(f"{select_sql} {from_where} {order_sql} LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
            return {"items": [dict(r) for r in rows], "total": total, "limit": lim, "offset": off}
        rows = db.execute(f"{select_sql} {from_where} {order_sql} LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
    return [dict(r) for r in rows]


@router.get("/companies/{org_id}")
def get_public_business_profile(org_id: int):
    with get_db() as db:
        org = db.execute(
            """
            SELECT o.id, o.name, o.slug, o.org_type, o.governorate, o.country, o.city,
                   o.address, o.phone, o.email, o.website, o.description, o.specialties,
                   o.verification_status, o.membership_status, o.account_status, o.moq,
                   o.production_capacity_text, o.logo_url, o.cover_url, o.year_founded,
                   o.rating_avg, o.rating_count, o.is_demo, o.created_at
            FROM organizations o
            WHERE o.id = ? AND o.is_active = 1
            """,
            (org_id,),
        ).fetchone()
        if not org:
            raise HTTPException(status_code=404, detail="ملف الشركة غير موجود")
        fp = db.execute("SELECT * FROM factory_profiles WHERE org_id = ?", (org_id,)).fetchone()
        products = db.execute(
            "SELECT * FROM catalog_items WHERE org_id = ? AND is_public = 1 ORDER BY id DESC",
            (org_id,),
        ).fetchall()
        services = db.execute(
            "SELECT * FROM services_directory WHERE org_id = ? AND is_active = 1 ORDER BY id DESC",
            (org_id,),
        ).fetchall()
        media = db.execute(
            """
            SELECT id, original_filename, mime_type, file_size, created_at
            FROM documents
            WHERE org_id = ? AND entity_type = 'company_media' AND visibility = 'public'
            ORDER BY id DESC LIMIT 20
            """,
            (org_id,),
        ).fetchall()
        reviews = db.execute(
            """
            SELECT r.rating, r.quality_rating, r.timeliness_rating, r.comment, r.created_at,
                   ro.name AS reviewer_name
            FROM order_reviews r
            JOIN organizations ro ON ro.id = r.reviewer_org_id
            WHERE r.reviewed_org_id = ?
            ORDER BY r.id DESC LIMIT 10
            """,
            (org_id,),
        ).fetchall()
    return {
        "company": dict(org),
        "factory_profile": dict(fp) if fp else None,
        "products": [dict(p) for p in products],
        "services": [dict(s) for s in services],
        "media": [dict(m) | {"url": f"/api/documents/{m['id']}/download"} for m in media],
        "reviews": [dict(rv) for rv in reviews],
    }


@router.put("/companies/{org_id}/profile")
def update_business_profile(org_id: int, payload: ExtendedOrgUpdate, user: dict = Depends(get_current_user)):
    assert_org_role(user, org_id, ("owner", "manager"))
    with get_db() as db:
        existing = db.execute("SELECT id FROM organizations WHERE id = ?", (org_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="الشركة غير موجودة")
        db.execute(
            """
            UPDATE organizations
            SET name = COALESCE(?, name),
                governorate = COALESCE(?, governorate),
                country = COALESCE(?, country),
                city = COALESCE(?, city),
                address = COALESCE(?, address),
                phone = COALESCE(?, phone),
                email = COALESCE(?, email),
                website = COALESCE(?, website),
                description = COALESCE(?, description),
                specialties = COALESCE(?, specialties),
                moq = COALESCE(?, moq),
                production_capacity_text = COALESCE(?, production_capacity_text),
                logo_url = COALESCE(?, logo_url),
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                payload.name,
                payload.governorate,
                payload.country,
                payload.city,
                payload.address,
                payload.phone,
                payload.email,
                payload.website,
                payload.description,
                payload.specialties,
                payload.moq,
                payload.production_capacity_text,
                payload.logo_url,
                org_id,
            ),
        )
        log_audit(db, user["id"], org_id, "BUSINESS_PROFILE_UPDATED", "organization", org_id)
    return {"message": "تم تحديث ملف الشركة العام بنجاح"}


@router.post("/services", status_code=status.HTTP_201_CREATED)
def add_company_service(payload: ServiceCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO services_directory (org_id, service_name, service_type, governorate, pricing_model, turnaround_days, description)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                org_id,
                payload.service_name.strip(),
                payload.service_type,
                payload.governorate,
                payload.pricing_model,
                payload.turnaround_days,
                payload.description,
            ),
        )
        log_audit(db, user["id"], org_id, "SERVICE_ADDED", "service", cur.lastrowid, payload.service_name)
    return {"id": cur.lastrowid, "message": "تمت إضافة الخدمة إلى ملف الشركة"}


@router.get("/services/mine")
def list_my_services(user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        rows = db.execute("SELECT * FROM services_directory WHERE org_id = ? ORDER BY id DESC", (org_id,)).fetchall()
    return [dict(r) for r in rows]


@router.post("/companies/{org_id}/inquire", status_code=status.HTTP_201_CREATED)
def send_collaboration_request(
    org_id: int,
    payload: CollaborationRequestCreate,
    user: dict | None = Depends(optional_current_user),
):
    if "@" not in payload.sender_email:
        raise HTTPException(status_code=400, detail="البريد الإلكتروني غير صالح")
    req_num = f"COL-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"
    with get_db() as db:
        target = db.execute("SELECT id, name FROM organizations WHERE id = ? AND is_active = 1", (org_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="الشركة المستهدفة غير موجودة")
        cur = db.execute(
            """
            INSERT INTO collaboration_requests (
                request_number, from_user_id, from_org_id, target_org_id,
                sender_name, sender_email, sender_phone, subject, inquiry_type, message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req_num,
                user["id"] if user else None,
                user.get("active_org_id") if user else None,
                org_id,
                payload.sender_name.strip(),
                payload.sender_email.strip().lower(),
                payload.sender_phone.strip(),
                payload.subject.strip(),
                payload.inquiry_type,
                payload.message.strip(),
            ),
        )
        notify_org_members(
            db,
            org_id,
            "system",
            f"طلب تعاون جديد ({req_num})",
            f"من {payload.sender_name}: {payload.subject}",
            link_target="#network",
        )
        log_audit(db, user["id"] if user else None, user.get("active_org_id") if user else None, "COLLAB_REQUEST_SENT", "collaboration_request", cur.lastrowid, req_num)
    return {"id": cur.lastrowid, "request_number": req_num, "message": "تم إرسال طلب التعاون بنجاح إلى الشركة"}


@router.get("/inquiries")
def list_collaboration_inquiries(direction: str = Query(default="incoming"), user: dict = Depends(get_current_user)):
    with get_db() as db:
        if is_admin_user(user) and direction == "all":
            rows = db.execute(
                """
                SELECT cr.*, o.name AS target_org_name
                FROM collaboration_requests cr
                JOIN organizations o ON o.id = cr.target_org_id
                ORDER BY cr.id DESC
                """
            ).fetchall()
        elif direction == "sent":
            rows = db.execute(
                """
                SELECT cr.*, o.name AS target_org_name
                FROM collaboration_requests cr
                JOIN organizations o ON o.id = cr.target_org_id
                WHERE cr.from_user_id = ?
                ORDER BY cr.id DESC
                """,
                (user["id"],),
            ).fetchall()
        else:
            oid = user.get("active_org_id")
            if not oid:
                return []
            rows = db.execute(
                """
                SELECT cr.*, o.name AS target_org_name
                FROM collaboration_requests cr
                JOIN organizations o ON o.id = cr.target_org_id
                WHERE cr.target_org_id = ?
                ORDER BY cr.id DESC
                """,
                (oid,),
            ).fetchall()
    return [dict(r) for r in rows]


@router.put("/inquiries/{inquiry_id}")
def respond_collaboration_inquiry(inquiry_id: int, payload: CollaborationReplyUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        inq = db.execute("SELECT * FROM collaboration_requests WHERE id = ?", (inquiry_id,)).fetchone()
        if not inq:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        if not is_admin_user(user) and user.get("active_org_id") != inq["target_org_id"]:
            raise HTTPException(status_code=403, detail="غير مصرح لك بالرد على هذا الطلب")
        db.execute(
            """
            UPDATE collaboration_requests
            SET status = ?, reply_notes = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.reply_notes.strip(), inquiry_id),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "COLLAB_REQUEST_UPDATED", "collaboration_request", inquiry_id, payload.status)
    return {"message": "تم تحديث حالة طلب التعاون"}
