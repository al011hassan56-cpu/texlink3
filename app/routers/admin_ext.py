"""Extended Admin Dashboard, Roles/Permissions Management, Settings & DB Backup."""

import sqlite3
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.config import settings
from app.database import get_db
from app.security import require_admin, require_super_admin
from app.services.audit import log_audit

router = APIRouter(prefix="/api/admin", tags=["Extended Admin & Operations"])


class UserAdminUpdate(BaseModel):
    account_type: Optional[Literal[
        "super_admin", "admin", "factory", "supplier", "wholesaler", "retailer",
        "brand_owner", "service_provider", "affiliate_marketer",
        "investor_financier", "student_graduate", "regular_user"
    ]] = None
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None


class SettingUpdate(BaseModel):
    value: str = Field(..., min_length=1, max_length=1000)


@router.get("/overview")
def admin_master_overview(admin: dict = Depends(require_admin)):
    with get_db() as db:
        # Financial metrics — strictly separated!
        gmv = float(db.execute("SELECT COALESCE(SUM(total_amount), 0) AS v FROM orders WHERE status != 'cancelled'").fetchone()["v"])
        revenue_booked = float(db.execute("SELECT COALESCE(SUM(platform_fee_amount), 0) AS v FROM orders WHERE status != 'cancelled'").fetchone()["v"])
        revenue_collected = float(db.execute("SELECT COALESCE(SUM(platform_fee_amount), 0) AS v FROM orders WHERE payment_status = 'collected' OR status = 'completed'").fetchone()["v"])
        fin_fees_settled = float(db.execute("SELECT COALESCE(SUM(platform_fee_amount), 0) AS v FROM settlements WHERE status = 'settled'").fetchone()["v"])
        collected_orders_total = float(db.execute("SELECT COALESCE(SUM(collected_amount), 0) AS v FROM orders WHERE status != 'cancelled'").fetchone()["v"])

        comm_pending = float(db.execute("SELECT COALESCE(SUM(commission_amount), 0) AS v FROM commissions WHERE status = 'pending_collection'").fetchone()["v"])
        comm_eligible = float(db.execute("SELECT COALESCE(SUM(commission_amount), 0) AS v FROM commissions WHERE status IN ('eligible', 'approved')").fetchone()["v"])
        comm_paid = float(db.execute("SELECT COALESCE(SUM(commission_amount), 0) AS v FROM commissions WHERE status = 'paid'").fetchone()["v"])

        actual_revenue = round(revenue_collected + fin_fees_settled, 2)
        total_commission_liability = round(comm_eligible + comm_paid, 2)
        net_profit = round(actual_revenue - total_commission_liability, 2)

        # Operational counts
        users_total = db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        companies_total = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1").fetchone()["c"]
        companies_pending = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE verification_status = 'pending'").fetchone()["c"]
        active_factories = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1 AND org_type = 'factory'").fetchone()["c"]
        active_suppliers = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1 AND org_type IN ('supplier', 'wholesaler')").fetchone()["c"]
        products_total = db.execute("SELECT COUNT(*) AS c FROM catalog_items").fetchone()["c"]
        orders_total = db.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]

        fin_requests_total = db.execute("SELECT COUNT(*) AS c FROM financing_requests").fetchone()["c"]
        fin_approved_total = db.execute("SELECT COUNT(*) AS c FROM financing_requests WHERE status IN ('approved', 'funded', 'in_execution', 'delivered', 'settled', 'closed')").fetchone()["c"]
        fin_requested_amount = float(db.execute("SELECT COALESCE(SUM(requested_amount), 0) AS v FROM financing_requests WHERE status != 'rejected'").fetchone()["v"])

        affiliates_total = db.execute("SELECT COUNT(*) AS c FROM affiliate_accounts").fetchone()["c"]
        digital_products_total = db.execute("SELECT COUNT(*) AS c FROM digital_products").fetchone()["c"]
        community_posts_total = db.execute("SELECT COUNT(*) AS c FROM community_posts WHERE status = 'published'").fetchone()["c"]
        community_members = db.execute("SELECT COUNT(DISTINCT author_user_id) AS c FROM community_posts").fetchone()["c"]
        open_reports = db.execute("SELECT COUNT(*) AS c FROM community_reports WHERE status = 'open'").fetchone()["c"]
        open_disputes = db.execute("SELECT COUNT(*) AS c FROM disputes WHERE status IN ('open', 'under_review')").fetchone()["c"]
        pending_collabs = db.execute("SELECT COUNT(*) AS c FROM collaboration_requests WHERE status = 'new'").fetchone()["c"]

        demo_orgs = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE is_demo = 1").fetchone()["c"]
        demo_users = db.execute("SELECT COUNT(*) AS c FROM users WHERE is_demo = 1").fetchone()["c"]

        recent_activity = db.execute(
            """
            SELECT al.id, al.action, al.entity_type, al.entity_id, al.details, al.created_at,
                   u.full_name AS actor_name
            FROM audit_logs al
            LEFT JOIN users u ON u.id = al.actor_user_id
            ORDER BY al.id DESC
            LIMIT 15
            """
        ).fetchall()

    return {
        "currency": settings.CURRENCY,
        "financial_metrics": {
            "gmv": round(gmv, 2),
            "collected_orders_total": round(collected_orders_total, 2),
            "revenue_booked": round(revenue_booked, 2),
            "revenue_actual": actual_revenue,
            "financing_fees_settled": round(fin_fees_settled, 2),
            "commission_pending_collection": round(comm_pending, 2),
            "commission_eligible_approved": round(comm_eligible, 2),
            "commission_paid": round(comm_paid, 2),
            "profit_estimated": net_profit,
        },
        "counts": {
            "users_total": users_total,
            "companies_total": companies_total,
            "companies_pending": companies_pending,
            "active_factories": active_factories,
            "active_suppliers": active_suppliers,
            "products_total": products_total,
            "orders_total": orders_total,
            "financing_requests_total": fin_requests_total,
            "financing_approved_total": fin_approved_total,
            "financing_requested_amount": round(fin_requested_amount, 2),
            "affiliates_total": affiliates_total,
            "digital_products_total": digital_products_total,
            "community_posts_total": community_posts_total,
            "community_members": community_members,
            "open_reports": open_reports,
            "open_disputes": open_disputes,
            "pending_collabs": pending_collabs,
        },
        "data_integrity": {
            "demo_users": demo_users,
            "demo_orgs": demo_orgs,
            "notice": "تم فصل المؤشرات المالية بوضوح: GMV (قيمة الطلبات) ≠ Revenue (إيرادات الرسوم الفعلية) ≠ Commission (عمولات المسوقين) ≠ Profit (صافي الربح التقديري). لا تُعد البيانات التجريبية نتائج تجارية فعلية.",
        },
        "recent_activity": [dict(r) for r in recent_activity],
    }


@router.get("/users")
def admin_list_users(
    q: str | None = None,
    account_type: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
    paginated: bool = False,
    admin: dict = Depends(require_admin),
):
    from app.services.common import normalize_pagination
    from_where = "FROM users u LEFT JOIN organizations o ON o.id = u.active_org_id WHERE 1=1"
    params: list = []
    if q and q.strip():
        like = f"%{q.strip()}%"
        from_where += " AND (u.full_name LIKE ? OR u.email LIKE ?)"
        params.extend([like, like])
    if account_type:
        from_where += " AND u.account_type = ?"
        params.append(account_type)
    select_sql = """
        SELECT u.id, u.full_name, u.email, u.phone, u.platform_role, u.account_type,
               u.governorate, u.is_verified, u.is_active, u.active_org_id, u.is_demo, u.created_at,
               o.name AS active_org_name
    """
    lim, off = normalize_pagination(limit, offset, default_limit=50)
    with get_db() as db:
        if paginated:
            total = int(db.execute(f"SELECT COUNT(*) AS c {from_where}", params).fetchone()["c"])
            rows = db.execute(f"{select_sql} {from_where} ORDER BY u.id DESC LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
            return {"items": [dict(r) for r in rows], "total": total, "limit": lim, "offset": off}
        rows = db.execute(f"{select_sql} {from_where} ORDER BY u.id DESC LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
    return [dict(r) for r in rows]


@router.put("/users/{user_id}")
def admin_update_user(user_id: int, payload: UserAdminUpdate, admin: dict = Depends(require_admin)):
    if user_id == admin["id"] and payload.is_active is False:
        raise HTTPException(status_code=400, detail="لا يمكنك إيقاف حسابك الإداري الحالي")
    with get_db() as db:
        u = db.execute("SELECT id, platform_role FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")

        new_platform_role = u["platform_role"]
        if payload.account_type in ("super_admin", "admin"):
            new_platform_role = "admin"
        elif payload.account_type is not None:
            new_platform_role = "user"

        db.execute(
            """
            UPDATE users
            SET account_type = COALESCE(?, account_type),
                platform_role = ?,
                is_active = COALESCE(?, is_active),
                is_verified = COALESCE(?, is_verified),
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                payload.account_type,
                new_platform_role,
                int(payload.is_active) if payload.is_active is not None else None,
                int(payload.is_verified) if payload.is_verified is not None else None,
                user_id,
            ),
        )
        log_audit(db, admin["id"], None, "ADMIN_USER_UPDATED", "user", user_id, f"type={payload.account_type}, active={payload.is_active}")
    return {"message": "تم تحديث بيانات وصلاحيات المستخدم بنجاح"}


@router.get("/roles")
def list_roles_and_permissions(admin: dict = Depends(require_admin)):
    with get_db() as db:
        roles = db.execute("SELECT * FROM roles ORDER BY id ASC").fetchall()
        perms = db.execute("SELECT * FROM permissions ORDER BY module ASC, id ASC").fetchall()
        mappings = db.execute("SELECT role_code, permission_code FROM role_permissions").fetchall()
    rp_map: dict[str, list[str]] = {}
    for m in mappings:
        rp_map.setdefault(m["role_code"], []).append(m["permission_code"])
    return {
        "roles": [dict(r) | {"permissions": rp_map.get(r["code"], [])} for r in roles],
        "permissions": [dict(p) for p in perms],
    }


@router.get("/settings")
def get_system_settings(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute("SELECT * FROM system_settings ORDER BY key ASC").fetchall()
    return [dict(r) for r in rows]


@router.put("/settings/{key}")
def update_system_setting(key: str, payload: SettingUpdate, admin: dict = Depends(require_super_admin)):
    with get_db() as db:
        existing = db.execute("SELECT key FROM system_settings WHERE key = ?", (key,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="الإعداد غير موجود")
        db.execute(
            "UPDATE system_settings SET value = ?, updated_by = ?, updated_at = datetime('now') WHERE key = ?",
            (payload.value.strip(), admin["id"], key),
        )
        log_audit(db, admin["id"], None, "SYSTEM_SETTING_UPDATED", "system_setting", None, f"{key}={payload.value.strip()}")
    return {"message": "تم حفظ الإعداد بنجاح"}


@router.post("/backup")
def create_database_backup(admin: dict = Depends(require_super_admin)):
    settings.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = settings.BACKUP_DIR / f"texlink_backup_{ts}.db"

    src = sqlite3.connect(settings.DB_PATH, timeout=30.0)
    dst = sqlite3.connect(str(backup_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    size_bytes = backup_path.stat().st_size
    with get_db() as db:
        log_audit(db, admin["id"], None, "DB_BACKUP_CREATED", "database", None, f"{backup_path.name} ({size_bytes} bytes)")
    return {
        "backup_file": backup_path.name,
        "size_bytes": size_bytes,
        "created_at": ts,
        "message": f"تم إنشاء نسخة احتياطية كاملة من قاعدة البيانات ({backup_path.name})",
    }
