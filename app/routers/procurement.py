import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.config import settings
from app.database import get_db
from app.models import PurchaseRequestCreate, QuotationCreate, RFQCreate
from app.security import assert_org_role, require_active_org
from app.services.audit import log_audit, notify_org_members
from app.services.matching import match_suppliers_for_rfq

router = APIRouter(prefix="/api/procurement", tags=["Procurement & RFQ"])


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


@router.get("/purchase-requests")
def list_purchase_requests(user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        if user["platform_role"] == "admin":
            rows = db.execute(
                """
                SELECT pr.*, o.name AS buyer_org_name
                FROM purchase_requests pr
                JOIN organizations o ON o.id = pr.buyer_org_id
                ORDER BY pr.id DESC
                """
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT pr.*, o.name AS buyer_org_name
                FROM purchase_requests pr
                JOIN organizations o ON o.id = pr.buyer_org_id
                WHERE pr.buyer_org_id = ?
                ORDER BY pr.id DESC
                """,
                (org_id,),
            ).fetchall()
    return [dict(r) for r in rows]


@router.post("/purchase-requests", status_code=status.HTTP_201_CREATED)
def create_purchase_request(payload: PurchaseRequestCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))
    pr_number = _gen_code("PR")
    pr_status = "rfq_published" if payload.publish_as_rfq else "open"

    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO purchase_requests (
                pr_number, buyer_org_id, created_by, title, category,
                specifications, quantity, unit, target_unit_price,
                governorate, required_by_date, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pr_number,
                org_id,
                user["id"],
                payload.title.strip(),
                payload.category.strip(),
                payload.specifications.strip(),
                payload.quantity,
                payload.unit,
                payload.target_unit_price,
                payload.governorate,
                payload.required_by_date,
                pr_status,
            ),
        )
        pr_id = cur.lastrowid
        rfq_id = None
        rfq_number = None

        if payload.publish_as_rfq:
            rfq_number = _gen_code("RFQ")
            deadline = payload.deadline_date or (
                datetime.now(timezone.utc) + timedelta(days=10)
            ).strftime("%Y-%m-%d")
            target_budget = (
                round(payload.target_unit_price * payload.quantity, 2)
                if payload.target_unit_price
                else None
            )
            rfq_cur = db.execute(
                """
                INSERT INTO rfqs (
                    rfq_number, purchase_request_id, buyer_org_id, created_by,
                    title, category, specifications, quantity, unit,
                    target_budget, delivery_governorate, deadline_date, visibility
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'public')
                """,
                (
                    rfq_number,
                    pr_id,
                    org_id,
                    user["id"],
                    payload.title.strip(),
                    payload.category.strip(),
                    payload.specifications.strip(),
                    payload.quantity,
                    payload.unit,
                    target_budget,
                    payload.governorate,
                    deadline,
                ),
            )
            rfq_id = rfq_cur.lastrowid

            matches = match_suppliers_for_rfq(db, rfq_id)[:5]
            for m in matches:
                notify_org_members(
                    db,
                    m["org_id"],
                    "rfq",
                    f"طلب عرض سعر جديد ({rfq_number})",
                    f"طلب شراء مطابق لتخصصكم: {payload.title} ({payload.quantity} {payload.unit})",
                    link_target=f"#rfq/{rfq_id}",
                )

        log_audit(db, user["id"], org_id, "PURCHASE_REQUEST_CREATED", "purchase_request", pr_id, pr_number)

    return {
        "id": pr_id,
        "pr_number": pr_number,
        "rfq_id": rfq_id,
        "rfq_number": rfq_number,
        "message": "تم إنشاء طلب الشراء بنجاح" + (" ونشره كطلب عرض سعر" if rfq_id else ""),
    }


@router.get("/rfqs")
def list_rfqs(
    status_filter: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    scope: str = Query(default="all"),
    user: dict = Depends(require_active_org),
):
    org_id = user["active_org"]["org_id"]
    sql = """
        SELECT r.*, o.name AS buyer_org_name, o.verification_status AS buyer_verified,
               (SELECT COUNT(*) FROM quotations q WHERE q.rfq_id = r.id) AS quotes_count
        FROM rfqs r
        JOIN organizations o ON o.id = r.buyer_org_id
        WHERE 1=1
    """
    params: list = []
    if scope == "mine":
        sql += " AND r.buyer_org_id = ?"
        params.append(org_id)
    elif scope == "market":
        sql += " AND r.buyer_org_id != ? AND r.status IN ('open', 'evaluating')"
        params.append(org_id)

    if status_filter:
        sql += " AND r.status = ?"
        params.append(status_filter)
    if category:
        sql += " AND r.category = ?"
        params.append(category)

    sql += " ORDER BY r.id DESC"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.post("/rfqs", status_code=status.HTTP_201_CREATED)
def create_rfq(payload: RFQCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))
    rfq_number = _gen_code("RFQ")

    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO rfqs (
                rfq_number, purchase_request_id, buyer_org_id, created_by,
                title, category, specifications, quantity, unit,
                target_budget, delivery_governorate, deadline_date, visibility
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rfq_number,
                payload.purchase_request_id,
                org_id,
                user["id"],
                payload.title.strip(),
                payload.category.strip(),
                payload.specifications.strip(),
                payload.quantity,
                payload.unit,
                payload.target_budget,
                payload.delivery_governorate,
                payload.deadline_date,
                payload.visibility,
            ),
        )
        rfq_id = cur.lastrowid
        matches = match_suppliers_for_rfq(db, rfq_id)[:5]
        for m in matches:
            notify_org_members(
                db,
                m["org_id"],
                "rfq",
                f"فرصة توريد جديدة ({rfq_number})",
                f"طلب عرض سعر: {payload.title} - الكمية: {payload.quantity} {payload.unit}",
                link_target=f"#rfq/{rfq_id}",
            )
        log_audit(db, user["id"], org_id, "RFQ_CREATED", "rfq", rfq_id, rfq_number)

    return {"id": rfq_id, "rfq_number": rfq_number, "matched_suppliers": len(matches), "message": "تم نشر طلب عرض السعر"}


@router.get("/rfqs/{rfq_id}")
def get_rfq_details(rfq_id: int, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        rfq = db.execute(
            """
            SELECT r.*, o.name AS buyer_org_name, o.governorate AS buyer_governorate,
                   o.verification_status AS buyer_verified
            FROM rfqs r
            JOIN organizations o ON o.id = r.buyer_org_id
            WHERE r.id = ?
            """,
            (rfq_id,),
        ).fetchone()
        if not rfq:
            raise HTTPException(status_code=404, detail="طلب عرض السعر غير موجود")

        is_buyer_or_admin = (rfq["buyer_org_id"] == org_id) or (user["platform_role"] == "admin")
        if is_buyer_or_admin:
            quotes = db.execute(
                """
                SELECT q.*, o.name AS supplier_name, o.governorate AS supplier_governorate,
                       o.verification_status AS supplier_verified, o.rating_avg
                FROM quotations q
                JOIN organizations o ON o.id = q.supplier_org_id
                WHERE q.rfq_id = ?
                ORDER BY q.unit_price ASC, q.lead_time_days ASC
                """,
                (rfq_id,),
            ).fetchall()
        else:
            # RLS: suppliers only see their own submitted quotation
            quotes = db.execute(
                """
                SELECT q.*, o.name AS supplier_name, o.governorate AS supplier_governorate,
                       o.verification_status AS supplier_verified, o.rating_avg
                FROM quotations q
                JOIN organizations o ON o.id = q.supplier_org_id
                WHERE q.rfq_id = ? AND q.supplier_org_id = ?
                """,
                (rfq_id, org_id),
            ).fetchall()

        matches = match_suppliers_for_rfq(db, rfq_id)[:8] if is_buyer_or_admin else []

    return {
        "rfq": dict(rfq),
        "quotations": [dict(q) for q in quotes],
        "matched_suppliers": matches,
    }


@router.post("/rfqs/{rfq_id}/quotations", status_code=status.HTTP_201_CREATED)
def submit_quotation(rfq_id: int, payload: QuotationCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))

    with get_db() as db:
        rfq = db.execute("SELECT * FROM rfqs WHERE id = ?", (rfq_id,)).fetchone()
        if not rfq:
            raise HTTPException(status_code=404, detail="طلب عرض السعر غير موجود")
        if rfq["buyer_org_id"] == org_id:
            raise HTTPException(status_code=400, detail="لا يمكن تقديم عرض سعر على طلب أنشأته منشأتك")
        if rfq["status"] not in ("open", "evaluating"):
            raise HTTPException(status_code=400, detail="تم إغلاق هذا الطلب ولا يقبل عروضاً جديدة")

        existing = db.execute(
            "SELECT id FROM quotations WHERE rfq_id = ? AND supplier_org_id = ?",
            (rfq_id, org_id),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="قدمت منشأتك عرض سعر مسبقاً على هذا الطلب")

        quote_number = _gen_code("QT")
        total_price = round(payload.unit_price * rfq["quantity"], 2)
        cur = db.execute(
            """
            INSERT INTO quotations (
                quote_number, rfq_id, supplier_org_id, submitted_by,
                unit_price, total_price, moq, lead_time_days, payment_terms, notes, expires_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                quote_number,
                rfq_id,
                org_id,
                user["id"],
                payload.unit_price,
                total_price,
                payload.moq,
                payload.lead_time_days,
                payload.payment_terms,
                payload.notes,
                payload.expires_at,
            ),
        )
        quote_id = cur.lastrowid

        if rfq["status"] == "open":
            db.execute("UPDATE rfqs SET status = 'evaluating', updated_at = datetime('now') WHERE id = ?", (rfq_id,))

        notify_org_members(
            db,
            rfq["buyer_org_id"],
            "rfq",
            f"عرض سعر جديد على {rfq['rfq_number']}",
            f"تلقيت عرض سعر بقيمة إجمالية {total_price:,.2f} ج.م من {user['active_org']['org_name']}",
            link_target=f"#rfq/{rfq_id}",
        )
        log_audit(db, user["id"], org_id, "QUOTATION_SUBMITTED", "quotation", quote_id, quote_number)

    return {"id": quote_id, "quote_number": quote_number, "total_price": total_price, "message": "تم إرسال عرض السعر بنجاح"}


@router.get("/rfqs/{rfq_id}/compare")
def compare_quotations(rfq_id: int, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        rfq = db.execute("SELECT * FROM rfqs WHERE id = ?", (rfq_id,)).fetchone()
        if not rfq:
            raise HTTPException(status_code=404, detail="طلب عرض السعر غير موجود")
        if rfq["buyer_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="المقارنة متاحة فقط للمشتري صاحب الطلب")

        quotes = db.execute(
            """
            SELECT q.*, o.name AS supplier_name, o.governorate, o.verification_status, o.rating_avg
            FROM quotations q
            JOIN organizations o ON o.id = q.supplier_org_id
            WHERE q.rfq_id = ?
            ORDER BY q.unit_price ASC
            """,
            (rfq_id,),
        ).fetchall()

        items = [dict(q) for q in quotes]
        best_price = min((i["unit_price"] for i in items), default=None)
        fastest_lead = min((i["lead_time_days"] for i in items), default=None)
        for i in items:
            i["is_lowest_price"] = i["unit_price"] == best_price
            i["is_fastest_delivery"] = i["lead_time_days"] == fastest_lead

    return {"rfq": dict(rfq), "comparison": items}


@router.post("/rfqs/{rfq_id}/award/{quote_id}")
def award_quotation(rfq_id: int, quote_id: int, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        rfq = db.execute("SELECT * FROM rfqs WHERE id = ?", (rfq_id,)).fetchone()
        if not rfq:
            raise HTTPException(status_code=404, detail="طلب عرض السعر غير موجود")
        if rfq["buyer_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="غير مصرح لك بترسية هذا الطلب")
        assert_org_role(user, rfq["buyer_org_id"], ("owner", "manager"))

        if rfq["status"] == "awarded":
            raise HTTPException(status_code=400, detail="تمت ترسية هذا الطلب بالفعل")

        quote = db.execute("SELECT * FROM quotations WHERE id = ? AND rfq_id = ?", (quote_id, rfq_id)).fetchone()
        if not quote:
            raise HTTPException(status_code=404, detail="عرض السعر غير موجود لهذا الطلب")

        exp_raw = (quote["expires_at"] or "").strip() if "expires_at" in quote.keys() else ""
        if exp_raw:
            try:
                norm = exp_raw.replace("Z", "+00:00")
                exp_dt = datetime.fromisoformat(norm)
                if exp_dt.tzinfo is None:
                    # Treat date-only strings (YYYY-MM-DD) as end of that day UTC
                    if len(exp_raw) == 10:
                        exp_dt = exp_dt.replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
                    else:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if exp_dt < datetime.now(timezone.utc):
                    raise HTTPException(status_code=400, detail="انتهت صلاحية عرض السعر ولا يمكن ترسيته")
            except ValueError:
                pass

        # Update RFQ and Quotations
        db.execute(
            "UPDATE rfqs SET status = 'awarded', awarded_quote_id = ?, updated_at = datetime('now') WHERE id = ?",
            (quote_id, rfq_id),
        )
        db.execute("UPDATE quotations SET status = 'accepted' WHERE id = ?", (quote_id,))
        db.execute("UPDATE quotations SET status = 'rejected' WHERE rfq_id = ? AND id != ?", (rfq_id, quote_id))
        if rfq["purchase_request_id"]:
            db.execute("UPDATE purchase_requests SET status = 'awarded' WHERE id = ?", (rfq["purchase_request_id"],))

        # Convert winning quote into a real Order + Non-custodial Financial Record
        order_number = _gen_code("ORD")
        subtotal = float(quote["total_price"])
        fee_rate = settings.PLATFORM_FEE_RATE
        fee_amount = round(subtotal * fee_rate, 2)
        total_amount = round(subtotal, 2)

        ord_cur = db.execute(
            """
            INSERT INTO orders (
                order_number, rfq_id, quotation_id, buyer_org_id, seller_org_id,
                title, category, quantity, unit, unit_price,
                subtotal_amount, platform_fee_rate, platform_fee_amount, total_amount,
                delivery_governorate, status, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                order_number,
                rfq_id,
                quote_id,
                rfq["buyer_org_id"],
                quote["supplier_org_id"],
                rfq["title"],
                rfq["category"],
                rfq["quantity"],
                rfq["unit"],
                quote["unit_price"],
                subtotal,
                fee_rate,
                fee_amount,
                total_amount,
                rfq["delivery_governorate"],
                user["id"],
            ),
        )
        order_id = ord_cur.lastrowid

        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'ORDER_CREATED_FROM_RFQ', ?, ?, ?)
            """,
            (
                order_id,
                f"تم تحويل عرض السعر {quote['quote_number']} إلى أمر توريد مؤكد بقيمة {total_amount:,.2f} ج.م",
                user["id"],
                org_id,
            ),
        )

        # Create non-custodial financial & commission reference record
        rec_number = _gen_code("FIN")
        inv_ref = _gen_code("INV")
        net_seller = round(subtotal - fee_amount, 2)
        due_date = (datetime.now(timezone.utc) + timedelta(days=quote["lead_time_days"])).strftime("%Y-%m-%d")
        db.execute(
            """
            INSERT INTO financial_records (
                record_number, order_id, buyer_org_id, seller_org_id,
                invoice_reference, gross_amount, platform_fee_amount,
                net_seller_reference, payment_status, due_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'invoiced', ?)
            """,
            (
                rec_number,
                order_id,
                rfq["buyer_org_id"],
                quote["supplier_org_id"],
                inv_ref,
                total_amount,
                fee_amount,
                net_seller,
                due_date,
            ),
        )

        notify_org_members(
            db,
            quote["supplier_org_id"],
            "order",
            f"مبروك! تمت ترسية الطلب {rfq['rfq_number']} عليكم",
            f"تم إصدار أمر التوريد {order_number} بقيمة {total_amount:,.2f} ج.م",
            link_target=f"#orders/{order_id}",
        )
        log_audit(db, user["id"], org_id, "RFQ_AWARDED_TO_ORDER", "order", order_id, order_number)

    return {
        "order_id": order_id,
        "order_number": order_number,
        "invoice_reference": inv_ref,
        "message": "تمت ترسية العرض وتحويله إلى أمر تنفيذ بنجاح",
    }
