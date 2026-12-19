import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from app.database import get_db
from app.models import (
    DisputeCreate,
    OrderReviewCreate,
    OrderStatusUpdate,
    ShipmentAssign,
    ShipmentUpdate,
)
from app.security import assert_org_role, require_active_org
from app.services.audit import log_audit, notify_org_members
from app.services.common import LEGACY_STATUS_TO_STAGE

router = APIRouter(prefix="/api/orders", tags=["Orders & Logistics"])


def _assert_order_party(user: dict, order: dict) -> None:
    if user["platform_role"] == "admin":
        return
    org_id = user["active_org"]["org_id"]
    if org_id not in (order["buyer_org_id"], order["seller_org_id"], order["carrier_org_id"]):
        raise HTTPException(status_code=403, detail="غير مصرح لك بالوصول إلى هذا الطلب (RLS)")


@router.get("")
def list_orders(user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        if user["platform_role"] == "admin":
            rows = db.execute(
                """
                SELECT o.*, b.name AS buyer_name, s.name AS seller_name, c.name AS carrier_name
                FROM orders o
                JOIN organizations b ON b.id = o.buyer_org_id
                JOIN organizations s ON s.id = o.seller_org_id
                LEFT JOIN organizations c ON c.id = o.carrier_org_id
                ORDER BY o.id DESC
                """
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT o.*, b.name AS buyer_name, s.name AS seller_name, c.name AS carrier_name
                FROM orders o
                JOIN organizations b ON b.id = o.buyer_org_id
                JOIN organizations s ON s.id = o.seller_org_id
                LEFT JOIN organizations c ON c.id = o.carrier_org_id
                WHERE o.buyer_org_id = ? OR o.seller_org_id = ? OR o.carrier_org_id = ?
                ORDER BY o.id DESC
                """,
                (org_id, org_id, org_id),
            ).fetchall()
    return [dict(r) for r in rows]


@router.get("/{order_id}")
def get_order_detail(order_id: int, user: dict = Depends(require_active_org)):
    with get_db() as db:
        order = db.execute(
            """
            SELECT o.*, b.name AS buyer_name, s.name AS seller_name, c.name AS carrier_name
            FROM orders o
            JOIN organizations b ON b.id = o.buyer_org_id
            JOIN organizations s ON s.id = o.seller_org_id
            LEFT JOIN organizations c ON c.id = o.carrier_org_id
            WHERE o.id = ?
            """,
            (order_id,),
        ).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        _assert_order_party(user, dict(order))

        events = db.execute(
            "SELECT * FROM order_events WHERE order_id = ? ORDER BY id ASC", (order_id,)
        ).fetchall()
        shipment = db.execute("SELECT * FROM shipments WHERE order_id = ?", (order_id,)).fetchone()
        reviews = db.execute(
            """
            SELECT r.*, o.name AS reviewer_name
            FROM order_reviews r
            JOIN organizations o ON o.id = r.reviewer_org_id
            WHERE r.order_id = ?
            """,
            (order_id,),
        ).fetchall()
        disputes = db.execute("SELECT * FROM disputes WHERE order_id = ?", (order_id,)).fetchall()
        finance = db.execute("SELECT * FROM financial_records WHERE order_id = ?", (order_id,)).fetchone()

    return {
        "order": dict(order),
        "events": [dict(e) for e in events],
        "shipment": dict(shipment) if shipment else None,
        "reviews": [dict(r) for r in reviews],
        "disputes": [dict(d) for d in disputes],
        "financial_record": dict(finance) if finance else None,
    }


@router.post("/{order_id}/status")
def update_order_status(order_id: int, payload: OrderStatusUpdate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        _assert_order_party(user, dict(order))

        mapped_stage = LEGACY_STATUS_TO_STAGE.get(payload.status, "new")
        db.execute(
            "UPDATE orders SET status = ?, commercial_stage = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.status, mapped_stage, order_id),
        )
        desc = payload.note.strip() or f"تم تحديث حالة الطلب إلى ({payload.status})"
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (order_id, f"STATUS_{payload.status.upper()}", desc, user["id"], org_id),
        )

        other_org = order["seller_org_id"] if org_id == order["buyer_org_id"] else order["buyer_org_id"]
        notify_org_members(
            db,
            other_org,
            "order",
            f"تحديث الطلب {order['order_number']}",
            desc,
            link_target=f"#orders/{order_id}",
        )
        log_audit(db, user["id"], org_id, "ORDER_STATUS_UPDATED", "order", order_id, payload.status)
    return {"status": payload.status, "message": "تم تحديث حالة الطلب"}


@router.post("/{order_id}/shipment")
def assign_shipment(order_id: int, payload: ShipmentAssign, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        if org_id not in (order["seller_org_id"], order["buyer_org_id"]) and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="غير مصرح لك بتعيين شركة الشحن")

        carrier = db.execute(
            "SELECT id, name FROM organizations WHERE id = ? AND org_type = 'carrier'",
            (payload.carrier_org_id,),
        ).fetchone()
        if not carrier:
            raise HTTPException(status_code=404, detail="شركة الشحن المحددة غير موجودة")

        tracking_number = f"TRK-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(3).upper()}"
        existing = db.execute("SELECT id FROM shipments WHERE order_id = ?", (order_id,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="تم تسجيل شحنة لهذا الطلب مسبقاً")

        db.execute(
            """
            INSERT INTO shipments (
                order_id, carrier_org_id, tracking_number, driver_name,
                driver_phone, pickup_governorate, destination_governorate,
                status, estimated_delivery
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'assigned', ?)
            """,
            (
                order_id,
                payload.carrier_org_id,
                tracking_number,
                payload.driver_name,
                payload.driver_phone,
                payload.pickup_governorate,
                order["delivery_governorate"],
                payload.estimated_delivery,
            ),
        )
        db.execute(
            "UPDATE orders SET carrier_org_id = ?, status = 'shipped', updated_at = datetime('now') WHERE id = ?",
            (payload.carrier_org_id, order_id),
        )
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'SHIPMENT_ASSIGNED', ?, ?, ?)
            """,
            (
                order_id,
                f"تم إسناد الشحن إلى {carrier['name']} برقم تتبع {tracking_number}",
                user["id"],
                org_id,
            ),
        )
        notify_org_members(
            db,
            payload.carrier_org_id,
            "order",
            f"شحنة جديدة مسندة ({tracking_number})",
            f"شحنة للطلب {order['order_number']} متجهة إلى {order['delivery_governorate']}",
        )
        notify_org_members(
            db,
            order["buyer_org_id"],
            "order",
            f"تم شحن الطلب {order['order_number']}",
            f"رقم التتبع: {tracking_number} عبر {carrier['name']}",
        )
        log_audit(db, user["id"], org_id, "SHIPMENT_ASSIGNED", "order", order_id, tracking_number)
    return {"tracking_number": tracking_number, "message": "تم تسجيل الشحنة وإشعار المشتري وشركة الشحن"}


@router.put("/{order_id}/shipment")
def update_shipment_status(order_id: int, payload: ShipmentUpdate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        shipment = db.execute("SELECT * FROM shipments WHERE order_id = ?", (order_id,)).fetchone()
        if not shipment:
            raise HTTPException(status_code=404, detail="لا توجد شحنة مسجلة لهذا الطلب")
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if org_id not in (shipment["carrier_org_id"], order["buyer_org_id"], order["seller_org_id"]) and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="غير مصرح لك بتحديث حالة الشحنة")

        delivered_at_sql = "datetime('now')" if payload.status == "delivered" else "delivered_at"
        db.execute(
            f"""
            UPDATE shipments
            SET status = ?, delivery_notes = ?, delivered_at = {delivered_at_sql}, updated_at = datetime('now')
            WHERE order_id = ?
            """,
            (payload.status, payload.delivery_notes, order_id),
        )
        if payload.status == "delivered":
            db.execute("UPDATE orders SET status = 'delivered', updated_at = datetime('now') WHERE id = ?", (order_id,))

        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                order_id,
                f"SHIPMENT_{payload.status.upper()}",
                f"تحديث الشحنة {shipment['tracking_number']}: {payload.status}"
                + (f" - {payload.delivery_notes}" if payload.delivery_notes else ""),
                user["id"],
                org_id,
            ),
        )
        notify_org_members(
            db,
            order["buyer_org_id"],
            "order",
            f"تحديث شحنة {order['order_number']}",
            f"حالة الشحنة الآن: {payload.status}",
        )
        log_audit(db, user["id"], org_id, "SHIPMENT_UPDATED", "order", order_id, payload.status)
    return {"status": payload.status, "message": "تم تحديث حالة الشحنة"}


@router.post("/{order_id}/confirm-delivery")
def confirm_delivery(order_id: int, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        if order["buyer_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="تأكيد الاستلام متاح فقط للمشتري")

        db.execute("UPDATE orders SET status = 'completed', updated_at = datetime('now') WHERE id = ?", (order_id,))
        db.execute(
            "UPDATE shipments SET status = 'delivered', delivered_at = COALESCE(delivered_at, datetime('now')) WHERE order_id = ?",
            (order_id,),
        )
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'DELIVERY_CONFIRMED', 'أكد المشتري استلام الشحنة وإغلاق العملية بنجاح', ?, ?)
            """,
            (order_id, user["id"], org_id),
        )
        notify_org_members(
            db,
            order["seller_org_id"],
            "order",
            f"تم تأكيد استلام الطلب {order['order_number']}",
            "أكد المشتري الاستلام وإتمام الصفقة بنجاح",
        )
        log_audit(db, user["id"], org_id, "DELIVERY_CONFIRMED", "order", order_id)
    return {"status": "completed", "message": "تم تأكيد الاستلام وإتمام الطلب بنجاح"}


@router.post("/{order_id}/reviews", status_code=status.HTTP_201_CREATED)
def submit_review(order_id: int, payload: OrderReviewCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        if org_id not in (order["buyer_org_id"], order["seller_org_id"]):
            raise HTTPException(status_code=403, detail="فقط أطراف الطلب يمكنهم التقييم")
        if order["status"] not in ("delivered", "completed"):
            raise HTTPException(status_code=400, detail="يمكن التقييم بعد تسليم الطلب فقط")

        reviewed_org_id = order["seller_org_id"] if org_id == order["buyer_org_id"] else order["buyer_org_id"]
        existing = db.execute(
            "SELECT id FROM order_reviews WHERE order_id = ? AND reviewer_org_id = ?",
            (order_id, org_id),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="تم تسجيل تقييمك لهذا الطلب مسبقاً")

        db.execute(
            """
            INSERT INTO order_reviews (order_id, reviewer_org_id, reviewed_org_id, reviewer_user_id, rating, quality_rating, timeliness_rating, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                org_id,
                reviewed_org_id,
                user["id"],
                payload.rating,
                payload.quality_rating or payload.rating,
                payload.timeliness_rating or payload.rating,
                payload.comment,
            ),
        )
        agg = db.execute(
            "SELECT AVG(rating) AS avg_r, COUNT(*) AS cnt FROM order_reviews WHERE reviewed_org_id = ?",
            (reviewed_org_id,),
        ).fetchone()
        db.execute(
            "UPDATE organizations SET rating_avg = ?, rating_count = ? WHERE id = ?",
            (round(agg["avg_r"], 2), agg["cnt"], reviewed_org_id),
        )
        log_audit(db, user["id"], org_id, "ORDER_REVIEWED", "order", order_id, f"rating={payload.rating}")
    return {"message": "تم إضافة التقييم وتحديث تقييم المنشأة"}


@router.post("/{order_id}/disputes", status_code=status.HTTP_201_CREATED)
def open_dispute(order_id: int, payload: DisputeCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        _assert_order_party(user, dict(order))
        dispute_number = f"DSP-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"
        cur = db.execute(
            """
            INSERT INTO disputes (dispute_number, order_id, opened_by_org_id, opened_by_user_id, reason, description)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (dispute_number, order_id, org_id, user["id"], payload.reason, payload.description),
        )
        db.execute("UPDATE orders SET status = 'disputed', updated_at = datetime('now') WHERE id = ?", (order_id,))
        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'DISPUTE_OPENED', ?, ?, ?)
            """,
            (order_id, f"تم فتح نزاع ({dispute_number}): {payload.reason}", user["id"], org_id),
        )
        log_audit(db, user["id"], org_id, "DISPUTE_OPENED", "dispute", cur.lastrowid, dispute_number)
    return {"id": cur.lastrowid, "dispute_number": dispute_number, "message": "تم فتح النزاع وإحالته للإدارة"}
