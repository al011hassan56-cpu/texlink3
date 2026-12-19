import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from app.database import get_db
from app.models import (
    CatalogItemCreate,
    InvitationCreate,
    MemberRoleUpdate,
    OrganizationCreate,
    OrganizationUpdate,
)
from app.routers.auth import _make_slug
from app.security import assert_org_role, get_current_user, require_active_org
from app.services.audit import log_audit, notify_user
from app.services.common import is_expired

router = APIRouter(prefix="/api/orgs", tags=["Organizations & RBAC"])


@router.get("/mine")
def list_my_organizations(user: dict = Depends(get_current_user)):
    return {
        "active_org_id": user.get("active_org_id"),
        "organizations": user.get("organizations", []),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_organization(payload: OrganizationCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        slug = _make_slug(payload.name)
        cur = db.execute(
            """
            INSERT INTO organizations (
                name, slug, org_type, governorate, city, address,
                commercial_reg_no, tax_id, phone, email, description, specialties, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                slug,
                payload.org_type,
                payload.governorate,
                payload.city,
                payload.address,
                payload.commercial_reg_no,
                payload.tax_id,
                payload.phone,
                payload.email or user["email"],
                payload.description,
                payload.specialties,
                user["id"],
            ),
        )
        org_id = cur.lastrowid
        db.execute(
            "INSERT INTO organization_members (org_id, user_id, role, status) VALUES (?, ?, 'owner', 'active')",
            (org_id, user["id"]),
        )
        if payload.org_type == "factory":
            db.execute(
                "INSERT INTO factory_profiles (org_id, specialties) VALUES (?, ?)",
                (org_id, payload.specialties or "تصنيع ملابس جاهزة"),
            )
        db.execute("UPDATE users SET active_org_id = ? WHERE id = ?", (org_id, user["id"]))
        log_audit(db, user["id"], org_id, "ORG_CREATED", "organization", org_id, payload.name)
    return {"id": org_id, "slug": slug, "message": "تم إنشاء المنشأة بنجاح وهي قيد المراجعة للتوثيق"}


@router.post("/{org_id}/switch")
def switch_active_organization(org_id: int, user: dict = Depends(get_current_user)):
    assert_org_role(user, org_id)
    with get_db() as db:
        db.execute("UPDATE users SET active_org_id = ? WHERE id = ?", (org_id, user["id"]))
    return {"active_org_id": org_id, "message": "تم التبديل إلى المنشأة المحددة"}


@router.get("/{org_id}")
def get_organization(org_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT * FROM organizations WHERE id = ? AND is_active = 1", (org_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="المنشأة غير موجودة")
        data = dict(row)
        if row["org_type"] == "factory":
            fp = db.execute("SELECT * FROM factory_profiles WHERE org_id = ?", (org_id,)).fetchone()
            data["factory_profile"] = dict(fp) if fp else None
        return data


@router.put("/{org_id}")
def update_organization(org_id: int, payload: OrganizationUpdate, user: dict = Depends(get_current_user)):
    assert_org_role(user, org_id, ("owner", "manager"))
    with get_db() as db:
        existing = db.execute("SELECT * FROM organizations WHERE id = ?", (org_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="المنشأة غير موجودة")
        db.execute(
            """
            UPDATE organizations
            SET name = COALESCE(?, name),
                governorate = COALESCE(?, governorate),
                city = COALESCE(?, city),
                address = COALESCE(?, address),
                phone = COALESCE(?, phone),
                email = COALESCE(?, email),
                description = COALESCE(?, description),
                specialties = COALESCE(?, specialties),
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                payload.name,
                payload.governorate,
                payload.city,
                payload.address,
                payload.phone,
                payload.email,
                payload.description,
                payload.specialties,
                org_id,
            ),
        )
        log_audit(db, user["id"], org_id, "ORG_UPDATED", "organization", org_id)
    return {"message": "تم تحديث بيانات المنشأة بنجاح"}


@router.get("/{org_id}/members")
def list_org_members(org_id: int, user: dict = Depends(get_current_user)):
    assert_org_role(user, org_id)
    with get_db() as db:
        rows = db.execute(
            """
            SELECT om.id, om.user_id, om.role, om.status, om.joined_at,
                   u.full_name, u.email, u.phone
            FROM organization_members om
            JOIN users u ON u.id = om.user_id
            WHERE om.org_id = ?
            ORDER BY om.id ASC
            """,
            (org_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/{org_id}/invitations", status_code=status.HTTP_201_CREATED)
def invite_member(org_id: int, payload: InvitationCreate, user: dict = Depends(get_current_user)):
    assert_org_role(user, org_id, ("owner", "manager"))
    email = payload.email.strip().lower()
    token = secrets.token_urlsafe(20)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as db:
        inv_cur = db.execute(
            """
            INSERT INTO organization_invitations (org_id, email, role, token, invited_by, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (org_id, email, payload.role, token, user["id"], expires_at),
        )
        invited_user = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if invited_user:
            notify_user(
                db,
                invited_user["id"],
                "system",
                "دعوة للانضمام إلى منشأة",
                f"تمت دعوتك للانضمام بصلاحية ({payload.role}). رمز القبول: {token}",
                org_id=org_id,
            )
        log_audit(db, user["id"], org_id, "MEMBER_INVITED", "organization_invitation", inv_cur.lastrowid, email)
    return {"invitation_id": inv_cur.lastrowid, "token": token, "message": "تم إرسال الدعوة بنجاح"}


@router.get("/{org_id}/invitations")
def list_invitations(org_id: int, user: dict = Depends(get_current_user)):
    assert_org_role(user, org_id, ("owner", "manager"))
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM organization_invitations WHERE org_id = ? ORDER BY id DESC",
            (org_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/invitations/{token}/accept")
def accept_invitation(token: str, user: dict = Depends(get_current_user)):
    with get_db() as db:
        inv = db.execute(
            "SELECT * FROM organization_invitations WHERE token = ? AND status = 'pending'",
            (token,),
        ).fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail="الدعوة غير صالحة أو منتهية")
        if is_expired(inv["expires_at"]):
            db.execute("UPDATE organization_invitations SET status = 'expired' WHERE id = ?", (inv["id"],))
            raise HTTPException(status_code=400, detail="انتهت صلاحية الدعوة، يرجى طلب دعوة جديدة")
        if inv["email"].lower() != user["email"].lower():
            raise HTTPException(status_code=403, detail="هذه الدعوة مخصصة لبريد إلكتروني آخر")
        existing = db.execute(
            "SELECT id FROM organization_members WHERE org_id = ? AND user_id = ?",
            (inv["org_id"], user["id"]),
        ).fetchone()
        if not existing:
            db.execute(
                "INSERT INTO organization_members (org_id, user_id, role, status) VALUES (?, ?, ?, 'active')",
                (inv["org_id"], user["id"], inv["role"]),
            )
        db.execute("UPDATE organization_invitations SET status = 'accepted' WHERE id = ?", (inv["id"],))
        db.execute("UPDATE users SET active_org_id = ? WHERE id = ?", (inv["org_id"], user["id"]))
        log_audit(db, user["id"], inv["org_id"], "INVITATION_ACCEPTED", "organization", inv["org_id"])
    return {"org_id": inv["org_id"], "message": "تم قبول الدعوة والانضمام للمنشأة"}


@router.put("/{org_id}/members/{member_user_id}")
def update_member_role(org_id: int, member_user_id: int, payload: MemberRoleUpdate, user: dict = Depends(get_current_user)):
    assert_org_role(user, org_id, ("owner",))
    with get_db() as db:
        db.execute(
            "UPDATE organization_members SET role = ?, status = ? WHERE org_id = ? AND user_id = ?",
            (payload.role, payload.status, org_id, member_user_id),
        )
        log_audit(db, user["id"], org_id, "MEMBER_ROLE_UPDATED", "user", member_user_id, payload.role)
    return {"message": "تم تحديث صلاحية العضو"}


@router.post("/catalog", status_code=status.HTTP_201_CREATED)
def add_catalog_item(payload: CatalogItemCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))
    with get_db() as db:
        dup_sku = db.execute(
            "SELECT id FROM catalog_items WHERE org_id = ? AND sku = ?",
            (org_id, payload.sku.strip()),
        ).fetchone()
        if dup_sku:
            raise HTTPException(status_code=409, detail="كود الصنف (SKU) مسجل بالفعل داخل هذه المنشأة")
        cur = db.execute(
            """
            INSERT INTO catalog_items (
                org_id, sku, name, category, material_composition, unit,
                width_cm, gsm, yield_m_per_kg, moq, reference_price,
                lead_time_days, stock_status, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                org_id,
                payload.sku.strip(),
                payload.name.strip(),
                payload.category.strip(),
                payload.material_composition,
                payload.unit,
                payload.width_cm,
                payload.gsm,
                payload.yield_m_per_kg,
                payload.moq,
                payload.reference_price,
                payload.lead_time_days,
                payload.stock_status,
                payload.description,
            ),
        )
        log_audit(db, user["id"], org_id, "CATALOG_ITEM_ADDED", "catalog_item", cur.lastrowid, payload.sku)
    return {"id": cur.lastrowid, "message": "تمت إضافة الصنف إلى الكتالوج"}


@router.get("/catalog/mine")
def my_catalog(user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        rows = db.execute("SELECT * FROM catalog_items WHERE org_id = ? ORDER BY id DESC", (org_id,)).fetchall()
    return [dict(r) for r in rows]
