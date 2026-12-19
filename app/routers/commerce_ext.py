"""COMMAND 04 — Extended Marketplace & Commerce Router.

Mounted under /api/marketplace to provide a unified API surface for:
- Product details & soft-delete (archive)
- Server-persisted shopping cart (per user) with MOQ validation & real checkout
- Delivery record confirmation
- Documented order cancellation & rejection workflows with notifications & audit logs
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from app.config import settings
from app.database import get_db
from app.security import assert_org_role, get_current_user, is_admin_user
from app.services.audit import log_audit, notify_org_members
from app.services.common import STAGE_TO_LEGACY_STATUS, gen_code

router = APIRouter(prefix="/api/marketplace", tags=["Marketplace Cart & Order Controls"])


class CartItemUpsert(BaseModel):
    catalog_item_id: int
    quantity: float = Field(..., gt=0)
    notes: str = Field(default="", max_length=500)


class CartCheckoutRequest(BaseModel):
    delivery_governorate: str = Field(default="القاهرة", max_length=60)
    delivery_address: str = Field(default="", max_length=250)
    affiliate_code: Optional[str] = Field(default=None, max_length=40)
    notes: str = Field(default="", max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class OrderReasonRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=1000)


class DeliveryRecordRequest(BaseModel):
    received_by_name: str = Field(default="", max_length=120)
    delivery_record_notes: str = Field(default="تم التسليم والتحقق من الكميات", max_length=1000)


@router.get("/products/{item_id}")
def get_product_detail(item_id: int):
    with get_db() as db:
        row = db.execute(
            """
            SELECT c.*, o.name AS supplier_name, o.org_type AS supplier_type,
                   o.governorate AS supplier_governorate, o.city AS supplier_city,
                   o.verification_status AS supplier_verified, o.rating_avg AS supplier_rating,
                   o.rating_count AS supplier_rating_count, o.phone AS supplier_phone,
                   o.email AS supplier_email
            FROM catalog_items c
            JOIN organizations o ON o.id = c.org_id
            WHERE c.id = ? AND c.is_public = 1 AND o.is_active = 1
            """,
            (item_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="المنتج غير موجود أو غير متاح للعرض")
    return dict(row)


@router.delete("/products/{item_id}")
def archive_product(item_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        item = db.execute("SELECT * FROM catalog_items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        if not is_admin_user(user):
            assert_org_role(user, item["org_id"], ("owner", "manager"))
        db.execute(
            "UPDATE catalog_items SET is_public = 0, stock_status = 'out_of_stock' WHERE id = ?",
            (item_id,),
        )
        log_audit(db, user["id"], item["org_id"], "PRODUCT_ARCHIVED", "catalog_item", item_id, item["sku"])
    return {"message": "تم أرشفة المنتج وإخفاؤه من السوق بنجاح"}


# --- Server-Persisted Shopping Cart ---
@router.get("/cart")
def get_my_cart(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT ci.id AS cart_item_id, ci.catalog_item_id, ci.quantity, ci.notes,
                   c.sku, c.name, c.category, c.unit, c.moq, c.reference_price,
                   c.stock_status, c.lead_time_days, c.is_public,
                   o.id AS supplier_org_id, o.name AS supplier_name, o.verification_status AS supplier_verified
            FROM cart_items ci
            JOIN catalog_items c ON c.id = ci.catalog_item_id
            JOIN organizations o ON o.id = c.org_id
            WHERE ci.user_id = ?
            ORDER BY o.id ASC, ci.id DESC
            """,
            (user["id"],),
        ).fetchall()

    items = []
    grand_total = 0.0
    moq_warnings = []
    for r in rows:
        d = dict(r)
        line_total = round(float(d["quantity"]) * float(d["reference_price"]), 2)
        d["line_total"] = line_total
        d["meets_moq"] = float(d["quantity"]) >= float(d["moq"])
        d["available"] = bool(d["is_public"]) and d["stock_status"] != "out_of_stock"
        if not d["meets_moq"]:
            moq_warnings.append(f"{d['name']}: الكمية ({d['quantity']}) أقل من MOQ ({d['moq']})")
        grand_total += line_total
        items.append(d)

    return {
        "items": items,
        "count": len(items),
        "grand_total": round(grand_total, 2),
        "moq_warnings": moq_warnings,
        "currency": settings.CURRENCY,
    }


@router.post("/cart/items", status_code=status.HTTP_201_CREATED)
def upsert_cart_item(payload: CartItemUpsert, user: dict = Depends(get_current_user)):
    with get_db() as db:
        prod = db.execute(
            """
            SELECT c.*, o.is_active AS org_active
            FROM catalog_items c
            JOIN organizations o ON o.id = c.org_id
            WHERE c.id = ? AND c.is_public = 1 AND o.is_active = 1
            """,
            (payload.catalog_item_id,),
        ).fetchone()
        if not prod:
            raise HTTPException(status_code=404, detail="المنتج غير موجود أو غير متاح")
        if prod["stock_status"] == "out_of_stock":
            raise HTTPException(status_code=400, detail="هذا المنتج غير متوفر حالياً")

        existing = db.execute(
            "SELECT id FROM cart_items WHERE user_id = ? AND catalog_item_id = ?",
            (user["id"], payload.catalog_item_id),
        ).fetchone()
        if existing:
            db.execute(
                "UPDATE cart_items SET quantity = ?, notes = ?, updated_at = datetime('now') WHERE id = ?",
                (payload.quantity, payload.notes.strip(), existing["id"]),
            )
            cart_item_id = existing["id"]
        else:
            cur = db.execute(
                "INSERT INTO cart_items (user_id, catalog_item_id, quantity, notes) VALUES (?, ?, ?, ?)",
                (user["id"], payload.catalog_item_id, payload.quantity, payload.notes.strip()),
            )
            cart_item_id = cur.lastrowid

    return {
        "cart_item_id": cart_item_id,
        "meets_moq": payload.quantity >= float(prod["moq"]),
        "moq": float(prod["moq"]),
        "message": "تم تحديث سلة المشتريات بنجاح",
    }


@router.delete("/cart/items/{cart_item_id}")
def remove_cart_item(cart_item_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT id, user_id FROM cart_items WHERE id = ?", (cart_item_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="العنصر غير موجود في سلتك")
        db.execute("DELETE FROM cart_items WHERE id = ?", (cart_item_id,))
    return {"message": "تم حذف المنتج من السلة"}


@router.post("/cart/checkout", status_code=status.HTTP_201_CREATED)
def checkout_cart(payload: CartCheckoutRequest, user: dict = Depends(get_current_user)):
    buyer_org = user.get("active_org")
    if not buyer_org:
        raise HTTPException(status_code=400, detail="يجب تسجيل أو اختيار منشأة تجارية لإتمام الطلب")
    buyer_org_id = buyer_org["org_id"]

    with get_db() as db:
        rows = db.execute(
            """
            SELECT ci.id AS cart_item_id, ci.catalog_item_id, ci.quantity, ci.notes,
                   c.sku, c.name, c.category, c.unit, c.moq, c.reference_price,
                   c.stock_status, c.is_public, c.org_id AS seller_org_id,
                   o.name AS seller_name
            FROM cart_items ci
            JOIN catalog_items c ON c.id = ci.catalog_item_id
            JOIN organizations o ON o.id = c.org_id
            WHERE ci.user_id = ?
            ORDER BY c.org_id ASC, ci.id ASC
            """,
            (user["id"],),
        ).fetchall()

        if not rows:
            raise HTTPException(status_code=400, detail="سلة المشتريات فارغة — لا يمكن إنشاء طلب")

        # Validate MOQ, availability, and positive price for every item before creating any order
        grouped: dict[int, list[dict]] = {}
        for r in rows:
            d = dict(r)
            if not d["is_public"] or d["stock_status"] == "out_of_stock":
                raise HTTPException(status_code=400, detail=f"المنتج ({d['name']}) غير متوفر حالياً")
            if float(d["reference_price"]) <= 0:
                raise HTTPException(status_code=400, detail=f"المنتج ({d['name']}) لا يملك سعراً مرجعياً صالحاً")
            if float(d["quantity"]) < float(d["moq"]):
                raise HTTPException(
                    status_code=400,
                    detail=f"كمية ({d['name']}) أقل من الحد الأدنى للطلب (MOQ = {d['moq']} {d['unit']})",
                )
            grouped.setdefault(d["seller_org_id"], []).append(d)

        # Optional affiliate validation
        aff_row = None
        clean_aff = (payload.affiliate_code or "").strip().upper()
        if clean_aff:
            aff_row = db.execute(
                "SELECT * FROM affiliate_accounts WHERE UPPER(referral_code) = ? AND status = 'active'",
                (clean_aff,),
            ).fetchone()
            if aff_row and aff_row["user_id"] == user["id"]:
                aff_row = None

        created_orders = []
        fee_rate = settings.PLATFORM_FEE_RATE
        for idx, (seller_org_id, seller_items) in enumerate(grouped.items()):
            idem_key = f"{payload.idempotency_key.strip()}-{seller_org_id}" if payload.idempotency_key else None
            if idem_key:
                dup = db.execute("SELECT id, order_number, total_amount FROM orders WHERE idempotency_key = ?", (idem_key,)).fetchone()
                if dup:
                    created_orders.append(dict(dup) | {"duplicate_prevented": True})
                    continue

            total_qty = sum(float(i["quantity"]) for i in seller_items)
            subtotal = round(sum(float(i["quantity"]) * float(i["reference_price"]) for i in seller_items), 2)
            avg_unit_price = round(subtotal / total_qty, 2)
            fee_amount = round(subtotal * fee_rate, 2)
            aff_comm = round(subtotal * float(aff_row["commission_rate"]), 2) if aff_row else 0.0
            order_number = gen_code("ORD")
            title = f"طلب سلة مشتريات ({len(seller_items)} صنف) — {seller_items[0]['seller_name']}"

            ord_cur = db.execute(
                """
                INSERT INTO orders (
                    order_number, buyer_org_id, seller_org_id, title, category,
                    quantity, unit, unit_price, subtotal_amount,
                    platform_fee_rate, platform_fee_amount, total_amount,
                    delivery_governorate, delivery_address, status, commercial_stage,
                    payment_status, affiliate_code, affiliate_commission_amount,
                    source_type, notes, idempotency_key, created_by
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'created', 'new', 'unpaid', ?, ?, 'marketplace_cart', ?, ?, ?)
                """,
                (
                    order_number, buyer_org_id, seller_org_id, title, seller_items[0]["category"],
                    total_qty, seller_items[0]["unit"], avg_unit_price, subtotal,
                    fee_rate, fee_amount, subtotal,
                    payload.delivery_governorate.strip(), payload.delivery_address.strip(),
                    clean_aff if aff_row else "", aff_comm,
                    payload.notes.strip(), idem_key, user["id"],
                ),
            )
            order_id = ord_cur.lastrowid

            for it in seller_items:
                line_total = round(float(it["quantity"]) * float(it["reference_price"]), 2)
                db.execute(
                    """
                    INSERT INTO order_items (order_id, catalog_item_id, item_name, sku, unit, quantity, unit_price, line_total, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (order_id, it["catalog_item_id"], it["name"], it["sku"], it["unit"], it["quantity"], it["reference_price"], line_total, it["notes"]),
                )

            db.execute(
                """
                INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
                VALUES (?, 'CART_CHECKOUT_CREATED', ?, ?, ?)
                """,
                (order_id, f"تم إنشاء الطلب {order_number} من سلة المشتريات بقيمة {subtotal:,.2f} ج.م", user["id"], buyer_org_id),
            )

            db.execute(
                """
                INSERT INTO financial_records (
                    record_number, order_id, buyer_org_id, seller_org_id,
                    invoice_reference, gross_amount, platform_fee_amount,
                    net_seller_reference, direct_cost, operational_margin, net_result, payment_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 'pending_direct')
                """,
                (
                    gen_code("FIN"), order_id, buyer_org_id, seller_org_id,
                    gen_code("INV"), subtotal, fee_amount, round(subtotal - fee_amount, 2),
                    fee_amount, round(fee_amount - aff_comm, 2),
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
                db.execute(
                    """
                    INSERT INTO commissions (
                        commission_number, affiliate_id, order_id, order_amount,
                        commission_rate, commission_amount, status, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'pending_collection', 'بانتظار إتمام الطلب والتحصيل الكامل')
                    """,
                    (gen_code("COM"), aff_row["id"], order_id, subtotal, aff_row["commission_rate"], aff_comm),
                )

            notify_org_members(
                db, seller_org_id, "order",
                f"طلب شراء جديد ({order_number})",
                f"من {buyer_org['org_name']} — القيمة: {subtotal:,.2f} ج.م ({len(seller_items)} صنف)",
                link_target=f"#orders/{order_id}",
            )
            log_audit(db, user["id"], buyer_org_id, "CART_CHECKOUT_ORDER", "order", order_id, order_number)
            created_orders.append({"id": order_id, "order_number": order_number, "seller_org_id": seller_org_id, "total_amount": subtotal})

        # Clear cart ONLY after all real orders succeeded in the same transaction
        db.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))

    return {
        "orders": created_orders,
        "orders_count": len(created_orders),
        "message": f"تم إنشاء {len(created_orders)} طلب شراء حقيقي وتفريغ السلة بنجاح",
    }


# --- Delivery Record, Cancellation & Rejection Workflows ---
@router.post("/orders/{order_id}/deliver")
def record_order_delivery(order_id: int, payload: DeliveryRecordRequest, user: dict = Depends(get_current_user)):
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        is_allowed = is_admin_user(user) or user.get("active_org_id") in (order["seller_org_id"], order["buyer_org_id"], order["carrier_org_id"])
        if not is_allowed:
            raise HTTPException(status_code=403, detail="غير مصرح لك بتسجيل تسليم هذا الطلب")
        if order["commercial_stage"] in ("cancelled", "rejected"):
            raise HTTPException(status_code=400, detail="لا يمكن تسجيل تسليم لطلب ملغي أو مرفوض")

        db.execute(
            """
            UPDATE orders
            SET commercial_stage = 'delivered', status = 'delivered',
                received_by_name = ?, delivery_record_notes = ?,
                delivered_at = datetime('now'), updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.received_by_name.strip(), payload.delivery_record_notes.strip(), order_id),
        )
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'DELIVERY_RECORDED', ?, ?, ?)
            """,
            (
                order_id,
                f"توثيق التسليم — المستلم: {payload.received_by_name or 'غير محدد'} | {payload.delivery_record_notes}",
                user["id"],
                user.get("active_org_id"),
            ),
        )
        notify_org_members(db, order["buyer_org_id"], "order", f"تم تسليم الطلب {order['order_number']}", payload.delivery_record_notes)
        log_audit(db, user["id"], user.get("active_org_id"), "ORDER_DELIVERY_RECORDED", "order", order_id, payload.received_by_name)
    return {"commercial_stage": "delivered", "status": "delivered", "message": "تم توثيق سجل التسليم بنجاح"}


@router.post("/orders/{order_id}/cancel")
def cancel_order_with_reason(order_id: int, payload: OrderReasonRequest, user: dict = Depends(get_current_user)):
    reason = payload.reason.strip()
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        is_buyer_or_admin = is_admin_user(user) or user.get("active_org_id") == order["buyer_org_id"]
        if not is_buyer_or_admin:
            raise HTTPException(status_code=403, detail="إلغاء الطلب متاح فقط للمشتري أو مدير النظام")
        if order["commercial_stage"] in ("delivered", "collected", "completed", "cancelled", "rejected"):
            raise HTTPException(status_code=400, detail=f"لا يمكن إلغاء طلب في حالة ({order['commercial_stage']})")

        db.execute(
            """
            UPDATE orders
            SET commercial_stage = 'cancelled', status = 'cancelled',
                cancel_reason = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (reason, order_id),
        )
        db.execute(
            "UPDATE commissions SET status = 'cancelled', notes = ? WHERE order_id = ? AND status IN ('pending_collection', 'eligible')",
            (f"أُلغيت العمولة لإلغاء الطلب: {reason[:120]}", order_id),
        )
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'ORDER_CANCELLED', ?, ?, ?)
            """,
            (order_id, f"تم إلغاء الطلب — السبب: {reason}", user["id"], user.get("active_org_id")),
        )
        notify_org_members(db, order["seller_org_id"], "order", f"إلغاء الطلب {order['order_number']}", f"السبب: {reason}")
        log_audit(db, user["id"], user.get("active_org_id"), "ORDER_CANCELLED", "order", order_id, reason[:200])
    return {"commercial_stage": "cancelled", "status": "cancelled", "cancel_reason": reason, "message": "تم إلغاء الطلب وتوثيق السبب"}


@router.post("/orders/{order_id}/reject")
def reject_order_with_reason(order_id: int, payload: OrderReasonRequest, user: dict = Depends(get_current_user)):
    reason = payload.reason.strip()
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        is_seller_or_admin = is_admin_user(user) or user.get("active_org_id") == order["seller_org_id"]
        if not is_seller_or_admin:
            raise HTTPException(status_code=403, detail="رفض الطلب متاح فقط للمورد/المصنع أو مدير النظام")
        if order["commercial_stage"] in ("shipped", "delivered", "collected", "completed", "cancelled", "rejected"):
            raise HTTPException(status_code=400, detail=f"لا يمكن رفض طلب في حالة ({order['commercial_stage']})")

        db.execute(
            """
            UPDATE orders
            SET commercial_stage = 'rejected', status = 'cancelled',
                reject_reason = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (reason, order_id),
        )
        db.execute(
            "UPDATE commissions SET status = 'cancelled', notes = ? WHERE order_id = ? AND status IN ('pending_collection', 'eligible')",
            (f"أُلغيت العمولة لرفض الطلب: {reason[:120]}", order_id),
        )
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'ORDER_REJECTED', ?, ?, ?)
            """,
            (order_id, f"تم رفض الطلب من المورد/الإدارة — السبب: {reason}", user["id"], user.get("active_org_id")),
        )
        notify_org_members(db, order["buyer_org_id"], "order", f"رفض الطلب {order['order_number']}", f"السبب: {reason}")
        log_audit(db, user["id"], user.get("active_org_id"), "ORDER_REJECTED", "order", order_id, reason[:200])
    return {"commercial_stage": "rejected", "status": "cancelled", "reject_reason": reason, "message": "تم رفض الطلب وتوثيق السبب"}
