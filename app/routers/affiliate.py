"""Affiliate Marketing Network Router.

Strict Commission Policy: Commissions are created in 'pending_collection' state
and CANNOT become eligible/approved until the linked order is verified as collected
and completed.
"""

import secrets
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.config import settings
from app.database import get_db
from app.security import get_current_user, require_admin
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/affiliate", tags=["Affiliate Network"])


class AffiliateRegisterRequest(BaseModel):
    display_name: str = Field(..., min_length=2, max_length=120)
    bio: str = Field(default="", max_length=600)
    channels: str = Field(default="", max_length=300)
    phone: str = Field(default="", max_length=30)
    payout_method_note: str = Field(default="", max_length=200)


class ManualReferralCreate(BaseModel):
    lead_name: str = Field(..., min_length=2, max_length=140)
    lead_contact: str = Field(..., min_length=4, max_length=140)


class PayoutRequestCreate(BaseModel):
    amount: float = Field(..., gt=0)
    method_note: str = Field(..., min_length=3, max_length=200)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class AdminCommissionStatusUpdate(BaseModel):
    status: Literal["eligible", "approved", "paid", "cancelled"]
    notes: str = ""


class AdminPayoutUpdate(BaseModel):
    status: Literal["approved", "paid", "rejected"]
    admin_notes: str = ""


class CampaignCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=160)
    catalog_item_id: Optional[int] = None
    commission_rate: float = Field(..., ge=0, le=0.5)
    description: str = Field(default="", max_length=1000)
    starts_at: str = ""
    ends_at: str = ""
    status: Literal["draft", "active", "paused", "ended"] = "active"


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


@router.get("/me")
def get_my_affiliate_dashboard(user: dict = Depends(get_current_user)):
    with get_db() as db:
        acc = db.execute("SELECT * FROM affiliate_accounts WHERE user_id = ?", (user["id"],)).fetchone()
        if not acc:
            return {"enrolled": False, "account": None}

        referrals = db.execute(
            """
            SELECT r.*, o.order_number, o.total_amount, o.commercial_stage, o.payment_status
            FROM referrals r
            LEFT JOIN orders o ON o.id = r.order_id
            WHERE r.affiliate_id = ?
            ORDER BY r.id DESC
            """,
            (acc["id"],),
        ).fetchall()
        commissions = db.execute(
            """
            SELECT c.*, o.order_number, o.commercial_stage, o.payment_status, o.collected_amount
            FROM commissions c
            JOIN orders o ON o.id = c.order_id
            WHERE c.affiliate_id = ?
            ORDER BY c.id DESC
            """,
            (acc["id"],),
        ).fetchall()
        payouts = db.execute(
            "SELECT * FROM affiliate_payouts WHERE affiliate_id = ? ORDER BY id DESC",
            (acc["id"],),
        ).fetchall()
        totals = db.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN status = 'pending_collection' THEN commission_amount ELSE 0 END), 0) AS pending_total,
                COALESCE(SUM(CASE WHEN status = 'eligible' THEN commission_amount ELSE 0 END), 0) AS eligible_total,
                COALESCE(SUM(CASE WHEN status = 'approved' THEN commission_amount ELSE 0 END), 0) AS approved_total,
                COALESCE(SUM(CASE WHEN status = 'paid' THEN commission_amount ELSE 0 END), 0) AS paid_total
            FROM commissions WHERE affiliate_id = ?
            """,
            (acc["id"],),
        ).fetchone()
    return {
        "enrolled": True,
        "account": dict(acc),
        "totals": dict(totals),
        "referrals": [dict(r) for r in referrals],
        "commissions": [dict(c) for c in commissions],
        "payouts": [dict(p) for p in payouts],
        "policy_notice": "لا تُعتمد العمولة النهائية أو تصبح قابلة للصرف إلا بعد التحقق من تسليم الطلب وتحصيل قيمته فعلياً.",
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_affiliate(payload: AffiliateRegisterRequest, user: dict = Depends(get_current_user)):
    with get_db() as db:
        existing = db.execute("SELECT * FROM affiliate_accounts WHERE user_id = ?", (user["id"],)).fetchone()
        if existing:
            db.execute(
                """
                UPDATE affiliate_accounts
                SET display_name = ?, bio = ?, channels = ?, phone = ?, payout_method_note = ?, updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (payload.display_name.strip(), payload.bio.strip(), payload.channels.strip(), payload.phone.strip(), payload.payout_method_note.strip(), user["id"]),
            )
            return {"id": existing["id"], "referral_code": existing["referral_code"], "message": "تم تحديث ملف المسوق بالعمولة"}

        ref_code = f"TEX-{secrets.token_hex(3).upper()}"
        cur = db.execute(
            """
            INSERT INTO affiliate_accounts (user_id, referral_code, display_name, bio, channels, phone, payout_method_note, commission_rate, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active')
            """,
            (
                user["id"], ref_code, payload.display_name.strip(), payload.bio.strip(),
                payload.channels.strip(), payload.phone.strip(), payload.payout_method_note.strip(),
                settings.DEFAULT_AFFILIATE_RATE,
            ),
        )
        if user.get("account_type") == "regular_user":
            db.execute("UPDATE users SET account_type = 'affiliate_marketer' WHERE id = ?", (user["id"],))
        log_audit(db, user["id"], user.get("active_org_id"), "AFFILIATE_REGISTERED", "affiliate_account", cur.lastrowid, ref_code)
    return {"id": cur.lastrowid, "referral_code": ref_code, "message": f"تم تسجيلك كمسوق بالعمولة بنجاح — كود الإحالة: {ref_code}"}


@router.get("/products")
def list_affiliate_products():
    with get_db() as db:
        rows = db.execute(
            """
            SELECT c.id, c.sku, c.name, c.category, c.unit, c.moq, c.reference_price,
                   c.affiliate_commission_rate, o.name AS supplier_name, o.id AS supplier_org_id
            FROM catalog_items c
            JOIN organizations o ON o.id = c.org_id
            WHERE c.is_public = 1 AND c.affiliate_enabled = 1 AND o.is_active = 1
            ORDER BY c.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/track/{referral_code}")
def track_referral_click(referral_code: str):
    code = referral_code.strip().upper()
    with get_db() as db:
        acc = db.execute("SELECT id FROM affiliate_accounts WHERE UPPER(referral_code) = ? AND status = 'active'", (code,)).fetchone()
        if not acc:
            raise HTTPException(status_code=404, detail="كود الإحالة غير صالح")
        db.execute("UPDATE affiliate_accounts SET total_clicks = total_clicks + 1 WHERE id = ?", (acc["id"],))
    return {"ok": True, "referral_code": code}


@router.post("/referrals", status_code=status.HTTP_201_CREATED)
def log_manual_referral(payload: ManualReferralCreate, user: dict = Depends(get_current_user)):
    contact_norm = payload.lead_contact.strip().lower()
    with get_db() as db:
        acc = db.execute("SELECT * FROM affiliate_accounts WHERE user_id = ? AND status = 'active'", (user["id"],)).fetchone()
        if not acc:
            raise HTTPException(status_code=400, detail="سجل أولاً في برنامج المسوقين بالعمولة")
        # Prevent duplicate lead attribution by the same affiliate
        dup = db.execute(
            "SELECT id FROM referrals WHERE affiliate_id = ? AND LOWER(lead_contact) = ?",
            (acc["id"], contact_norm),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="تم تسجيل هذا العميل المحال مسبقاً — يُمنع تكرار الإحالة")
        cur = db.execute(
            """
            INSERT INTO referrals (affiliate_id, referral_code, lead_name, lead_contact, status)
            VALUES (?, ?, ?, ?, 'tracked')
            """,
            (acc["id"], acc["referral_code"], payload.lead_name.strip(), contact_norm),
        )
    return {"id": cur.lastrowid, "message": "تم تسجيل العميل المحال ومتابعته"}


@router.get("/campaigns")
def list_affiliate_campaigns(include_all: bool = Query(default=False)):
    sql = """
        SELECT ac.*, c.name AS product_name, c.sku AS product_sku, c.reference_price
        FROM affiliate_campaigns ac
        LEFT JOIN catalog_items c ON c.id = ac.catalog_item_id
        WHERE 1=1
    """
    if not include_all:
        sql += " AND ac.status = 'active'"
    sql += " ORDER BY ac.id DESC"
    with get_db() as db:
        rows = db.execute(sql).fetchall()
    return [dict(r) for r in rows]


@router.post("/admin/campaigns", status_code=status.HTTP_201_CREATED)
def create_affiliate_campaign(payload: CampaignCreate, admin: dict = Depends(require_admin)):
    code = _gen_code("CMP")
    with get_db() as db:
        if payload.catalog_item_id is not None:
            p = db.execute("SELECT id FROM catalog_items WHERE id = ?", (payload.catalog_item_id,)).fetchone()
            if not p:
                raise HTTPException(status_code=404, detail="المنتج المرتبط بالحملة غير موجود")
        cur = db.execute(
            """
            INSERT INTO affiliate_campaigns (code, name, catalog_item_id, commission_rate, description, starts_at, ends_at, status, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code, payload.name.strip(), payload.catalog_item_id, payload.commission_rate,
                payload.description.strip(), payload.starts_at.strip(), payload.ends_at.strip(),
                payload.status, admin["id"],
            ),
        )
        log_audit(db, admin["id"], None, "AFFILIATE_CAMPAIGN_CREATED", "affiliate_campaign", cur.lastrowid, code)
    return {"id": cur.lastrowid, "code": code, "message": "تم إنشاء حملة التسويق بالعمولة بنجاح"}


@router.post("/payouts", status_code=status.HTTP_201_CREATED)
def request_affiliate_payout(payload: PayoutRequestCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        if payload.idempotency_key:
            dup = db.execute(
                "SELECT id, payout_number FROM affiliate_payouts WHERE idempotency_key = ?",
                (payload.idempotency_key.strip(),),
            ).fetchone()
            if dup:
                return dict(dup) | {"duplicate_prevented": True, "message": "تم منع تكرار طلب الصرف"}

        acc = db.execute("SELECT * FROM affiliate_accounts WHERE user_id = ? AND status = 'active'", (user["id"],)).fetchone()
        if not acc:
            raise HTTPException(status_code=400, detail="لا يوجد حساب مسوق نشط")

        approved_amt = db.execute(
            "SELECT COALESCE(SUM(commission_amount), 0) AS v FROM commissions WHERE affiliate_id = ? AND status = 'approved'",
            (acc["id"],),
        ).fetchone()["v"]
        requested_amt = db.execute(
            "SELECT COALESCE(SUM(amount), 0) AS v FROM affiliate_payouts WHERE affiliate_id = ? AND status IN ('requested', 'approved')",
            (acc["id"],),
        ).fetchone()["v"]
        available = round(float(approved_amt) - float(requested_amt), 2)
        if payload.amount > available:
            raise HTTPException(
                status_code=400,
                detail=f"المبلغ المطلوب ({payload.amount:,.2f} ج.م) يتجاوز الرصيد المعتمد المتاح للصرف ({available:,.2f} ج.م)",
            )

        p_num = _gen_code("PAY")
        cur = db.execute(
            """
            INSERT INTO affiliate_payouts (payout_number, affiliate_id, amount, method_note, status, idempotency_key)
            VALUES (?, ?, ?, ?, 'requested', ?)
            """,
            (p_num, acc["id"], payload.amount, payload.method_note.strip(), payload.idempotency_key.strip() if payload.idempotency_key else None),
        )
        log_audit(db, user["id"], None, "PAYOUT_REQUESTED", "affiliate_payout", cur.lastrowid, f"{p_num}:{payload.amount}")
    return {"id": cur.lastrowid, "payout_number": p_num, "message": "تم تسجيل طلب صرف العمولة وإحالته للإدارة"}


# --- Admin Affiliate Management ---
@router.get("/admin/overview")
def admin_affiliate_overview(admin: dict = Depends(require_admin)):
    with get_db() as db:
        affiliates = db.execute(
            """
            SELECT a.*, u.email,
                   (SELECT COUNT(*) FROM referrals r WHERE r.affiliate_id = a.id) AS referrals_count,
                   (SELECT COALESCE(SUM(c.commission_amount), 0) FROM commissions c WHERE c.affiliate_id = a.id AND c.status = 'approved') AS approved_balance,
                   (SELECT COALESCE(SUM(c.commission_amount), 0) FROM commissions c WHERE c.affiliate_id = a.id AND c.status = 'paid') AS paid_total
            FROM affiliate_accounts a
            JOIN users u ON u.id = a.user_id
            ORDER BY a.id DESC
            """
        ).fetchall()
        commissions = db.execute(
            """
            SELECT c.*, a.display_name AS affiliate_name, a.referral_code,
                   o.order_number, o.commercial_stage, o.payment_status, o.collected_amount, o.total_amount
            FROM commissions c
            JOIN affiliate_accounts a ON a.id = c.affiliate_id
            JOIN orders o ON o.id = c.order_id
            ORDER BY c.id DESC
            """
        ).fetchall()
        payouts = db.execute(
            """
            SELECT p.*, a.display_name AS affiliate_name, a.referral_code
            FROM affiliate_payouts p
            JOIN affiliate_accounts a ON a.id = p.affiliate_id
            ORDER BY p.id DESC
            """
        ).fetchall()
    return {
        "affiliates": [dict(a) for a in affiliates],
        "commissions": [dict(c) for c in commissions],
        "payouts": [dict(p) for p in payouts],
    }


@router.put("/admin/commissions/{commission_id}")
def admin_update_commission(commission_id: int, payload: AdminCommissionStatusUpdate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        comm = db.execute(
            """
            SELECT c.*, o.payment_status, o.collected_amount, o.total_amount, o.commercial_stage, a.user_id
            FROM commissions c
            JOIN orders o ON o.id = c.order_id
            JOIN affiliate_accounts a ON a.id = c.affiliate_id
            WHERE c.id = ?
            """,
            (commission_id,),
        ).fetchone()
        if not comm:
            raise HTTPException(status_code=404, detail="سجل العمولة غير موجود")

        # Strict enforcement: cannot approve or pay commission on an uncollected order!
        if payload.status in ("approved", "paid", "eligible"):
            is_collected = (
                comm["payment_status"] == "collected"
                or float(comm["collected_amount"] or 0) >= float(comm["total_amount"])
            )
            if not is_collected:
                raise HTTPException(
                    status_code=400,
                    detail="سياسة المنصة: لا يمكن اعتماد أو صرف عمولة لطلب لم يتم التحقق من تحصيله الكامل بعد",
                )

        paid_sql = "datetime('now')" if payload.status == "paid" else "paid_at"
        db.execute(
            f"""
            UPDATE commissions
            SET status = ?, notes = COALESCE(NULLIF(?, ''), notes),
                verified_by = ?, verified_at = datetime('now'), paid_at = {paid_sql}
            WHERE id = ?
            """,
            (payload.status, payload.notes.strip(), admin["id"], commission_id),
        )
        notify_user(db, comm["user_id"], "finance", f"تحديث حالة العمولة {comm['commission_number']}", f"الحالة الجديدة: {payload.status}")
        log_audit(db, admin["id"], None, "COMMISSION_STATUS_UPDATED", "commission", commission_id, payload.status)
    return {"message": f"تم تحديث حالة العمولة إلى {payload.status}"}


@router.put("/admin/payouts/{payout_id}")
def admin_update_payout(payout_id: int, payload: AdminPayoutUpdate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        p = db.execute(
            """
            SELECT p.*, a.user_id
            FROM affiliate_payouts p
            JOIN affiliate_accounts a ON a.id = p.affiliate_id
            WHERE p.id = ?
            """,
            (payout_id,),
        ).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="طلب الصرف غير موجود")
        db.execute(
            """
            UPDATE affiliate_payouts
            SET status = ?, admin_notes = ?, processed_by = ?, processed_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.admin_notes.strip(), admin["id"], payout_id),
        )
        notify_user(db, p["user_id"], "finance", f"تحديث طلب الصرف {p['payout_number']}", f"الحالة الجديدة: {payload.status}")
        log_audit(db, admin["id"], None, "PAYOUT_STATUS_UPDATED", "affiliate_payout", payout_id, payload.status)
    return {"message": f"تم تحديث طلب الصرف إلى {payload.status}"}
