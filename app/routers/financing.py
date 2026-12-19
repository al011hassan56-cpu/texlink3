"""Order Financing Module (Operational Tracking & Coordination Only).

IMPORTANT: No real monetary transfers, escrow, or legal/financial guarantees are executed
inside the application. Real financial execution requires licensed external partners,
formal legal contracts, and accounting review.
"""

import secrets
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import get_current_user, is_admin_user, require_admin
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/financing", tags=["Order Financing"])

DISCLAIMER_AR = (
    "نظام تسجيل وإدارة ومتابعة طلبات تمويل الطلبات الفعلية فقط. لا تنفّذ المنصة تحويلات مالية "
    "حقيقية أو تقدّم ضمانات مالية أو قانونية. أي تنفيذ مالي حقيقي يتم خارجياً عبر عقود قانونية "
    "موثقة وشركاء مرخصين ومراجعة محاسبية."
)

ALLOWED_STATUSES = (
    "draft", "submitted", "under_review", "approved",
    "funded", "in_execution", "delivered", "settled", "closed", "rejected",
)

ALLOWED_FINANCING_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted",),
    "submitted": ("under_review", "rejected"),
    "under_review": ("approved", "rejected"),
    "approved": ("funded", "rejected"),
    "funded": ("in_execution",),
    "in_execution": ("delivered",),
    "delivered": ("settled",),
    "settled": ("closed",),
    "closed": (),
    "rejected": (),
}


class FinancingFromOrderCreate(BaseModel):
    additional_expenses: float = Field(default=0, ge=0)
    expected_revenue: float = Field(default=0, ge=0)
    requested_amount: float = Field(..., gt=0)
    quotation_ref: str = Field(default="", max_length=80)
    expected_execution_date: str = ""
    expected_delivery_date: str = ""
    collection_notes: str = ""
    submit_immediately: bool = False
    disclaimer_accepted: bool = True
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class FinancierProfileUpsert(BaseModel):
    display_name: str = Field(..., min_length=2, max_length=160)
    financier_type: Literal["individual", "company", "fund", "institution"] = "individual"
    ticket_min: float = Field(default=10000, ge=0)
    ticket_max: float = Field(default=500000, ge=0)
    preferred_sectors: str = Field(default="ملابس جاهزة، أقمشة، تصنيع", max_length=300)
    bio: str = Field(default="", max_length=1000)
    phone: str = Field(default="", max_length=30)


class FinancingRequestCreate(BaseModel):
    order_id: Optional[int] = None
    buyer_name: str = Field(..., min_length=2, max_length=160)
    supplier_name: str = Field(..., min_length=2, max_length=160)
    product_details: str = Field(..., min_length=5, max_length=2000)
    quantity: float = Field(..., gt=0)
    unit: str = Field(default="قطعة", max_length=30)
    quotation_ref: str = Field(default="", max_length=80)
    total_order_cost: float = Field(..., gt=0)
    additional_expenses: float = Field(default=0, ge=0)
    expected_revenue: float = Field(default=0, ge=0)
    requested_amount: float = Field(..., gt=0)
    expected_execution_date: str = ""
    expected_delivery_date: str = ""
    collection_notes: str = ""
    submit_immediately: bool = False
    disclaimer_accepted: bool = True
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class FinancingStatusUpdate(BaseModel):
    status: Literal[
        "draft", "submitted", "under_review", "approved",
        "funded", "in_execution", "delivered", "settled", "closed", "rejected"
    ]
    admin_notes: str = Field(default="", max_length=1500)


class FinancingInterestCreate(BaseModel):
    proposed_amount: float = Field(..., gt=0)
    proposed_terms: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=1000)


class FinancingTxCreate(BaseModel):
    tx_type: Literal["funding_recorded", "expense_recorded", "collection_recorded", "settlement_recorded", "fee_recorded"]
    amount: float = Field(..., gt=0)
    reference_note: str = Field(..., min_length=3, max_length=500)
    payment_channel: str = Field(default="تسجيل تشغيلي (خارج المنصة)", max_length=160)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class SettlementCreate(BaseModel):
    collected_amount: float = Field(..., ge=0)
    platform_fee_rate: float = Field(default=0.025, ge=0, le=0.5)
    financier_profit_share_pct: float = Field(default=50.0, ge=0, le=100)
    notes: str = Field(default="", max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


def _assert_fr_access(user: dict, fr: dict, db) -> None:
    if is_admin_user(user):
        return
    if fr["requester_user_id"] == user["id"]:
        return
    oid = user.get("active_org_id")
    if oid and oid in (fr["buyer_org_id"], fr["supplier_org_id"]):
        return
    if fr["financier_id"]:
        f = db.execute("SELECT user_id FROM financiers WHERE id = ?", (fr["financier_id"],)).fetchone()
        if f and f["user_id"] == user["id"]:
            return
    # Allow investor/financier role to view approved/submitted opportunities in read-only mode
    fin_acc = db.execute("SELECT id FROM financiers WHERE user_id = ? AND is_active = 1", (user["id"],)).fetchone()
    if fin_acc and fr["status"] in ("submitted", "under_review", "approved", "funded", "in_execution", "delivered"):
        return
    raise HTTPException(status_code=403, detail="غير مصرح لك بالوصول إلى طلب التمويل هذا")


@router.get("/disclaimer")
def get_disclaimer():
    return {"disclaimer": DISCLAIMER_AR, "custody": False}


@router.get("/financiers/me")
def get_my_financier_profile(user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT * FROM financiers WHERE user_id = ?", (user["id"],)).fetchone()
    return {"profile": dict(row) if row else None, "disclaimer": DISCLAIMER_AR}


@router.put("/financiers/me")
def upsert_my_financier_profile(payload: FinancierProfileUpsert, user: dict = Depends(get_current_user)):
    if payload.ticket_max < payload.ticket_min:
        raise HTTPException(status_code=400, detail="الحد الأقصى للتمويل يجب أن يكون أكبر من أو يساوي الحد الأدنى")
    with get_db() as db:
        existing = db.execute("SELECT id FROM financiers WHERE user_id = ?", (user["id"],)).fetchone()
        if existing:
            db.execute(
                """
                UPDATE financiers
                SET display_name = ?, financier_type = ?, ticket_min = ?, ticket_max = ?,
                    preferred_sectors = ?, bio = ?, phone = ?, updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (
                    payload.display_name.strip(), payload.financier_type, payload.ticket_min,
                    payload.ticket_max, payload.preferred_sectors.strip(), payload.bio.strip(),
                    payload.phone.strip(), user["id"],
                ),
            )
            fin_id = existing["id"]
        else:
            cur = db.execute(
                """
                INSERT INTO financiers (user_id, org_id, display_name, financier_type, ticket_min, ticket_max, preferred_sectors, bio, phone, verification_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                """,
                (
                    user["id"], user.get("active_org_id"), payload.display_name.strip(),
                    payload.financier_type, payload.ticket_min, payload.ticket_max,
                    payload.preferred_sectors.strip(), payload.bio.strip(), payload.phone.strip(),
                ),
            )
            fin_id = cur.lastrowid
        # Promote account_type if regular_user
        if user.get("account_type") == "regular_user":
            db.execute("UPDATE users SET account_type = 'investor_financier' WHERE id = ?", (user["id"],))
        log_audit(db, user["id"], user.get("active_org_id"), "FINANCIER_PROFILE_UPDATED", "financier", fin_id)
    return {"id": fin_id, "message": "تم حفظ ملف الشريك الممول بنجاح وهو قيد المراجعة الإدارية"}


@router.get("/financiers")
def list_financiers(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT f.*, u.email, u.full_name,
                   (SELECT COUNT(*) FROM financing_interests fi WHERE fi.financier_id = f.id) AS interests_count,
                   (SELECT COUNT(*) FROM financing_requests fr WHERE fr.financier_id = f.id) AS funded_requests_count
            FROM financiers f
            JOIN users u ON u.id = f.user_id
            ORDER BY f.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.put("/financiers/{financier_id}/verify")
def verify_financier(financier_id: int, status_val: Literal["verified", "pending", "suspended"] = Query(alias="status"), admin: dict = Depends(require_admin)):
    with get_db() as db:
        f = db.execute("SELECT id, user_id, display_name FROM financiers WHERE id = ?", (financier_id,)).fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="ملف الممول غير موجود")
        db.execute("UPDATE financiers SET verification_status = ?, updated_at = datetime('now') WHERE id = ?", (status_val, financier_id))
        notify_user(db, f["user_id"], "finance", "تحديث حالة اعتماد حساب الممول", f"حالة اعتماد ملفك ({f['display_name']}): {status_val}")
        log_audit(db, admin["id"], None, "FINANCIER_VERIFIED", "financier", financier_id, status_val)
    return {"message": f"تم تحديث حالة الممول إلى {status_val}"}


@router.get("/requests")
def list_financing_requests(status_filter: str | None = Query(default=None, alias="status"), user: dict = Depends(get_current_user)):
    sql = """
        SELECT fr.*, o.order_number, f.display_name AS financier_name,
               (SELECT COUNT(*) FROM financing_interests fi WHERE fi.financing_request_id = fr.id) AS interests_count
        FROM financing_requests fr
        LEFT JOIN orders o ON o.id = fr.order_id
        LEFT JOIN financiers f ON f.id = fr.financier_id
        WHERE 1=1
    """
    params: list = []
    if not is_admin_user(user):
        oid = user.get("active_org_id") or -1
        sql += " AND (fr.requester_user_id = ? OR fr.buyer_org_id = ? OR fr.supplier_org_id = ? OR f.user_id = ?)"
        params.extend([user["id"], oid, oid, user["id"]])
    if status_filter:
        sql += " AND fr.status = ?"
        params.append(status_filter)
    sql += " ORDER BY fr.id DESC"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return {"disclaimer": DISCLAIMER_AR, "requests": [dict(r) for r in rows]}


@router.get("/opportunities")
def list_financing_opportunities(user: dict = Depends(get_current_user)):
    with get_db() as db:
        is_fin = db.execute("SELECT id, verification_status FROM financiers WHERE user_id = ? AND is_active = 1", (user["id"],)).fetchone()
        if not is_admin_user(user) and not is_fin and user.get("account_type") != "investor_financier":
            raise HTTPException(status_code=403, detail="سجل كشريك ممول أولاً للاطلاع على فرص التمويل")

        rows = db.execute(
            """
            SELECT fr.id, fr.financing_number, fr.order_id, o.order_number,
                   fr.buyer_name, fr.supplier_name, fr.product_details,
                   fr.quantity, fr.unit, fr.total_order_cost, fr.additional_expenses,
                   fr.expected_revenue, fr.expected_profit_margin_pct, fr.requested_amount,
                   fr.expected_execution_date, fr.expected_delivery_date, fr.status,
                   fr.is_demo, fr.created_at,
                   (SELECT COUNT(*) FROM financing_interests fi WHERE fi.financing_request_id = fr.id) AS interests_count
            FROM financing_requests fr
            LEFT JOIN orders o ON o.id = fr.order_id
            WHERE fr.status IN ('approved', 'under_review', 'submitted')
            ORDER BY (fr.status = 'approved') DESC, fr.id DESC
            """
        ).fetchall()
    return {"disclaimer": DISCLAIMER_AR, "opportunities": [dict(r) for r in rows]}


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_financing_request(payload: FinancingRequestCreate, user: dict = Depends(get_current_user)):
    if not payload.disclaimer_accepted:
        raise HTTPException(status_code=400, detail="يجب الإقرار بطبيعة نظام التمويل التشغيلية قبل إنشاء الطلب")

    with get_db() as db:
        if payload.idempotency_key:
            dup = db.execute(
                "SELECT id, financing_number, status FROM financing_requests WHERE idempotency_key = ?",
                (payload.idempotency_key.strip(),),
            ).fetchone()
            if dup:
                return dict(dup) | {"duplicate_prevented": True, "message": "تم منع تكرار طلب التمويل"}

        buyer_org_id = user.get("active_org_id")
        supplier_org_id = None
        if payload.order_id:
            ord_row = db.execute("SELECT * FROM orders WHERE id = ?", (payload.order_id,)).fetchone()
            if not ord_row:
                raise HTTPException(status_code=404, detail="الطلب المرتبط غير موجود")
            if not is_admin_user(user) and user.get("active_org_id") not in (ord_row["buyer_org_id"], ord_row["seller_org_id"]):
                raise HTTPException(status_code=403, detail="غير مصرح لك بربط طلب تمويل بهذا الطلب")
            buyer_org_id = ord_row["buyer_org_id"]
            supplier_org_id = ord_row["seller_org_id"]

        total_cost = float(payload.total_order_cost) + float(payload.additional_expenses)
        exp_rev = float(payload.expected_revenue)
        margin_pct = round(((exp_rev - total_cost) / total_cost) * 100, 2) if (exp_rev > 0 and total_cost > 0) else 0.0
        fin_num = _gen_code("FNQ")
        initial_status = "submitted" if payload.submit_immediately else "draft"

        cur = db.execute(
            """
            INSERT INTO financing_requests (
                financing_number, order_id, requester_user_id, buyer_org_id, supplier_org_id,
                buyer_name, supplier_name, product_details, quantity, unit, quotation_ref,
                total_order_cost, additional_expenses, expected_revenue, expected_profit_margin_pct,
                requested_amount, expected_execution_date, expected_delivery_date,
                collection_notes, status, disclaimer_accepted, idempotency_key
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                fin_num, payload.order_id, user["id"], buyer_org_id, supplier_org_id,
                payload.buyer_name.strip(), payload.supplier_name.strip(), payload.product_details.strip(),
                payload.quantity, payload.unit.strip(), payload.quotation_ref.strip(),
                payload.total_order_cost, payload.additional_expenses, exp_rev, margin_pct,
                payload.requested_amount, payload.expected_execution_date.strip(),
                payload.expected_delivery_date.strip(), payload.collection_notes.strip(),
                initial_status, payload.idempotency_key.strip() if payload.idempotency_key else None,
            ),
        )
        fr_id = cur.lastrowid
        if initial_status == "submitted":
            admins = db.execute("SELECT id FROM users WHERE platform_role = 'admin' AND is_active = 1").fetchall()
            for a in admins:
                notify_user(db, a["id"], "finance", f"طلب تمويل جديد ({fin_num})", f"المبلغ المطلوب: {payload.requested_amount:,.2f} ج.م")
        log_audit(db, user["id"], buyer_org_id, "FINANCING_REQUEST_CREATED", "financing_request", fr_id, f"{fin_num}:{initial_status}")

    return {
        "id": fr_id,
        "financing_number": fin_num,
        "status": initial_status,
        "expected_profit_margin_pct": margin_pct,
        "disclaimer": DISCLAIMER_AR,
        "message": "تم حفظ طلب التمويل بنجاح",
    }


@router.get("/requests/{req_id}")
def get_financing_request_detail(req_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        fr = db.execute(
            """
            SELECT fr.*, o.order_number, f.display_name AS financier_name
            FROM financing_requests fr
            LEFT JOIN orders o ON o.id = fr.order_id
            LEFT JOIN financiers f ON f.id = fr.financier_id
            WHERE fr.id = ?
            """,
            (req_id,),
        ).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")
        _assert_fr_access(user, dict(fr), db)

        is_owner_or_admin = is_admin_user(user) or fr["requester_user_id"] == user["id"]
        is_party_org = bool(user.get("active_org_id") and user.get("active_org_id") in (fr["buyer_org_id"], fr["supplier_org_id"]))
        is_assigned_financier = False
        if fr["financier_id"]:
            f_row = db.execute("SELECT user_id FROM financiers WHERE id = ?", (fr["financier_id"],)).fetchone()
            is_assigned_financier = bool(f_row and f_row["user_id"] == user["id"])
        has_private_access = is_owner_or_admin or is_party_org or is_assigned_financier

        if is_owner_or_admin:
            interests = db.execute(
                """
                SELECT fi.*, f.display_name AS financier_name, f.financier_type, f.verification_status
                FROM financing_interests fi
                JOIN financiers f ON f.id = fi.financier_id
                WHERE fi.financing_request_id = ?
                ORDER BY fi.id DESC
                """,
                (req_id,),
            ).fetchall()
        else:
            interests = db.execute(
                """
                SELECT fi.*, f.display_name AS financier_name, f.financier_type, f.verification_status
                FROM financing_interests fi
                JOIN financiers f ON f.id = fi.financier_id
                WHERE fi.financing_request_id = ? AND f.user_id = ?
                """,
                (req_id, user["id"]),
            ).fetchall()

        # STRICT PRIVACY: unassigned financiers browsing opportunities cannot see private ledger/settlement/docs
        txs = []
        settlement = None
        docs = []
        if has_private_access:
            txs = db.execute(
                "SELECT * FROM financing_transactions WHERE financing_request_id = ? ORDER BY id DESC",
                (req_id,),
            ).fetchall()
            settlement = db.execute(
                "SELECT * FROM settlements WHERE financing_request_id = ? ORDER BY id DESC LIMIT 1",
                (req_id,),
            ).fetchone()
            docs = db.execute(
                "SELECT id, original_filename, mime_type, file_size, created_at FROM documents WHERE entity_type = 'financing_request' AND entity_id = ?",
                (req_id,),
            ).fetchall()

        buyer_org_ver = None
        supplier_org_ver = None
        if fr["buyer_org_id"]:
            bo = db.execute("SELECT verification_status FROM organizations WHERE id = ?", (fr["buyer_org_id"],)).fetchone()
            buyer_org_ver = bo["verification_status"] if bo else None
        if fr["supplier_org_id"]:
            so = db.execute("SELECT verification_status FROM organizations WHERE id = ?", (fr["supplier_org_id"],)).fetchone()
            supplier_org_ver = so["verification_status"] if so else None

    return {
        "disclaimer": DISCLAIMER_AR,
        "request": dict(fr) | {
            "buyer_verification_status": buyer_org_ver,
            "supplier_verification_status": supplier_org_ver,
            "allowed_next_statuses": list(ALLOWED_FINANCING_TRANSITIONS.get(fr["status"], ())),
        },
        "interests": [dict(i) for i in interests],
        "transactions": [dict(t) for t in txs],
        "settlement": dict(settlement) if settlement else None,
        "documents": [dict(d) | {"url": f"/api/documents/{d['id']}/download"} for d in docs],
        "private_access": has_private_access,
    }


@router.put("/requests/{req_id}/status")
def update_financing_status(req_id: int, payload: FinancingStatusUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (req_id,)).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")

        cur_status = fr["status"]
        target = payload.status
        allowed = ALLOWED_FINANCING_TRANSITIONS.get(cur_status, ())
        if target not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"انتقال غير مسموح به من حالة ({cur_status}) إلى ({target}). الحالات المسموحة: {', '.join(allowed) or 'لا يوجد'}",
            )

        # Requester can only submit their own draft
        if not is_admin_user(user):
            if fr["requester_user_id"] == user["id"] and cur_status == "draft" and target == "submitted":
                pass
            else:
                raise HTTPException(status_code=403, detail="تغيير حالة طلب التمويل يتطلب صلاحية الإدارة")

        if target == "funded" and not fr["financier_id"]:
            raise HTTPException(status_code=400, detail="لا يمكن تحويل الحالة إلى (مموّل) دون تحديد واعتماد شريك ممول أولاً")
        if target == "settled":
            stl = db.execute("SELECT id FROM settlements WHERE financing_request_id = ?", (req_id,)).fetchone()
            if not stl:
                raise HTTPException(status_code=400, detail="يرجى تسجيل التسوية عبر مسار /settlement أولاً قبل التحويل إلى settled")

        db.execute(
            """
            UPDATE financing_requests
            SET status = ?, admin_notes = COALESCE(NULLIF(?, ''), admin_notes), updated_at = datetime('now')
            WHERE id = ?
            """,
            (target, payload.admin_notes.strip(), req_id),
        )
        notify_user(
            db,
            fr["requester_user_id"],
            "finance",
            f"تحديث طلب التمويل {fr['financing_number']}",
            f"تم الانتقال من ({cur_status}) إلى ({target})",
        )
        log_audit(db, user["id"], user.get("active_org_id"), "FINANCING_STATUS_UPDATED", "financing_request", req_id, f"{cur_status}->{target}")
    return {"status": target, "previous_status": cur_status, "message": "تم تحديث حالة طلب التمويل بنجاح"}


@router.post("/requests/{req_id}/interest", status_code=status.HTTP_201_CREATED)
def express_interest(req_id: int, payload: FinancingInterestCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        fin = db.execute("SELECT * FROM financiers WHERE user_id = ? AND is_active = 1", (user["id"],)).fetchone()
        if not fin:
            raise HTTPException(status_code=400, detail="يجب استكمال ملف الشريك الممول أولاً قبل إبداء الاهتمام")
        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (req_id,)).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")
        if fr["status"] not in ("submitted", "under_review", "approved"):
            raise HTTPException(status_code=400, detail="هذه الفرصة غير متاحة حالياً لإبداء الاهتمام")

        dup = db.execute(
            "SELECT id FROM financing_interests WHERE financing_request_id = ? AND financier_id = ?",
            (req_id, fin["id"]),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="سجّلت اهتمامك بهذه الفرصة مسبقاً")

        cur = db.execute(
            """
            INSERT INTO financing_interests (financing_request_id, financier_id, proposed_amount, proposed_terms, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (req_id, fin["id"], payload.proposed_amount, payload.proposed_terms.strip(), payload.notes.strip()),
        )
        admins = db.execute("SELECT id FROM users WHERE platform_role = 'admin' AND is_active = 1").fetchall()
        for a in admins:
            notify_user(db, a["id"], "finance", f"إبداء اهتمام تمويلي ({fr['financing_number']})", f"من {fin['display_name']} بمبلغ {payload.proposed_amount:,.2f} ج.م")
        log_audit(db, user["id"], user.get("active_org_id"), "FINANCING_INTEREST_CREATED", "financing_request", req_id, f"fin={fin['id']}")
    return {"id": cur.lastrowid, "message": "تم تسجيل إبداء الاهتمام بنجاح وإحالته للمراجعة الإدارية"}


@router.post("/interests/{interest_id}/accept")
def accept_financier_interest(interest_id: int, admin: dict = Depends(require_admin)):
    with get_db() as db:
        fi = db.execute(
            """
            SELECT fi.*, f.verification_status, f.display_name
            FROM financing_interests fi
            JOIN financiers f ON f.id = fi.financier_id
            WHERE fi.id = ?
            """,
            (interest_id,),
        ).fetchone()
        if not fi:
            raise HTTPException(status_code=404, detail="طلب الاهتمام غير موجود")
        if fi["verification_status"] != "verified":
            raise HTTPException(status_code=400, detail="يجب اعتماد وتوثيق حساب الشريك الممول قبل قبول التمويل")

        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (fi["financing_request_id"],)).fetchone()
        if fr["financier_id"] or fr["status"] in ("funded", "in_execution", "delivered", "settled", "closed"):
            raise HTTPException(status_code=409, detail="تم تمويل هذا الطلب بالفعل — تم منع التكرار")
        if fr["status"] != "approved":
            raise HTTPException(status_code=400, detail="يجب اعتماد طلب التمويل إدارياً (approved) قبل قبول عرض الممول وتمويله")

        db.execute("UPDATE financing_interests SET status = 'accepted' WHERE id = ?", (interest_id,))
        db.execute(
            "UPDATE financing_interests SET status = 'declined' WHERE financing_request_id = ? AND id != ?",
            (fi["financing_request_id"], interest_id),
        )
        db.execute(
            "UPDATE financing_requests SET financier_id = ?, status = 'funded', agreement_notes = COALESCE(NULLIF(?, ''), agreement_notes), updated_at = datetime('now') WHERE id = ?",
            (fi["financier_id"], fi["proposed_terms"], fi["financing_request_id"]),
        )
        # Record single funding transaction atomically
        tx_exists = db.execute(
            "SELECT id FROM financing_transactions WHERE financing_request_id = ? AND tx_type = 'funding_recorded'",
            (fi["financing_request_id"],),
        ).fetchone()
        if not tx_exists:
            db.execute(
                """
                INSERT INTO financing_transactions (
                    tx_number, financing_request_id, financier_id, tx_type, amount,
                    reference_note, payment_channel, recorded_by
                )
                VALUES (?, ?, ?, 'funding_recorded', ?, ?, 'تسجيل تشغيلي (خارج المنصة)', ?)
                """,
                (
                    _gen_code("FTX"), fi["financing_request_id"], fi["financier_id"],
                    fi["proposed_amount"], f"اعتماد الشريك الممول: {fi['display_name']}", admin["id"],
                ),
            )
        log_audit(db, admin["id"], None, "FINANCING_INTEREST_ACCEPTED", "financing_request", fi["financing_request_id"], f"financier={fi['financier_id']}")
    return {"status": "funded", "message": "تم اعتماد الشريك الممول وتحديث حالة الطلب إلى (مموّل تشغيلياً)"}


@router.post("/requests/{req_id}/transactions", status_code=status.HTTP_201_CREATED)
def record_financing_transaction(req_id: int, payload: FinancingTxCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        if payload.idempotency_key:
            dup = db.execute(
                "SELECT id, tx_number FROM financing_transactions WHERE idempotency_key = ?",
                (payload.idempotency_key.strip(),),
            ).fetchone()
            if dup:
                return dict(dup) | {"duplicate_prevented": True, "message": "تم منع تكرار القيد المالي"}

        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (req_id,)).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")

        if payload.tx_type == "funding_recorded":
            dup_f = db.execute(
                "SELECT id FROM financing_transactions WHERE financing_request_id = ? AND tx_type = 'funding_recorded'",
                (req_id,),
            ).fetchone()
            if dup_f:
                raise HTTPException(status_code=409, detail="تم تسجيل قيد التمويل لهذا الطلب مسبقاً — يُمنع التكرار")

        tx_num = _gen_code("FTX")
        cur = db.execute(
            """
            INSERT INTO financing_transactions (
                tx_number, financing_request_id, financier_id, tx_type, amount,
                reference_note, payment_channel, recorded_by, idempotency_key
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tx_num, req_id, fr["financier_id"], payload.tx_type, payload.amount,
                payload.reference_note.strip(), payload.payment_channel.strip(),
                admin["id"], payload.idempotency_key.strip() if payload.idempotency_key else None,
            ),
        )
        if payload.tx_type == "collection_recorded":
            db.execute(
                "UPDATE financing_requests SET collected_amount = collected_amount + ?, updated_at = datetime('now') WHERE id = ?",
                (payload.amount, req_id),
            )
        log_audit(db, admin["id"], None, "FINANCING_TX_RECORDED", "financing_request", req_id, f"{payload.tx_type}:{payload.amount}")
    return {"id": cur.lastrowid, "tx_number": tx_num, "message": "تم تسجيل القيد التشغيلي بنجاح"}


@router.post("/requests/{req_id}/settlement", status_code=status.HTTP_201_CREATED)
def record_settlement(req_id: int, payload: SettlementCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        if payload.idempotency_key:
            dup = db.execute(
                "SELECT id, settlement_number FROM settlements WHERE idempotency_key = ?",
                (payload.idempotency_key.strip(),),
            ).fetchone()
            if dup:
                return dict(dup) | {"duplicate_prevented": True, "message": "تم منع تكرار التسوية"}

        existing_stl = db.execute(
            "SELECT id, settlement_number FROM settlements WHERE financing_request_id = ?",
            (req_id,),
        ).fetchone()
        if existing_stl:
            raise HTTPException(
                status_code=409,
                detail=f"تم تسجيل التسوية لهذا الطلب بالفعل ({existing_stl['settlement_number']}) — يُمنع تكرار التسوية",
            )

        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (req_id,)).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")
        if fr["status"] not in ("delivered", "funded", "in_execution"):
            raise HTTPException(status_code=400, detail=f"لا يمكن تسوية طلب في حالة ({fr['status']}) — يجب أن يكون ممولاً/تم تسليمه")

        principal = float(fr["requested_amount"])
        total_cost = float(fr["total_order_cost"]) + float(fr["additional_expenses"])
        collected = float(payload.collected_amount)
        gross_profit = round(collected - total_cost, 2)
        platform_fee = round(max(0.0, gross_profit) * float(payload.platform_fee_rate), 2)
        distributable = round(max(0.0, gross_profit - platform_fee), 2)
        financier_share = round(distributable * (float(payload.financier_profit_share_pct) / 100.0), 2)
        operator_share = round(distributable - financier_share, 2)
        net_balance = round(collected - principal - platform_fee - financier_share, 2)

        set_num = _gen_code("STL")
        cur = db.execute(
            """
            INSERT INTO settlements (
                settlement_number, financing_request_id, principal_amount, collected_amount,
                gross_profit, platform_fee_amount, financier_share_amount, operator_share_amount,
                net_balance, status, notes, settled_by, idempotency_key, settled_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'settled', ?, ?, ?, datetime('now'))
            """,
            (
                set_num, req_id, principal, collected, gross_profit, platform_fee,
                financier_share, operator_share, net_balance, payload.notes.strip(),
                admin["id"], payload.idempotency_key.strip() if payload.idempotency_key else None,
            ),
        )
        db.execute(
            "UPDATE financing_requests SET collected_amount = ?, status = 'settled', updated_at = datetime('now') WHERE id = ?",
            (collected, req_id),
        )
        log_audit(db, admin["id"], None, "FINANCING_SETTLED", "settlement", cur.lastrowid, f"{set_num}:profit={gross_profit}")
    return {
        "id": cur.lastrowid,
        "settlement_number": set_num,
        "gross_profit": gross_profit,
        "platform_fee_amount": platform_fee,
        "financier_share_amount": financier_share,
        "operator_share_amount": operator_share,
        "net_balance": net_balance,
        "disclaimer": DISCLAIMER_AR,
        "message": "تم تسجيل التسوية التشغيلية النهائية بنجاح",
    }


@router.post("/requests/from-order/{order_id}", status_code=status.HTTP_201_CREATED)
def create_financing_from_order(order_id: int, payload: FinancingFromOrderCreate, user: dict = Depends(get_current_user)):
    if not payload.disclaimer_accepted:
        raise HTTPException(status_code=400, detail="يجب الإقرار بطبيعة نظام التمويل التشغيلية قبل إنشاء الطلب")

    with get_db() as db:
        if payload.idempotency_key:
            dup = db.execute(
                "SELECT id, financing_number, status FROM financing_requests WHERE idempotency_key = ?",
                (payload.idempotency_key.strip(),),
            ).fetchone()
            if dup:
                return dict(dup) | {"duplicate_prevented": True, "message": "تم منع تكرار طلب التمويل"}

        order = db.execute(
            """
            SELECT o.*, b.name AS buyer_name, b.verification_status AS buyer_ver,
                   s.name AS supplier_name, s.verification_status AS supplier_ver
            FROM orders o
            JOIN organizations b ON b.id = o.buyer_org_id
            JOIN organizations s ON s.id = o.seller_org_id
            WHERE o.id = ?
            """,
            (order_id,),
        ).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        if not is_admin_user(user) and user.get("active_org_id") not in (order["buyer_org_id"], order["seller_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بإنشاء تمويل لهذا الطلب")
        if order["status"] in ("cancelled", "completed"):
            raise HTTPException(status_code=400, detail="لا يمكن تمويل طلب ملغي أو مكتمل بالفعل")

        total_cost = float(order["total_amount"])
        combined_cost = total_cost + float(payload.additional_expenses)
        exp_rev = float(payload.expected_revenue)
        margin_pct = round(((exp_rev - combined_cost) / combined_cost) * 100, 2) if (exp_rev > 0 and combined_cost > 0) else 0.0
        fin_num = _gen_code("FNQ")
        initial_status = "submitted" if payload.submit_immediately else "draft"

        cur = db.execute(
            """
            INSERT INTO financing_requests (
                financing_number, order_id, requester_user_id, buyer_org_id, supplier_org_id,
                buyer_name, supplier_name, product_details, quantity, unit, quotation_ref,
                total_order_cost, additional_expenses, expected_revenue, expected_profit_margin_pct,
                requested_amount, expected_execution_date, expected_delivery_date,
                collection_notes, status, disclaimer_accepted, idempotency_key
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                fin_num, order_id, user["id"], order["buyer_org_id"], order["seller_org_id"],
                order["buyer_name"], order["supplier_name"], order["title"],
                order["quantity"], order["unit"], payload.quotation_ref.strip(),
                total_cost, payload.additional_expenses, exp_rev, margin_pct,
                payload.requested_amount, payload.expected_execution_date.strip(),
                payload.expected_delivery_date.strip(), payload.collection_notes.strip(),
                initial_status, payload.idempotency_key.strip() if payload.idempotency_key else None,
            ),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "FINANCING_CREATED_FROM_ORDER", "financing_request", cur.lastrowid, f"{fin_num}:order={order_id}")

    return {
        "id": cur.lastrowid,
        "financing_number": fin_num,
        "order_number": order["order_number"],
        "status": initial_status,
        "total_order_cost": total_cost,
        "expected_profit_margin_pct": margin_pct,
        "buyer_verified": order["buyer_ver"] == "verified",
        "supplier_verified": order["supplier_ver"] == "verified",
        "disclaimer": DISCLAIMER_AR,
        "message": "تم إنشاء طلب التمويل مباشرة من الطلب التجاري المؤهل",
    }


@router.get("/dashboard")
def get_financing_dashboard(role_view: str | None = Query(default=None), user: dict = Depends(get_current_user)):
    """Role-specific financing dashboard strictly separating projected vs actual values."""
    with get_db() as db:
        fin_prof = db.execute("SELECT * FROM financiers WHERE user_id = ?", (user["id"],)).fetchone()
        active_org = user.get("active_org")

        if role_view is None:
            if is_admin_user(user):
                role_view = "admin"
            elif fin_prof or user.get("account_type") == "investor_financier":
                role_view = "financier"
            elif active_org and active_org["org_type"] in ("supplier", "factory"):
                role_view = "supplier"
            else:
                role_view = "buyer"

        if role_view == "admin" and not is_admin_user(user):
            raise HTTPException(status_code=403, detail="لوحة تمويل الإدارة متاحة للمدير فقط")

        if role_view == "admin":
            proj = db.execute(
                """
                SELECT COUNT(*) AS total_requests,
                       COALESCE(SUM(total_order_cost + additional_expenses), 0) AS projected_total_cost,
                       COALESCE(SUM(expected_revenue), 0) AS projected_revenue,
                       COALESCE(SUM(requested_amount), 0) AS total_requested_amount
                FROM financing_requests WHERE status != 'rejected'
                """
            ).fetchone()
            act = db.execute(
                """
                SELECT COALESCE(SUM(CASE WHEN tx_type = 'funding_recorded' THEN amount ELSE 0 END), 0) AS actual_funded,
                       COALESCE(SUM(CASE WHEN tx_type = 'collection_recorded' THEN amount ELSE 0 END), 0) AS actual_collected
                FROM financing_transactions
                """
            ).fetchone()
            stl = db.execute(
                """
                SELECT COUNT(*) AS settled_count,
                       COALESCE(SUM(gross_profit), 0) AS actual_gross_profit,
                       COALESCE(SUM(platform_fee_amount), 0) AS actual_platform_fees
                FROM settlements WHERE status = 'settled'
                """
            ).fetchone()
            by_status = db.execute("SELECT status, COUNT(*) AS count FROM financing_requests GROUP BY status").fetchall()
            return {
                "role_view": "admin",
                "disclaimer": DISCLAIMER_AR,
                "projected": dict(proj),
                "actual": dict(act) | dict(stl),
                "by_status": {r["status"]: r["count"] for r in by_status},
            }

        if role_view == "financier":
            fin_id = fin_prof["id"] if fin_prof else -1
            opps_cnt = db.execute("SELECT COUNT(*) AS c FROM financing_requests WHERE status IN ('approved', 'under_review', 'submitted')").fetchone()["c"]
            my_int = db.execute("SELECT COUNT(*) AS c FROM financing_interests WHERE financier_id = ?", (fin_id,)).fetchone()["c"]
            deals = db.execute(
                """
                SELECT COUNT(*) AS funded_deals,
                       COALESCE(SUM(requested_amount), 0) AS projected_exposure,
                       COALESCE(SUM(expected_revenue - (total_order_cost + additional_expenses)), 0) AS projected_total_profit
                FROM financing_requests WHERE financier_id = ?
                """,
                (fin_id,),
            ).fetchone()
            act_stl = db.execute(
                """
                SELECT COALESCE(SUM(s.financier_share_amount), 0) AS actual_financier_profit,
                       COALESCE(SUM(s.principal_amount), 0) AS actual_settled_principal
                FROM settlements s
                JOIN financing_requests fr ON fr.id = s.financing_request_id
                WHERE fr.financier_id = ? AND s.status = 'settled'
                """,
                (fin_id,),
            ).fetchone()
            return {
                "role_view": "financier",
                "disclaimer": DISCLAIMER_AR,
                "financier_verified": bool(fin_prof and fin_prof["verification_status"] == "verified"),
                "projected": {"eligible_opportunities": opps_cnt, "my_interests": my_int} | dict(deals),
                "actual": dict(act_stl),
            }

        oid = user.get("active_org_id") or -1
        if role_view == "supplier":
            proj = db.execute(
                """
                SELECT COUNT(*) AS total_requests,
                       COALESCE(SUM(total_order_cost), 0) AS projected_order_value,
                       COALESCE(SUM(requested_amount), 0) AS projected_funding
                FROM financing_requests WHERE supplier_org_id = ?
                """,
                (oid,),
            ).fetchone()
            act = db.execute(
                """
                SELECT COUNT(*) AS active_in_execution,
                       COALESCE(SUM(collected_amount), 0) AS actual_collected
                FROM financing_requests WHERE supplier_org_id = ? AND status IN ('funded', 'in_execution', 'delivered', 'settled', 'closed')
                """,
                (oid,),
            ).fetchone()
            return {"role_view": "supplier", "disclaimer": DISCLAIMER_AR, "projected": dict(proj), "actual": dict(act)}

        # Buyer default
        proj = db.execute(
            """
            SELECT COUNT(*) AS total_requests,
                   COALESCE(SUM(total_order_cost + additional_expenses), 0) AS projected_total_cost,
                   COALESCE(SUM(requested_amount), 0) AS projected_requested_funding,
                   COALESCE(SUM(expected_revenue), 0) AS projected_revenue
            FROM financing_requests WHERE requester_user_id = ? OR buyer_org_id = ?
            """,
            (user["id"], oid),
        ).fetchone()
        act = db.execute(
            """
            SELECT COUNT(*) AS funded_count,
                   COALESCE(SUM(collected_amount), 0) AS actual_collected
            FROM financing_requests
            WHERE (requester_user_id = ? OR buyer_org_id = ?) AND status IN ('funded', 'in_execution', 'delivered', 'settled', 'closed')
            """,
            (user["id"], oid),
        ).fetchone()
        return {"role_view": "buyer", "disclaimer": DISCLAIMER_AR, "projected": dict(proj), "actual": dict(act)}


@router.get("/requests/{req_id}/history")
def get_financing_history(req_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (req_id,)).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")

        is_owner_or_admin = is_admin_user(user) or fr["requester_user_id"] == user["id"]
        is_party_org = bool(user.get("active_org_id") and user.get("active_org_id") in (fr["buyer_org_id"], fr["supplier_org_id"]))
        is_assigned_fin = False
        if fr["financier_id"]:
            f_row = db.execute("SELECT user_id FROM financiers WHERE id = ?", (fr["financier_id"],)).fetchone()
            is_assigned_fin = bool(f_row and f_row["user_id"] == user["id"])
        if not (is_owner_or_admin or is_party_org or is_assigned_fin):
            raise HTTPException(status_code=403, detail="سجل المعاملات خاص بأطراف التمويل والإدارة فقط")

        txs = db.execute(
            "SELECT tx_number, tx_type, amount, reference_note, payment_channel, created_at FROM financing_transactions WHERE financing_request_id = ? ORDER BY id ASC",
            (req_id,),
        ).fetchall()
        audits = db.execute(
            "SELECT action, details, created_at FROM audit_logs WHERE entity_type = 'financing_request' AND entity_id = ? ORDER BY id ASC",
            (req_id,),
        ).fetchall()
    return {
        "financing_number": fr["financing_number"],
        "transactions": [dict(t) for t in txs],
        "audit_events": [dict(a) for a in audits],
    }
