"""Marketplace & Commerce Router.

Manages product catalog browsing, pricing, supplier links, multi-item commercial
orders, idempotent creation, the 9-stage commercial lifecycle, collection recording,
and commission eligibility triggers.
"""

import secrets
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.config import settings
from app.database import get_db
from app.security import assert_org_role, get_current_user, is_admin_user, require_admin
from app.services.audit import log_audit, notify_org_members
from app.services.common import normalize_pagination

router = APIRouter(prefix="/api/marketplace", tags=["Marketplace & Commerce"])

COMMERCIAL_STAGES = (
    "new",
    "under_review",
    "quotation",
    "approved",
    "processing",
    "shipped",
    "delivered",
    "collected",
    "completed",
    "cancelled",
)

# Maps 9-stage commercial workflow onto legacy orders.status for full backwards compatibility
STAGE_TO_LEGACY_STATUS = {
    "new": "created",
    "under_review": "created",
    "quotation": "created",
    "approved": "confirmed",
    "processing": "in_production",
    "shipped": "shipped",
    "delivered": "delivered",
    "collected": "delivered",
    "completed": "completed",
    "cancelled": "cancelled",
}


class CategoryCreate(BaseModel):
    name_ar: str = Field(..., min_length=2, max_length=100)
    slug: str = Field(..., min_length=2, max_length=80)
    scope: Literal["product", "company", "pattern", "community", "service"] = "product"
    description: str = ""


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    category: Optional[str] = None
    reference_price: Optional[float] = Field(default=None, ge=0)
    moq: Optional[float] = Field(default=None, gt=0)
    stock_status: Optional[Literal["in_stock", "made_to_order", "low_stock", "out_of_stock"]] = None
    lead_time_days: Optional[int] = Field(default=None, ge=1)
    description: Optional[str] = None
    is_public: Optional[bool] = None
    affiliate_enabled: Optional[bool] = None
    affiliate_commission_rate: Optional[float] = Field(default=None, ge=0, le=0.5)
    image_url: Optional[str] = None


class OrderItemInput(BaseModel):
    catalog_item_id: Optional[int] = None
    item_name: str = Field(..., min_length=2, max_length=200)
    sku: str = ""
    unit: str = "قطعة"
    quantity: float = Field(..., gt=0)
    unit_price: float = Field(..., gt=0)
    notes: str = ""


class CommercialOrderCreate(BaseModel):
    seller_org_id: int
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(default="ملابس جاهزة", max_length=80)
    delivery_governorate: str = Field(default="القاهرة", max_length=60)
    delivery_address: str = Field(default="", max_length=250)
    items: list[OrderItemInput] = Field(..., min_length=1)
    estimated_cost: float = Field(default=0, ge=0)
    affiliate_code: Optional[str] = Field(default=None, max_length=40)
    notes: str = Field(default="", max_length=1500)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class CommercialStageUpdate(BaseModel):
    commercial_stage: Literal[
        "new", "under_review", "quotation", "approved", "processing",
        "shipped", "delivered", "collected", "completed", "cancelled"
    ]
    note: str = Field(default="", max_length=1000)


class CollectionRecordRequest(BaseModel):
    collected_amount: float = Field(..., gt=0)
    payment_method_note: str = Field(default="تحصيل بنكي / نقدي موثق", max_length=200)
    mark_completed: bool = False


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


@router.get("/categories")
def list_categories(scope: str | None = Query(default=None)):
    sql = "SELECT * FROM categories WHERE is_active = 1"
    params: list = []
    if scope:
        sql += " AND scope = ?"
        params.append(scope)
    sql += " ORDER BY sort_order ASC, id ASC"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        try:
            cur = db.execute(
                "INSERT INTO categories (name_ar, slug, scope, description) VALUES (?, ?, ?, ?)",
                (payload.name_ar.strip(), payload.slug.strip().lower(), payload.scope, payload.description.strip()),
            )
        except Exception as exc:
            raise HTTPException(status_code=409, detail="معرّف التصنيف (slug) مستخدم بالفعل") from exc
        log_audit(db, admin["id"], None, "CATEGORY_CREATED", "category", cur.lastrowid, payload.name_ar)
    return {"id": cur.lastrowid, "message": "تم إضافة التصنيف بنجاح"}


@router.get("/products")
def list_marketplace_products(
    category: str | None = Query(default=None),
    seller_org_id: int | None = Query(default=None),
    stock_status: str | None = Query(default=None),
    affiliate_only: bool = Query(default=False),
    min_price: float | None = Query(default=None),
    max_price: float | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
    paginated: bool = Query(default=False),
):
    from_where = """
        FROM catalog_items c
        JOIN organizations o ON o.id = c.org_id
        WHERE c.is_public = 1 AND o.is_active = 1
    """
    params: list = []
    if category:
        from_where += " AND c.category = ?"
        params.append(category)
    if seller_org_id:
        from_where += " AND c.org_id = ?"
        params.append(seller_org_id)
    if stock_status:
        from_where += " AND c.stock_status = ?"
        params.append(stock_status)
    if affiliate_only:
        from_where += " AND c.affiliate_enabled = 1"
    if min_price is not None:
        from_where += " AND c.reference_price >= ?"
        params.append(min_price)
    if max_price is not None:
        from_where += " AND c.reference_price <= ?"
        params.append(max_price)
    if q and q.strip():
        like = f"%{q.strip()}%"
        from_where += " AND (c.name LIKE ? OR c.sku LIKE ? OR c.description LIKE ? OR o.name LIKE ?)"
        params.extend([like, like, like, like])
    select_sql = """
        SELECT c.*, o.name AS supplier_name, o.org_type AS supplier_type,
               o.governorate AS supplier_governorate, o.verification_status AS supplier_verified,
               o.rating_avg AS supplier_rating
    """
    order_sql = " ORDER BY c.is_featured DESC, c.id DESC"
    lim, off = normalize_pagination(limit, offset, default_limit=50)
    with get_db() as db:
        if paginated:
            total = int(db.execute(f"SELECT COUNT(*) AS c {from_where}", params).fetchone()["c"])
            rows = db.execute(f"{select_sql} {from_where} {order_sql} LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
            return {"items": [dict(r) for r in rows], "total": total, "limit": lim, "offset": off}
        rows = db.execute(f"{select_sql} {from_where} {order_sql} LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
    return [dict(r) for r in rows]


@router.put("/products/{item_id}")
def update_marketplace_product(item_id: int, payload: ProductUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        item = db.execute("SELECT * FROM catalog_items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        if not is_admin_user(user):
            assert_org_role(user, item["org_id"], ("owner", "manager", "operator"))
        db.execute(
            """
            UPDATE catalog_items
            SET name = COALESCE(?, name),
                category = COALESCE(?, category),
                reference_price = COALESCE(?, reference_price),
                moq = COALESCE(?, moq),
                stock_status = COALESCE(?, stock_status),
                lead_time_days = COALESCE(?, lead_time_days),
                description = COALESCE(?, description),
                is_public = COALESCE(?, is_public),
                affiliate_enabled = COALESCE(?, affiliate_enabled),
                affiliate_commission_rate = COALESCE(?, affiliate_commission_rate),
                image_url = COALESCE(?, image_url)
            WHERE id = ?
            """,
            (
                payload.name,
                payload.category,
                payload.reference_price,
                payload.moq,
                payload.stock_status,
                payload.lead_time_days,
                payload.description,
                int(payload.is_public) if payload.is_public is not None else None,
                int(payload.affiliate_enabled) if payload.affiliate_enabled is not None else None,
                payload.affiliate_commission_rate,
                payload.image_url,
                item_id,
            ),
        )
        log_audit(db, user["id"], item["org_id"], "PRODUCT_UPDATED", "catalog_item", item_id)
    return {"message": "تم تحديث بيانات المنتج"}


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_commercial_order(payload: CommercialOrderCreate, user: dict = Depends(get_current_user)):
    buyer_org = user.get("active_org")
    if not buyer_org:
        raise HTTPException(status_code=400, detail="يجب اختيار أو إنشاء منشأة تجارية لإتمام طلب الشراء")
    buyer_org_id = buyer_org["org_id"]

    with get_db() as db:
        # Idempotency check prevents accidental duplicate orders
        if payload.idempotency_key:
            dup = db.execute(
                "SELECT id, order_number, total_amount, commercial_stage FROM orders WHERE idempotency_key = ?",
                (payload.idempotency_key.strip(),),
            ).fetchone()
            if dup:
                return dict(dup) | {"duplicate_prevented": True, "message": "تم منع تكرار الطلب وإرجاع الطلب المسجل مسبقاً"}

        seller = db.execute("SELECT id, name FROM organizations WHERE id = ? AND is_active = 1", (payload.seller_org_id,)).fetchone()
        if not seller:
            raise HTTPException(status_code=404, detail="المورد أو المصنع المحدد غير موجود")

        total_qty = sum(i.quantity for i in payload.items)
        subtotal = round(sum(i.quantity * i.unit_price for i in payload.items), 2)
        if subtotal <= 0:
            raise HTTPException(status_code=400, detail="إجمالي قيمة الطلب يجب أن يكون أكبر من صفر")

        avg_unit_price = round(subtotal / total_qty, 2)
        unit_label = payload.items[0].unit
        fee_rate = settings.PLATFORM_FEE_RATE
        fee_amount = round(subtotal * fee_rate, 2)

        # Optional affiliate attribution (commission stays pending_collection until verified collection!)
        aff_row = None
        aff_comm_amount = 0.0
        clean_aff_code = (payload.affiliate_code or "").strip().upper()
        if clean_aff_code:
            aff_row = db.execute(
                "SELECT * FROM affiliate_accounts WHERE UPPER(referral_code) = ? AND status = 'active'",
                (clean_aff_code,),
            ).fetchone()
            if aff_row and aff_row["user_id"] != user["id"]:
                aff_comm_amount = round(subtotal * float(aff_row["commission_rate"]), 2)
            else:
                aff_row = None

        estimated_profit = round(max(0.0, fee_amount - 0.0), 2) if payload.estimated_cost <= 0 else round(subtotal - payload.estimated_cost, 2)
        order_number = _gen_code("ORD")

        cur = db.execute(
            """
            INSERT INTO orders (
                order_number, buyer_org_id, seller_org_id, title, category,
                quantity, unit, unit_price, subtotal_amount,
                platform_fee_rate, platform_fee_amount, total_amount,
                delivery_governorate, delivery_address, status, commercial_stage,
                payment_status, affiliate_code, affiliate_commission_amount,
                estimated_cost, estimated_profit, source_type, notes,
                idempotency_key, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'created', 'new', 'unpaid', ?, ?, ?, ?, 'marketplace', ?, ?, ?)
            """,
            (
                order_number,
                buyer_org_id,
                payload.seller_org_id,
                payload.title.strip(),
                payload.category.strip(),
                total_qty,
                unit_label,
                avg_unit_price,
                subtotal,
                fee_rate,
                fee_amount,
                subtotal,
                payload.delivery_governorate.strip(),
                payload.delivery_address.strip(),
                clean_aff_code if aff_row else "",
                aff_comm_amount,
                payload.estimated_cost,
                estimated_profit,
                payload.notes.strip(),
                payload.idempotency_key.strip() if payload.idempotency_key else None,
                user["id"],
            ),
        )
        order_id = cur.lastrowid

        for it in payload.items:
            line_total = round(it.quantity * it.unit_price, 2)
            db.execute(
                """
                INSERT INTO order_items (order_id, catalog_item_id, item_name, sku, unit, quantity, unit_price, line_total, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (order_id, it.catalog_item_id, it.item_name.strip(), it.sku.strip(), it.unit.strip(), it.quantity, it.unit_price, line_total, it.notes.strip()),
            )

        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'COMMERCIAL_ORDER_CREATED', ?, ?, ?)
            """,
            (order_id, f"إنشاء طلب شراء تجاري جديد ({order_number}) بقيمة {subtotal:,.2f} ج.م", user["id"], buyer_org_id),
        )

        # Reference financial ledger record
        rec_num = _gen_code("FIN")
        inv_ref = _gen_code("INV")
        direct_cost = float(payload.estimated_cost or 0)
        op_margin = round(subtotal - direct_cost, 2) if direct_cost > 0 else fee_amount
        db.execute(
            """
            INSERT INTO financial_records (
                record_number, order_id, buyer_org_id, seller_org_id,
                invoice_reference, gross_amount, platform_fee_amount,
                net_seller_reference, direct_cost, operational_margin, net_result,
                payment_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_direct')
            """,
            (
                rec_num, order_id, buyer_org_id, payload.seller_org_id,
                inv_ref, subtotal, fee_amount, round(subtotal - fee_amount, 2),
                direct_cost, op_margin, round(op_margin - aff_comm_amount, 2),
            ),
        )

        if aff_row:
            db.execute(
                """
                INSERT INTO referrals (affiliate_id, referred_user_id, referred_org_id, order_id, referral_code, lead_name, status)
                VALUES (?, ?, ?, ?, ?, ?, 'converted')
                """,
                (aff_row["id"], user["id"], buyer_org_id, order_id, aff_row["referral_code"], buyer_org["org_name"]),
            )
            comm_num = _gen_code("COM")
            db.execute(
                """
                INSERT INTO commissions (
                    commission_number, affiliate_id, order_id, order_amount,
                    commission_rate, commission_amount, status, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, 'pending_collection', 'بانتظار إتمام الطلب والتحصيل الفعلي قبل الاستحقاق')
                """,
                (comm_num, aff_row["id"], order_id, subtotal, aff_row["commission_rate"], aff_comm_amount),
            )

        notify_org_members(
            db,
            payload.seller_org_id,
            "order",
            f"طلب شراء تجاري جديد ({order_number})",
            f"من {buyer_org['org_name']} — القيمة: {subtotal:,.2f} ج.م",
            link_target=f"#orders/{order_id}",
        )
        log_audit(db, user["id"], buyer_org_id, "COMMERCIAL_ORDER_CREATED", "order", order_id, order_number)

    return {
        "id": order_id,
        "order_number": order_number,
        "total_amount": subtotal,
        "platform_fee_amount": fee_amount,
        "affiliate_commission_amount": aff_comm_amount,
        "commercial_stage": "new",
        "message": "تم إنشاء طلب الشراء التجاري بنجاح",
    }


@router.get("/orders/{order_id}/items")
def get_order_items(order_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        order = db.execute("SELECT buyer_org_id, seller_org_id, carrier_org_id FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        if not is_admin_user(user) and user.get("active_org_id") not in (order["buyer_org_id"], order["seller_org_id"], order["carrier_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بالوصول إلى بنود هذا الطلب")
        items = db.execute("SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC", (order_id,)).fetchall()
    return [dict(i) for i in items]


@router.put("/orders/{order_id}/stage")
def update_order_commercial_stage(order_id: int, payload: CommercialStageUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        is_party = user.get("active_org_id") in (order["buyer_org_id"], order["seller_org_id"])
        if not is_admin_user(user) and not is_party:
            raise HTTPException(status_code=403, detail="غير مصرح لك بتغيير حالة هذا الطلب")
        # Only admin can mark final collected / completed override or reopen cancelled
        if payload.commercial_stage in ("collected", "completed") and not is_admin_user(user) and user.get("active_org_id") != order["buyer_org_id"]:
            raise HTTPException(status_code=403, detail="تسجيل التحصيل أو الإغلاق النهائي يتطلب الإدارة أو المشتري")

        legacy_status = STAGE_TO_LEGACY_STATUS[payload.commercial_stage]
        db.execute(
            "UPDATE orders SET commercial_stage = ?, status = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.commercial_stage, legacy_status, order_id),
        )
        old_stage = order["commercial_stage"] if "commercial_stage" in order.keys() else order["status"]
        desc = payload.note.strip() or f"انتقال حالة الطلب من ({old_stage}) إلى ({payload.commercial_stage})"
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (order_id, f"STAGE_{payload.commercial_stage.upper()}", desc, user["id"], user.get("active_org_id")),
        )
        # Cancel pending affiliate commission if order is cancelled
        if payload.commercial_stage == "cancelled":
            db.execute(
                "UPDATE commissions SET status = 'cancelled', notes = 'أُلغيت العمولة لإلغاء الطلب' WHERE order_id = ? AND status IN ('pending_collection', 'eligible')",
                (order_id,),
            )
        # If moved to completed and payment already collected, make sure commission is eligible
        if payload.commercial_stage == "completed" and (order["collected_amount"] or 0) >= order["total_amount"]:
            db.execute(
                "UPDATE commissions SET status = 'eligible', notes = 'مؤهلة للمراجعة بعد إتمام الطلب والتحصيل' WHERE order_id = ? AND status = 'pending_collection'",
                (order_id,),
            )
        log_audit(db, user["id"], user.get("active_org_id"), "ORDER_STAGE_CHANGED", "order", order_id, f"{old_stage}->{payload.commercial_stage}")
    return {"commercial_stage": payload.commercial_stage, "status": legacy_status, "message": "تم تحديث مرحلة الطلب وتوثيقها"}


@router.post("/orders/{order_id}/collect")
def record_order_collection(order_id: int, payload: CollectionRecordRequest, user: dict = Depends(require_admin)):
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        new_collected = round(float(order["collected_amount"] or 0) + float(payload.collected_amount), 2)
        is_fully_collected = new_collected >= float(order["total_amount"])
        new_pay_status = "collected" if is_fully_collected else "partial"
        new_stage = "completed" if (payload.mark_completed and is_fully_collected) else ("collected" if is_fully_collected else (order["commercial_stage"] or "delivered"))
        legacy_status = STAGE_TO_LEGACY_STATUS.get(new_stage, order["status"])

        db.execute(
            """
            UPDATE orders
            SET collected_amount = ?, payment_status = ?, commercial_stage = ?, status = ?,
                collected_at = CASE WHEN ? = 1 THEN datetime('now') ELSE collected_at END,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (new_collected, new_pay_status, new_stage, legacy_status, 1 if is_fully_collected else 0, order_id),
        )
        db.execute(
            """
            UPDATE financial_records
            SET payment_status = ?, payment_method_note = ?,
                settled_at = CASE WHEN ? = 1 THEN datetime('now') ELSE settled_at END
            WHERE order_id = ?
            """,
            ("fee_settled" if is_fully_collected else "paid_direct", payload.payment_method_note, 1 if is_fully_collected else 0, order_id),
        )
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id)
            VALUES (?, 'COLLECTION_RECORDED', ?, ?)
            """,
            (order_id, f"تسجيل تحصيل مبلغ {payload.collected_amount:,.2f} ج.م (إجمالي المحصل: {new_collected:,.2f} ج.م) — {payload.payment_method_note}", user["id"]),
        )
        # STRICT POLICY: Only unlock affiliate commission once order is fully collected!
        if is_fully_collected:
            db.execute(
                """
                UPDATE commissions
                SET status = 'eligible', notes = 'تم التحقق من التحصيل الكامل — جاهزة لاعتماد الصرف'
                WHERE order_id = ? AND status = 'pending_collection'
                """,
                (order_id,),
            )
        log_audit(db, user["id"], None, "ORDER_COLLECTION_RECORDED", "order", order_id, f"+{payload.collected_amount} total={new_collected}")
    return {
        "collected_amount": new_collected,
        "payment_status": new_pay_status,
        "commercial_stage": new_stage,
        "message": "تم تسجيل عملية التحصيل بنجاح" + (" وأصبحت العمولة مستحقة للمراجعة" if is_fully_collected else ""),
    }
