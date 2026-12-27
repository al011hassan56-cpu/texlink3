"""TEXLINK Enterprise Admin Control Center Router (/api/admin/enterprise).

Strictly reuses the existing SQLite/PostgreSQL database, existing auth/JWT/HttpOnly cookie flow,
existing role_permissions RBAC tables, and existing audit_logs.
Zero parallel login systems, zero deleted entities, zero hardcoded passwords, zero mock data.
"""

from __future__ import annotations

import csv
import io
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from app.database import get_db
from app.security import (
    ADMIN_ROLE_CODES,
    get_current_user,
    hash_password,
    is_super_admin_user,
    require_admin_perm,
    require_super_admin,
)
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/admin/enterprise", tags=["Enterprise Admin Control Center"])

_FORBIDDEN_SETTING_SUBSTRINGS = ("secret", "password", "api_key", "token", "dsn", "database_url", "private_key")
_ADMIN_ROLE_LITERAL = Literal[
    "super_admin",
    "admin",
    "content_manager",
    "verification_manager",
    "marketplace_manager",
    "support_manager",
    "analyst",
]


def _count(db, sql: str, params: tuple = ()) -> int:
    try:
        row = db.execute(sql, params).fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except Exception:
        return 0


def _safe_csv_cell(val) -> str:
    s = "" if val is None else str(val)
    # Mitigate Excel formula injection (=, +, -, @)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


# ---------- 0. Current Admin Access Context ----------
@router.get("/me")
def enterprise_admin_me(user: dict = Depends(require_admin_perm("ent.overview"))):
    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "platform_role": user.get("platform_role"),
        "account_type": user.get("account_type"),
        "is_super_admin": is_super_admin_user(user),
        "permissions": user.get("permissions") or [],
    }


# ---------- 1. Executive Dashboard Overview (12 Real KPIs + Comparisons + Alerts) ----------
@router.get("/overview")
def enterprise_overview(_admin: dict = Depends(require_admin_perm("ent.overview"))):
    with get_db() as db:
        kpis = {
            "total_users": _count(db, "SELECT COUNT(*) FROM users"),
            "active_users": _count(db, "SELECT COUNT(*) FROM users WHERE is_active = 1"),
            "verified_users": _count(db, "SELECT COUNT(*) FROM users WHERE is_verified = 1"),
            "factories": _count(db, "SELECT COUNT(*) FROM organizations WHERE is_active = 1 AND org_type = 'factory'"),
            "suppliers": _count(db, "SELECT COUNT(*) FROM organizations WHERE is_active = 1 AND org_type = 'supplier'"),
            "brands": _count(db, "SELECT COUNT(*) FROM organizations WHERE is_active = 1 AND org_type = 'brand'"),
            "service_providers": _count(db, "SELECT COUNT(*) FROM organizations WHERE is_active = 1 AND org_type IN ('service_provider', 'carrier')"),
            "products_materials": _count(db, "SELECT COUNT(*) FROM catalog_items WHERE is_public = 1"),
            "services_listings": _count(db, "SELECT COUNT(*) FROM services_directory WHERE is_active = 1"),
            "commercial_orders": _count(db, "SELECT COUNT(*) FROM orders"),
            "manufacturing_requests": _count(db, "SELECT COUNT(*) FROM service_requests"),
            "collaboration_opportunities": _count(db, "SELECT COUNT(*) FROM business_inquiries") + _count(db, "SELECT COUNT(*) FROM collaboration_requests"),
            "posts_total": _count(db, "SELECT COUNT(*) FROM community_posts WHERE status = 'published'"),
            "interactions_total": _count(db, "SELECT COUNT(*) FROM community_reactions") + _count(db, "SELECT COUNT(*) FROM community_comments WHERE status = 'published'"),
            "pending_verifications": _count(db, "SELECT COUNT(*) FROM v4_verification_requests WHERE status = 'pending'"),
            "pending_reports": _count(db, "SELECT COUNT(*) FROM v4_reports WHERE status = 'pending'"),
            "pending_articles": _count(db, "SELECT COUNT(*) FROM media_articles WHERE status = 'pending_review'"),
            "active_groups": _count(db, "SELECT COUNT(*) FROM social_groups WHERE is_active = 1"),
            "events_total": _count(db, "SELECT COUNT(*) FROM events WHERE status = 'published'"),
        }
        periods = {
            "users_last_7d": _count(db, "SELECT COUNT(*) FROM users WHERE created_at >= datetime('now', '-7 days')"),
            "users_prev_7d": _count(db, "SELECT COUNT(*) FROM users WHERE created_at >= datetime('now', '-14 days') AND created_at < datetime('now', '-7 days')"),
            "orgs_last_7d": _count(db, "SELECT COUNT(*) FROM organizations WHERE created_at >= datetime('now', '-7 days')"),
            "orgs_prev_7d": _count(db, "SELECT COUNT(*) FROM organizations WHERE created_at >= datetime('now', '-14 days') AND created_at < datetime('now', '-7 days')"),
            "posts_last_7d": _count(db, "SELECT COUNT(*) FROM community_posts WHERE created_at >= datetime('now', '-7 days')"),
            "posts_prev_7d": _count(db, "SELECT COUNT(*) FROM community_posts WHERE created_at >= datetime('now', '-14 days') AND created_at < datetime('now', '-7 days')"),
            "orders_last_7d": _count(db, "SELECT COUNT(*) FROM service_requests WHERE created_at >= datetime('now', '-7 days')"),
            "orders_prev_7d": _count(db, "SELECT COUNT(*) FROM service_requests WHERE created_at >= datetime('now', '-14 days') AND created_at < datetime('now', '-7 days')"),
        }
        alerts = []
        if kpis["pending_verifications"] > 0:
            alerts.append({"level": "warn", "section": "orgs", "text": f"{kpis['pending_verifications']} طلب توثيق بانتظار المراجعة"})
        if kpis["pending_reports"] > 0:
            alerts.append({"level": "danger", "section": "content", "text": f"{kpis['pending_reports']} بلاغ محتوى مفتوح"})
        if kpis["pending_articles"] > 0:
            alerts.append({"level": "info", "section": "content", "text": f"{kpis['pending_articles']} مقال بانتظار الاعتماد"})
        new_sr = _count(db, "SELECT COUNT(*) FROM service_requests WHERE status = 'submitted'")
        if new_sr > 0:
            alerts.append({"level": "info", "section": "marketplace", "text": f"{new_sr} طلب تصنيع/خدمة جديد بانتظار المراجعة"})

        recent_activity = [
            dict(r) for r in db.execute(
                """
                SELECT a.id, a.action, a.entity_type, a.entity_id, a.details, a.created_at,
                       COALESCE(u.full_name, 'نظام') AS actor_name
                FROM audit_logs a
                LEFT JOIN users u ON u.id = a.actor_user_id
                ORDER BY a.id DESC LIMIT 12
                """
            ).fetchall()
        ]
        top_govs = [
            dict(r) for r in db.execute(
                """
                SELECT COALESCE(NULLIF(governorate, ''), 'غير محدد') AS governorate, COUNT(*) AS cnt
                FROM organizations WHERE is_active = 1
                GROUP BY governorate ORDER BY cnt DESC LIMIT 6
                """
            ).fetchall()
        ]
        from app.database import check_db_health
        from app.services.storage import get_storage_status
        from app.services.email_service import get_email_status
        return {
            "kpis": kpis,
            "periods": periods,
            "alerts": alerts,
            "recent_activity": recent_activity,
            "top_governorates": top_govs,
            "health": {
                "database": check_db_health(),
                "storage": get_storage_status(),
                "email": get_email_status(),
            },
        }


# ---------- 2. User Management ----------
@router.get("/users")
def ent_list_users(
    q: str = Query(default=""),
    account_type: str = Query(default=""),
    is_active: Optional[int] = Query(default=None),
    is_verified: Optional[int] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: dict = Depends(require_admin_perm("ent.users.view")),
):
    sql = """
        SELECT u.id, u.full_name, u.email, u.phone, u.platform_role, u.account_type,
               u.governorate, u.is_verified, u.is_active, u.active_org_id, u.created_at,
               (SELECT o.name FROM organizations o WHERE o.id = u.active_org_id) AS org_name
        FROM users u WHERE 1=1
    """
    params: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (u.full_name LIKE ? OR u.email LIKE ? OR COALESCE(u.phone,'') LIKE ?)"
        params.extend([like, like, like])
    if account_type.strip():
        sql += " AND u.account_type = ?"
        params.append(account_type.strip())
    if is_active in (0, 1):
        sql += " AND u.is_active = ?"
        params.append(is_active)
    if is_verified in (0, 1):
        sql += " AND u.is_verified = ?"
        params.append(is_verified)

    count_sql = f"SELECT COUNT(*) FROM ({sql}) t"
    sql += " ORDER BY u.id DESC LIMIT ? OFFSET ?"
    with get_db() as db:
        total = _count(db, count_sql, tuple(params))
        rows = [dict(r) for r in db.execute(sql, tuple(params + [limit, offset])).fetchall()]
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


@router.get("/users/{user_id}")
def ent_get_user_detail(user_id: int, _admin: dict = Depends(require_admin_perm("ent.users.view"))):
    with get_db() as db:
        u = db.execute(
            """
            SELECT id, full_name, email, phone, platform_role, account_type, governorate,
                   bio, is_verified, is_active, active_org_id, created_at, updated_at
            FROM users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        orgs = [
            dict(r) for r in db.execute(
                """
                SELECT o.id, o.name, o.org_type, o.verification_status, om.role
                FROM organization_members om JOIN organizations o ON o.id = om.org_id
                WHERE om.user_id = ?
                """,
                (user_id,),
            ).fetchall()
        ]
        posts = [
            dict(r) for r in db.execute(
                "SELECT id, title, category, status, created_at FROM community_posts WHERE author_user_id = ? ORDER BY id DESC LIMIT 10",
                (user_id,),
            ).fetchall()
        ]
        logs = [
            dict(r) for r in db.execute(
                "SELECT id, action, entity_type, entity_id, details, created_at FROM audit_logs WHERE actor_user_id = ? OR (entity_type = 'user' AND entity_id = ?) ORDER BY id DESC LIMIT 20",
                (user_id, user_id),
            ).fetchall()
        ]
    return {"user": dict(u), "organizations": orgs, "recent_posts": posts, "activity": logs}


class EntUserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    governorate: Optional[str] = Field(default=None, max_length=60)
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None
    reason: str = Field(default="", max_length=300)


@router.put("/users/{user_id}")
def ent_update_user(
    user_id: int,
    payload: EntUserUpdate,
    request: Request,
    admin: dict = Depends(require_admin_perm("ent.users.manage")),
):
    with get_db() as db:
        u = db.execute("SELECT id, full_name, platform_role, account_type, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        target_is_admin = u["platform_role"] == "admin" or (u["account_type"] or "") in ADMIN_ROLE_CODES
        if target_is_admin and not is_super_admin_user(admin):
            raise HTTPException(status_code=403, detail="فقط المدير الأعلى (Super Admin) يمكنه تعديل حسابات المديرين")
        if user_id == admin["id"] and payload.is_active is False:
            raise HTTPException(status_code=400, detail="لا يمكنك تعطيل حسابك النشط")

        sets = []
        params: list = []
        if payload.full_name is not None:
            sets.append("full_name = ?")
            params.append(payload.full_name.strip())
        if payload.phone is not None:
            sets.append("phone = ?")
            params.append(payload.phone.strip())
        if payload.governorate is not None:
            sets.append("governorate = ?")
            params.append(payload.governorate.strip())
        if payload.is_verified is not None:
            sets.append("is_verified = ?")
            params.append(1 if payload.is_verified else 0)
        if payload.is_active is not None:
            sets.append("is_active = ?")
            params.append(1 if payload.is_active else 0)
            sets.append("token_version = COALESCE(token_version, 1) + 1")
        if not sets:
            return {"id": user_id, "message": "لا توجد تغييرات"}
        sets.append("updated_at = datetime('now')")
        params.append(user_id)
        db.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", tuple(params))
        log_audit(
            db, admin["id"], admin.get("active_org_id"),
            "ENT_USER_UPDATED", "user", user_id,
            f"active={payload.is_active} verified={payload.is_verified} {payload.reason}".strip(),
            request.client.host if request.client else "",
        )
    return {"id": user_id, "message": "تم تحديث بيانات المستخدم وحفظها"}


# ---------- 3. Factory, Supplier & Organization Management ----------
@router.get("/orgs")
def ent_list_orgs(
    q: str = Query(default=""),
    org_type: str = Query(default=""),
    verification_status: str = Query(default=""),
    is_active: Optional[int] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: dict = Depends(require_admin_perm("ent.orgs.view")),
):
    sql = """
        SELECT o.id, o.name, o.slug, o.org_type, o.governorate, o.city, o.phone, o.email,
               o.specialties, o.verification_status, o.is_active, o.account_status,
               o.created_at, u.full_name AS owner_name, u.email AS owner_email,
               (SELECT COUNT(*) FROM catalog_items c WHERE c.org_id = o.id) AS products_count,
               (SELECT COUNT(*) FROM services_directory s WHERE s.org_id = o.id) AS services_count
        FROM organizations o
        LEFT JOIN users u ON u.id = o.created_by
        WHERE 1=1
    """
    params: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (o.name LIKE ? OR COALESCE(o.specialties,'') LIKE ? OR COALESCE(o.governorate,'') LIKE ? OR COALESCE(o.phone,'') LIKE ?)"
        params.extend([like, like, like, like])
    if org_type.strip():
        sql += " AND o.org_type = ?"
        params.append(org_type.strip())
    if verification_status.strip():
        sql += " AND o.verification_status = ?"
        params.append(verification_status.strip())
    if is_active in (0, 1):
        sql += " AND o.is_active = ?"
        params.append(is_active)

    count_sql = f"SELECT COUNT(*) FROM ({sql}) t"
    sql += " ORDER BY o.id DESC LIMIT ? OFFSET ?"
    with get_db() as db:
        total = _count(db, count_sql, tuple(params))
        rows = [dict(r) for r in db.execute(sql, tuple(params + [limit, offset])).fetchall()]
    return {"items": rows, "total": total}


@router.get("/orgs/{org_id}")
def ent_get_org_detail(org_id: int, _admin: dict = Depends(require_admin_perm("ent.orgs.view"))):
    with get_db() as db:
        org = db.execute("SELECT * FROM organizations WHERE id = ?", (org_id,)).fetchone()
        if not org:
            raise HTTPException(status_code=404, detail="المنشأة غير موجودة")
        fp = db.execute("SELECT * FROM factory_profiles WHERE org_id = ?", (org_id,)).fetchone()
        products = [dict(r) for r in db.execute("SELECT id, sku, name, category, reference_price, unit, stock_status, is_public FROM catalog_items WHERE org_id = ? ORDER BY id DESC LIMIT 30", (org_id,)).fetchall()]
        services = [dict(r) for r in db.execute("SELECT id, service_name, service_type, governorate, is_active FROM services_directory WHERE org_id = ? ORDER BY id DESC LIMIT 30", (org_id,)).fetchall()]
        members = [dict(r) for r in db.execute("SELECT u.id, u.full_name, u.email, om.role, om.status FROM organization_members om JOIN users u ON u.id = om.user_id WHERE om.org_id = ?", (org_id,)).fetchall()]
        docs = [dict(r) for r in db.execute("SELECT id, original_filename, mime_type, file_size, visibility, created_at FROM documents WHERE org_id = ? ORDER BY id DESC LIMIT 20", (org_id,)).fetchall()]
    return {"org": dict(org), "factory_profile": dict(fp) if fp else None, "products": products, "services": services, "members": members, "documents": docs}


class EntOrgUpdate(BaseModel):
    verification_status: Optional[Literal["pending", "verified", "rejected", "suspended"]] = None
    is_active: Optional[bool] = None
    specialties: Optional[str] = Field(default=None, max_length=500)
    production_capacity_text: Optional[str] = Field(default=None, max_length=300)
    reason: str = Field(default="", max_length=300)


@router.put("/orgs/{org_id}")
def ent_update_org(
    org_id: int,
    payload: EntOrgUpdate,
    admin: dict = Depends(require_admin_perm("ent.orgs.manage")),
):
    with get_db() as db:
        org = db.execute("SELECT id, name, created_by FROM organizations WHERE id = ?", (org_id,)).fetchone()
        if not org:
            raise HTTPException(status_code=404, detail="المنشأة غير موجودة")
        sets = []
        params: list = []
        if payload.verification_status is not None:
            sets.append("verification_status = ?")
            params.append(payload.verification_status)
            if payload.verification_status == "verified":
                sets.append("verified_by = ?")
                params.append(admin["id"])
                sets.append("verified_at = datetime('now')")
        if payload.is_active is not None:
            sets.append("is_active = ?")
            params.append(1 if payload.is_active else 0)
        if payload.specialties is not None:
            sets.append("specialties = ?")
            params.append(payload.specialties.strip())
        if payload.production_capacity_text is not None:
            sets.append("production_capacity_text = ?")
            params.append(payload.production_capacity_text.strip())
        if not sets:
            return {"id": org_id, "message": "لا توجد تغييرات"}
        sets.append("updated_at = datetime('now')")
        params.append(org_id)
        db.execute(f"UPDATE organizations SET {', '.join(sets)} WHERE id = ?", tuple(params))
        if payload.verification_status and org["created_by"]:
            notify_user(
                db, org["created_by"], "system",
                f"تحديث حالة توثيق {org['name']}",
                f"تم تحديث حالة التوثيق إلى: {payload.verification_status}. {payload.reason}".strip(),
                org_id=org_id,
                link_target="#company",
            )
        log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_ORG_UPDATED", "organization", org_id, f"ver={payload.verification_status} active={payload.is_active} {payload.reason}".strip())
    return {"id": org_id, "message": "تم تحديث بيانات المنشأة بنجاح"}


# ---------- 4. Marketplace & Orders Management ----------
@router.get("/marketplace")
def ent_marketplace(
    tab: Literal["products", "services", "orders", "requests"] = Query(default="products"),
    q: str = Query(default=""),
    _admin: dict = Depends(require_admin_perm("ent.marketplace.view")),
):
    like = f"%{q.strip()}%" if q.strip() else ""
    with get_db() as db:
        counts = {
            "products": _count(db, "SELECT COUNT(*) FROM catalog_items"),
            "services": _count(db, "SELECT COUNT(*) FROM services_directory"),
            "orders": _count(db, "SELECT COUNT(*) FROM orders"),
            "requests": _count(db, "SELECT COUNT(*) FROM service_requests"),
        }
        items = []
        if tab == "products":
            sql = "SELECT c.id, c.name, c.sku, c.category, c.reference_price, c.unit, c.stock_status, c.is_public, c.is_featured, o.name AS org_name FROM catalog_items c LEFT JOIN organizations o ON o.id = c.org_id WHERE 1=1"
            p: list = []
            if like:
                sql += " AND (c.name LIKE ? OR c.category LIKE ? OR COALESCE(o.name,'') LIKE ?)"
                p.extend([like, like, like])
            sql += " ORDER BY c.id DESC LIMIT 60"
            items = [dict(r) for r in db.execute(sql, tuple(p)).fetchall()]
        elif tab == "services":
            sql = "SELECT s.id, s.service_name, s.service_type, s.governorate, s.turnaround_days, s.is_active, o.name AS org_name FROM services_directory s LEFT JOIN organizations o ON o.id = s.org_id WHERE 1=1"
            p = []
            if like:
                sql += " AND (s.service_name LIKE ? OR s.service_type LIKE ? OR COALESCE(o.name,'') LIKE ?)"
                p.extend([like, like, like])
            sql += " ORDER BY s.id DESC LIMIT 60"
            items = [dict(r) for r in db.execute(sql, tuple(p)).fetchall()]
        elif tab == "orders":
            sql = "SELECT o.id, o.order_number, o.title, o.category, o.quantity, o.unit, o.total_amount, o.status, o.created_at, b.name AS buyer_name, s.name AS seller_name FROM orders o LEFT JOIN organizations b ON b.id = o.buyer_org_id LEFT JOIN organizations s ON s.id = o.seller_org_id WHERE 1=1"
            p = []
            if like:
                sql += " AND (o.order_number LIKE ? OR o.title LIKE ?)"
                p.extend([like, like])
            sql += " ORDER BY o.id DESC LIMIT 60"
            items = [dict(r) for r in db.execute(sql, tuple(p)).fetchall()]
        else:
            sql = "SELECT id, request_number, business_unit, title, quantity, unit, expected_timeline, contact_name, contact_phone, status, ab_variant, utm_source, attachment_doc_id, specifications, created_at FROM service_requests WHERE 1=1"
            p = []
            if like:
                sql += " AND (request_number LIKE ? OR title LIKE ? OR contact_name LIKE ?)"
                p.extend([like, like, like])
            sql += " ORDER BY id DESC LIMIT 60"
            rows = [dict(r) for r in db.execute(sql, tuple(p)).fetchall()]
            for r in rows:
                r["attachment_url"] = f"/api/documents/{r['attachment_doc_id']}/download" if r.get("attachment_doc_id") else None
            items = rows
    return {"tab": tab, "counts": counts, "items": items}


class ProductModUpdate(BaseModel):
    is_public: Optional[bool] = None
    is_featured: Optional[bool] = None


@router.put("/marketplace/products/{item_id}")
def ent_moderate_product(item_id: int, payload: ProductModUpdate, admin: dict = Depends(require_admin_perm("ent.marketplace.manage"))):
    with get_db() as db:
        if not db.execute("SELECT id FROM catalog_items WHERE id = ?", (item_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        sets, params = [], []
        if payload.is_public is not None:
            sets.append("is_public = ?")
            params.append(1 if payload.is_public else 0)
        if payload.is_featured is not None:
            sets.append("is_featured = ?")
            params.append(1 if payload.is_featured else 0)
        if sets:
            params.append(item_id)
            db.execute(f"UPDATE catalog_items SET {', '.join(sets)} WHERE id = ?", tuple(params))
            log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_PRODUCT_MODERATED", "catalog_item", item_id, f"public={payload.is_public} featured={payload.is_featured}")
    return {"id": item_id, "message": "تم تحديث حالة المنتج"}


class ServiceModUpdate(BaseModel):
    is_active: bool


@router.put("/marketplace/services/{service_id}")
def ent_moderate_service(service_id: int, payload: ServiceModUpdate, admin: dict = Depends(require_admin_perm("ent.marketplace.manage"))):
    with get_db() as db:
        if not db.execute("SELECT id FROM services_directory WHERE id = ?", (service_id,)).fetchone():
            raise HTTPException(status_code=404, detail="الخدمة غير موجودة")
        db.execute("UPDATE services_directory SET is_active = ? WHERE id = ?", (1 if payload.is_active else 0, service_id))
        log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_SERVICE_MODERATED", "service", service_id, f"active={payload.is_active}")
    return {"id": service_id, "is_active": payload.is_active}


# ---------- 5. Content & Community Management ----------
@router.get("/content")
def ent_content(
    tab: Literal["posts", "comments", "groups", "articles", "events", "reports"] = Query(default="posts"),
    _admin: dict = Depends(require_admin_perm("ent.content.view")),
):
    with get_db() as db:
        counts = {
            "posts": _count(db, "SELECT COUNT(*) FROM community_posts"),
            "comments": _count(db, "SELECT COUNT(*) FROM community_comments"),
            "groups": _count(db, "SELECT COUNT(*) FROM social_groups"),
            "articles": _count(db, "SELECT COUNT(*) FROM media_articles"),
            "events": _count(db, "SELECT COUNT(*) FROM events"),
            "reports": _count(db, "SELECT COUNT(*) FROM v4_reports WHERE status = 'pending'"),
        }
        if tab == "posts":
            items = [dict(r) for r in db.execute(
                "SELECT p.id, p.title, p.content, p.category, p.status, p.is_pinned, p.is_official, p.reactions_count, p.comments_count, p.created_at, u.full_name AS author_name FROM community_posts p LEFT JOIN users u ON u.id = p.author_user_id ORDER BY p.is_pinned DESC, p.id DESC LIMIT 60"
            ).fetchall()]
        elif tab == "comments":
            items = [dict(r) for r in db.execute(
                "SELECT c.id, c.post_id, c.content, c.status, c.created_at, u.full_name AS author_name FROM community_comments c LEFT JOIN users u ON u.id = c.author_user_id ORDER BY c.id DESC LIMIT 60"
            ).fetchall()]
        elif tab == "groups":
            items = [dict(r) for r in db.execute(
                "SELECT id, name, category, privacy, members_count, posts_count, is_active, created_at FROM social_groups ORDER BY id DESC LIMIT 60"
            ).fetchall()]
        elif tab == "articles":
            items = [dict(r) for r in db.execute(
                "SELECT a.id, a.title, a.category, a.status, a.is_featured, a.views_count, a.created_at, u.full_name AS author_name FROM media_articles a LEFT JOIN users u ON u.id = a.author_user_id ORDER BY (a.status = 'pending_review') DESC, a.id DESC LIMIT 60"
            ).fetchall()]
        elif tab == "events":
            items = [dict(r) for r in db.execute(
                "SELECT id, title, event_type, mode, governorate, start_datetime, registered_count, capacity, status, is_featured FROM events ORDER BY id DESC LIMIT 60"
            ).fetchall()]
        else:
            items = [dict(r) for r in db.execute(
                "SELECT r.*, u.full_name AS reporter_name FROM v4_reports r LEFT JOIN users u ON u.id = r.reporter_user_id ORDER BY (r.status = 'pending') DESC, r.id DESC LIMIT 60"
            ).fetchall()]
    return {"tab": tab, "counts": counts, "items": items}


class PostModUpdate(BaseModel):
    status: Optional[Literal["published", "hidden", "removed"]] = None
    is_pinned: Optional[bool] = None
    is_official: Optional[bool] = None


@router.put("/content/posts/{post_id}")
def ent_moderate_post(post_id: int, payload: PostModUpdate, admin: dict = Depends(require_admin_perm("ent.content.manage"))):
    with get_db() as db:
        if not db.execute("SELECT id FROM community_posts WHERE id = ?", (post_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        sets, params = [], []
        if payload.status is not None:
            sets.append("status = ?")
            params.append(payload.status)
        if payload.is_pinned is not None:
            sets.append("is_pinned = ?")
            params.append(1 if payload.is_pinned else 0)
        if payload.is_official is not None:
            sets.append("is_official = ?")
            params.append(1 if payload.is_official else 0)
        if sets:
            sets.append("updated_at = datetime('now')")
            params.append(post_id)
            db.execute(f"UPDATE community_posts SET {', '.join(sets)} WHERE id = ?", tuple(params))
            log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_POST_MODERATED", "post", post_id, f"status={payload.status} pin={payload.is_pinned}")
    return {"id": post_id, "message": "تم تحديث المنشور"}


class CommentModUpdate(BaseModel):
    status: Literal["published", "removed"]


@router.put("/content/comments/{comment_id}")
def ent_moderate_comment(comment_id: int, payload: CommentModUpdate, admin: dict = Depends(require_admin_perm("ent.content.manage"))):
    with get_db() as db:
        if not db.execute("SELECT id FROM community_comments WHERE id = ?", (comment_id,)).fetchone():
            raise HTTPException(status_code=404, detail="التعليق غير موجود")
        db.execute("UPDATE community_comments SET status = ? WHERE id = ?", (payload.status, comment_id))
        log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_COMMENT_MODERATED", "comment", comment_id, payload.status)
    return {"id": comment_id, "status": payload.status}


class GroupModUpdate(BaseModel):
    is_active: bool


@router.put("/content/groups/{group_id}")
def ent_moderate_group(group_id: int, payload: GroupModUpdate, admin: dict = Depends(require_admin_perm("ent.content.manage"))):
    with get_db() as db:
        if not db.execute("SELECT id FROM social_groups WHERE id = ?", (group_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المجتمع غير موجود")
        db.execute("UPDATE social_groups SET is_active = ? WHERE id = ?", (1 if payload.is_active else 0, group_id))
        log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_GROUP_MODERATED", "group", group_id, f"active={payload.is_active}")
    return {"id": group_id, "is_active": payload.is_active}


class EventModUpdate(BaseModel):
    status: Optional[Literal["draft", "published", "cancelled", "completed"]] = None
    is_featured: Optional[bool] = None


@router.put("/content/events/{event_id}")
def ent_moderate_event(event_id: int, payload: EventModUpdate, admin: dict = Depends(require_admin_perm("ent.content.manage"))):
    with get_db() as db:
        if not db.execute("SELECT id FROM events WHERE id = ?", (event_id,)).fetchone():
            raise HTTPException(status_code=404, detail="الفعالية غير موجودة")
        sets, params = [], []
        if payload.status is not None:
            sets.append("status = ?")
            params.append(payload.status)
        if payload.is_featured is not None:
            sets.append("is_featured = ?")
            params.append(1 if payload.is_featured else 0)
        if sets:
            params.append(event_id)
            db.execute(f"UPDATE events SET {', '.join(sets)} WHERE id = ?", tuple(params))
            log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_EVENT_MODERATED", "event", event_id, f"status={payload.status}")
    return {"id": event_id, "message": "تم تحديث الفعالية"}


# ---------- 6. Opportunities & Collaboration ----------
@router.get("/opportunities")
def ent_opportunities(_admin: dict = Depends(require_admin_perm("ent.opportunities.view"))):
    with get_db() as db:
        inquiries = [dict(r) for r in db.execute(
            "SELECT bi.id, bi.listing_type, bi.subject, bi.message, bi.status, bi.created_at, u.full_name AS sender_name, o.name AS target_org_name FROM business_inquiries bi LEFT JOIN users u ON u.id = bi.sender_user_id LEFT JOIN organizations o ON o.id = bi.target_org_id ORDER BY bi.id DESC LIMIT 50"
        ).fetchall()]
        collabs = [dict(r) for r in db.execute(
            "SELECT cr.id, cr.request_number, cr.sender_name, cr.inquiry_type, cr.subject, cr.status, cr.created_at, o.name AS target_org_name FROM collaboration_requests cr LEFT JOIN organizations o ON o.id = cr.target_org_id ORDER BY cr.id DESC LIMIT 50"
        ).fetchall()]
        rfqs = [dict(r) for r in db.execute(
            "SELECT r.id, r.rfq_number, r.title, r.category, r.quantity, r.unit, r.delivery_governorate, r.status, r.created_at, o.name AS buyer_org_name FROM rfqs r LEFT JOIN organizations o ON o.id = r.buyer_org_id ORDER BY r.id DESC LIMIT 50"
        ).fetchall()]
    return {"inquiries": inquiries, "collaborations": collabs, "rfqs": rfqs}


class InquiryStatusUpdate(BaseModel):
    status: Literal["new", "read", "replied", "closed"]


@router.put("/opportunities/inquiries/{inq_id}")
def ent_update_inquiry(inq_id: int, payload: InquiryStatusUpdate, admin: dict = Depends(require_admin_perm("ent.opportunities.manage"))):
    with get_db() as db:
        if not db.execute("SELECT id FROM business_inquiries WHERE id = ?", (inq_id,)).fetchone():
            raise HTTPException(status_code=404, detail="الاستفسار غير موجود")
        db.execute("UPDATE business_inquiries SET status = ? WHERE id = ?", (payload.status, inq_id))
        log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_INQUIRY_UPDATED", "business_inquiry", inq_id, payload.status)
    return {"id": inq_id, "status": payload.status}


# ---------- 7. Admins & RBAC Management (Super Admin Only for Mutations) ----------
@router.get("/roles")
def ent_list_roles(_admin: dict = Depends(require_admin_perm("ent.overview"))):
    placeholders = ",".join("?" for _ in ADMIN_ROLE_CODES)
    with get_db() as db:
        roles = [dict(r) for r in db.execute(f"SELECT code, name_ar, description FROM roles WHERE code IN ({placeholders})", ADMIN_ROLE_CODES).fetchall()]
        for role in roles:
            perms = db.execute("SELECT permission_code FROM role_permissions WHERE role_code = ? ORDER BY permission_code", (role["code"],)).fetchall()
            role["permissions"] = [p[0] for p in perms]
    return {"roles": roles}


@router.get("/admins")
def ent_list_admins(_admin: dict = Depends(require_super_admin)):
    placeholders = ",".join("?" for _ in ADMIN_ROLE_CODES)
    with get_db() as db:
        rows = [
            dict(r) for r in db.execute(
                f"""
                SELECT id, full_name, email, phone, platform_role, account_type, is_active, is_verified, created_at
                FROM users
                WHERE platform_role = 'admin' OR account_type IN ({placeholders})
                ORDER BY (account_type = 'super_admin') DESC, id ASC
                """,
                ADMIN_ROLE_CODES,
            ).fetchall()
        ]
    return {"items": rows, "total": len(rows)}


class CreateAdminInput(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    phone: str = Field(default="", max_length=40)
    password: str = Field(..., min_length=10, max_length=128)
    role_code: _ADMIN_ROLE_LITERAL

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("البريد الإلكتروني غير صالح")
        return v


@router.post("/admins", status_code=status.HTTP_201_CREATED)
def ent_create_admin(payload: CreateAdminInput, request: Request, super_admin: dict = Depends(require_super_admin)):
    email = payload.email.strip().lower()
    pw_hash = hash_password(payload.password)
    plat_role = "admin" if payload.role_code in ("super_admin", "admin") else "user"
    with get_db() as db:
        if db.execute("SELECT id FROM users WHERE lower(email) = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="البريد الإلكتروني مسجل بالفعل")
        cur = db.execute(
            """
            INSERT INTO users (full_name, email, phone, password_hash, platform_role, account_type, is_verified, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 1, 1)
            """,
            (payload.full_name.strip(), email, payload.phone.strip(), pw_hash, plat_role, payload.role_code),
        )
        new_id = cur.lastrowid
        log_audit(
            db, super_admin["id"], super_admin.get("active_org_id"),
            "ENT_ADMIN_CREATED", "user", new_id,
            f"role={payload.role_code}",
            request.client.host if request.client else "",
        )
    return {"id": new_id, "email": email, "role_code": payload.role_code, "message": "تم إنشاء حساب المدير بنجاح"}


class UpdateAdminInput(BaseModel):
    role_code: Optional[_ADMIN_ROLE_LITERAL] = None
    is_active: Optional[bool] = None


@router.put("/admins/{admin_id}")
def ent_update_admin(admin_id: int, payload: UpdateAdminInput, request: Request, super_admin: dict = Depends(require_super_admin)):
    if admin_id == super_admin["id"]:
        if payload.is_active is False or (payload.role_code and payload.role_code != "super_admin"):
            raise HTTPException(status_code=400, detail="لا يمكنك خفض صلاحياتك أو إيقاف حسابك الخاص")
    with get_db() as db:
        target = db.execute("SELECT id, account_type, platform_role FROM users WHERE id = ?", (admin_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="الحساب الإداري غير موجود")
        sets, params = [], []
        if payload.role_code is not None:
            plat_role = "admin" if payload.role_code in ("super_admin", "admin") else "user"
            sets.append("account_type = ?")
            params.append(payload.role_code)
            sets.append("platform_role = ?")
            params.append(plat_role)
        if payload.is_active is not None:
            sets.append("is_active = ?")
            params.append(1 if payload.is_active else 0)
        if not sets:
            return {"id": admin_id, "message": "لا توجد تغييرات"}
        sets.append("token_version = COALESCE(token_version, 1) + 1")
        sets.append("updated_at = datetime('now')")
        params.append(admin_id)
        db.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", tuple(params))
        log_audit(
            db, super_admin["id"], super_admin.get("active_org_id"),
            "ENT_ADMIN_UPDATED", "user", admin_id,
            f"role={payload.role_code} active={payload.is_active}",
            request.client.host if request.client else "",
        )
    return {"id": admin_id, "message": "تم تحديث صلاحيات المدير وإبطال جلساته السابقة"}


# ---------- 8. Audit Logs ----------
@router.get("/audit-logs")
def ent_audit_logs(
    action: str = Query(default=""),
    entity_type: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    _admin: dict = Depends(require_admin_perm("ent.audit.view")),
):
    sql = """
        SELECT a.id, a.actor_user_id, COALESCE(u.full_name, 'نظام') AS actor_name, u.email AS actor_email,
               a.action, a.entity_type, a.entity_id, a.details, a.ip_address, a.created_at
        FROM audit_logs a
        LEFT JOIN users u ON u.id = a.actor_user_id
        WHERE 1=1
    """
    params: list = []
    if action.strip():
        sql += " AND a.action LIKE ?"
        params.append(f"%{action.strip()}%")
    if entity_type.strip():
        sql += " AND a.entity_type = ?"
        params.append(entity_type.strip())
    count_sql = f"SELECT COUNT(*) FROM ({sql}) t"
    sql += " ORDER BY a.id DESC LIMIT ? OFFSET ?"
    with get_db() as db:
        total = _count(db, count_sql, tuple(params))
        items = [dict(r) for r in db.execute(sql, tuple(params + [limit, offset])).fetchall()]
    return {"items": items, "total": total}


# ---------- 9. Platform Settings (Non-Secret Only; Super Admin Writes) ----------
@router.get("/settings")
def ent_get_settings(_admin: dict = Depends(require_admin_perm("ent.overview"))):
    with get_db() as db:
        rows = [
            dict(r) for r in db.execute(
                "SELECT key, value, label_ar, updated_at FROM system_settings ORDER BY key ASC"
            ).fetchall()
        ]
    safe = [r for r in rows if not any(bad in r["key"].lower() for bad in _FORBIDDEN_SETTING_SUBSTRINGS)]
    return {"items": safe}


class SettingsBulkUpdate(BaseModel):
    updates: dict[str, str]


@router.put("/settings")
def ent_update_settings(payload: SettingsBulkUpdate, request: Request, super_admin: dict = Depends(require_super_admin)):
    if not payload.updates:
        return {"updated": 0}
    updated = 0
    with get_db() as db:
        for raw_key, raw_val in payload.updates.items():
            key = str(raw_key).strip()[:80]
            val = str(raw_val).strip()[:1000]
            if not key or any(bad in key.lower() for bad in _FORBIDDEN_SETTING_SUBSTRINGS):
                raise HTTPException(status_code=400, detail=f"غير مسموح بتخزين أو تعديل مفتاح سري: {key}")
            existing = db.execute("SELECT key FROM system_settings WHERE key = ?", (key,)).fetchone()
            if existing:
                db.execute(
                    "UPDATE system_settings SET value = ?, updated_by = ?, updated_at = datetime('now') WHERE key = ?",
                    (val, super_admin["id"], key),
                )
            else:
                db.execute(
                    "INSERT INTO system_settings (key, value, label_ar, updated_by) VALUES (?, ?, ?, ?)",
                    (key, val, key, super_admin["id"]),
                )
            updated += 1
        log_audit(
            db, super_admin["id"], super_admin.get("active_org_id"),
            "ENT_SETTINGS_UPDATED", "system_settings", None,
            f"keys={','.join(sorted(payload.updates.keys()))}",
            request.client.host if request.client else "",
        )
    return {"updated": updated, "message": "تم حفظ إعدادات المنصة بنجاح"}


# ---------- 10. Admin Notifications Center ----------
@router.get("/notifications")
def ent_notifications(_admin: dict = Depends(require_admin_perm("ent.notifications.view"))):
    alerts = []
    with get_db() as db:
        for r in db.execute("SELECT id, full_name, account_type, created_at FROM users ORDER BY id DESC LIMIT 5").fetchall():
            alerts.append({"type": "new_user", "section": "users", "title": f"مستخدم جديد: {r['full_name']}", "meta": r["account_type"], "created_at": r["created_at"]})
        for r in db.execute("SELECT id, subject_type, status, created_at FROM v4_verification_requests WHERE status = 'pending' ORDER BY id DESC LIMIT 5").fetchall():
            alerts.append({"type": "verification", "section": "orgs", "title": f"طلب توثيق #{r['id']} ({r['subject_type']})", "meta": r["status"], "created_at": r["created_at"]})
        for r in db.execute("SELECT id, target_type, reason, created_at FROM v4_reports WHERE status = 'pending' ORDER BY id DESC LIMIT 5").fetchall():
            alerts.append({"type": "report", "section": "content", "title": f"بلاغ جديد #{r['id']}: {r['reason']}", "meta": r["target_type"], "created_at": r["created_at"]})
        for r in db.execute("SELECT id, request_number, title, created_at FROM service_requests WHERE status = 'submitted' ORDER BY id DESC LIMIT 5").fetchall():
            alerts.append({"type": "order", "section": "marketplace", "title": f"طلب جديد {r['request_number']}: {r['title']}", "meta": "submitted", "created_at": r["created_at"]})
        for r in db.execute("SELECT id, action, entity_type, created_at FROM audit_logs WHERE action IN ('USER_LOGIN','PASSWORD_CHANGED','ENT_ADMIN_CREATED','ENT_ADMIN_UPDATED','ENT_SETTINGS_UPDATED') ORDER BY id DESC LIMIT 5").fetchall():
            alerts.append({"type": "security", "section": "audit", "title": f"حدث أمني: {r['action']}", "meta": r["entity_type"], "created_at": r["created_at"]})
    alerts.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    return {"items": alerts[:25], "total": len(alerts)}


# ---------- 11. Analytics & Arabic-Friendly CSV Export ----------
@router.get("/analytics")
def ent_analytics(_admin: dict = Depends(require_admin_perm("ent.analytics.view"))):
    with get_db() as db:
        by_account_type = [
            dict(r) for r in db.execute(
                "SELECT COALESCE(account_type, 'regular_user') AS label, COUNT(*) AS cnt FROM users GROUP BY account_type ORDER BY cnt DESC"
            ).fetchall()
        ]
        by_org_type = [
            dict(r) for r in db.execute(
                "SELECT org_type AS label, COUNT(*) AS cnt FROM organizations WHERE is_active = 1 GROUP BY org_type ORDER BY cnt DESC"
            ).fetchall()
        ]
        by_gov = [
            dict(r) for r in db.execute(
                "SELECT COALESCE(NULLIF(governorate, ''), 'غير محدد') AS label, COUNT(*) AS cnt FROM organizations WHERE is_active = 1 GROUP BY governorate ORDER BY cnt DESC LIMIT 10"
            ).fetchall()
        ]
        by_source = [
            dict(r) for r in db.execute(
                "SELECT COALESCE(NULLIF(acquisition_source, ''), 'organic') AS label, COUNT(*) AS cnt FROM users GROUP BY acquisition_source ORDER BY cnt DESC"
            ).fetchall()
        ]
        total_orgs = _count(db, "SELECT COUNT(*) FROM organizations WHERE is_active = 1")
        ver_orgs = _count(db, "SELECT COUNT(*) FROM organizations WHERE is_active = 1 AND verification_status = 'verified'")
        total_users = _count(db, "SELECT COUNT(*) FROM users")
        ver_users = _count(db, "SELECT COUNT(*) FROM users WHERE is_verified = 1")
        return {
            "by_account_type": by_account_type,
            "by_org_type": by_org_type,
            "by_governorate": by_gov,
            "by_acquisition_source": by_source,
            "verification_rates": {
                "users_pct": round((ver_users / total_users) * 100, 1) if total_users else 0.0,
                "orgs_pct": round((ver_orgs / total_orgs) * 100, 1) if total_orgs else 0.0,
            },
        }


@router.get("/analytics/export")
def ent_export_csv(
    report: Literal["users", "orgs", "orders", "audit", "inquiries"] = Query(default="users"),
    admin: dict = Depends(require_admin_perm("ent.analytics.export")),
):
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for proper Arabic display in Excel
    writer = csv.writer(buf)
    with get_db() as db:
        if report == "users":
            writer.writerow(["id", "full_name", "email", "phone", "account_type", "governorate", "is_verified", "is_active", "created_at"])
            for r in db.execute("SELECT id, full_name, email, phone, account_type, governorate, is_verified, is_active, created_at FROM users ORDER BY id DESC").fetchall():
                writer.writerow([_safe_csv_cell(x) for x in r])
        elif report == "orgs":
            writer.writerow(["id", "name", "org_type", "governorate", "verification_status", "is_active", "specialties", "created_at"])
            for r in db.execute("SELECT id, name, org_type, governorate, verification_status, is_active, specialties, created_at FROM organizations ORDER BY id DESC").fetchall():
                writer.writerow([_safe_csv_cell(x) for x in r])
        elif report == "orders":
            writer.writerow(["id", "request_number", "business_unit", "title", "quantity", "unit", "expected_timeline", "status", "ab_variant", "utm_source", "created_at"])
            for r in db.execute("SELECT id, request_number, business_unit, title, quantity, unit, expected_timeline, status, ab_variant, utm_source, created_at FROM service_requests ORDER BY id DESC").fetchall():
                writer.writerow([_safe_csv_cell(x) for x in r])
        elif report == "audit":
            writer.writerow(["id", "actor_user_id", "action", "entity_type", "entity_id", "details", "created_at"])
            for r in db.execute("SELECT id, actor_user_id, action, entity_type, entity_id, details, created_at FROM audit_logs ORDER BY id DESC LIMIT 1000").fetchall():
                writer.writerow([_safe_csv_cell(x) for x in r])
        else:
            writer.writerow(["id", "listing_type", "subject", "status", "created_at"])
            for r in db.execute("SELECT id, listing_type, subject, status, created_at FROM business_inquiries ORDER BY id DESC").fetchall():
                writer.writerow([_safe_csv_cell(x) for x in r])
        log_audit(db, admin["id"], admin.get("active_org_id"), "ENT_CSV_EXPORTED", report, None, f"report={report}")
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="texlink_{report}.csv"', "Cache-Control": "no-store"},
    )


# ---------- 12. Security: Revoke All Active Sessions ----------
@router.post("/sessions/revoke-all")
def ent_revoke_all_my_sessions(response: Response, user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("UPDATE users SET token_version = COALESCE(token_version, 1) + 1, updated_at = datetime('now') WHERE id = ?", (user["id"],))
        log_audit(db, user["id"], user.get("active_org_id"), "ALL_SESSIONS_REVOKED", "user", user["id"])
    response.delete_cookie("texlink_token")
    return {"message": "تم إنهاء جميع الجلسات النشطة بنجاح"}
