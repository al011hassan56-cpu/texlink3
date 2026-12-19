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

    return {
        "disclaimer": DISCLAIMER_AR,
        "request": dict(fr),
        "interests": [dict(i) for i in interests],
        "transactions": [dict(t) for t in txs],
        "settlement": dict(settlement) if settlement else None,
        "documents": [dict(d) | {"url": f"/api/documents/{d['id']}/download"} for d in docs],
    }


@router.put("/requests/{req_id}/status")
def update_financing_status(req_id: int, payload: FinancingStatusUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (req_id,)).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")

        # Requester can only submit their own draft
        if not is_admin_user(user):
            if fr["requester_user_id"] == user["id"] and fr["status"] == "draft" and payload.status == "submitted":
                pass
            else:
                raise HTTPException(status_code=403, detail="تغيير حالة طلب التمويل يتطلب صلاحية الإدارة")

        db.execute(
            """
            UPDATE financing_requests
            SET status = ?, admin_notes = COALESCE(NULLIF(?, ''), admin_notes), updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.admin_notes.strip(), req_id),
        )
        notify_user(
            db,
            fr["requester_user_id"],
            "finance",
            f"تحديث طلب التمويل {fr['financing_number']}",
            f"الحالة الجديدة: {payload.status}",
        )
        log_audit(db, user["id"], user.get("active_org_id"), "FINANCING_STATUS_UPDATED", "financing_request", req_id, payload.status)
    return {"status": payload.status, "message": "تم تحديث حالة طلب التمويل"}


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
        fi = db.execute("SELECT * FROM financing_interests WHERE id = ?", (interest_id,)).fetchone()
        if not fi:
            raise HTTPException(status_code=404, detail="طلب الاهتمام غير موجود")
        db.execute("UPDATE financing_interests SET status = 'accepted' WHERE id = ?", (interest_id,))
        db.execute(
            "UPDATE financing_interests SET status = 'declined' WHERE financing_request_id = ? AND id != ?",
            (fi["financing_request_id"], interest_id),
        )
        db.execute(
            "UPDATE financing_requests SET financier_id = ?, status = 'funded', updated_at = datetime('now') WHERE id = ?",
            (fi["financier_id"], fi["financing_request_id"]),
        )
        log_audit(db, admin["id"], None, "FINANCING_INTEREST_ACCEPTED", "financing_interest", interest_id)
    return {"message": "تم اعتماد الشريك الممول وتحديث حالة الطلب إلى (مموّل تشغيلياً)"}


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

        fr = db.execute("SELECT * FROM financing_requests WHERE id = ?", (req_id,)).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="طلب التمويل غير موجود")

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
