"""TEXLINK 2.0 — Modular Enhancement APIs (/api/v2/*).

Backward-compatible Layer B capabilities built on top of existing verified core:
- Advanced Marketplace (Arabic synonym search, saved items/businesses, recently viewed, comparisons, related, featured)
- Wholesale Price Tiers & Quotation Negotiations
- Formal Company Verification Requests (admin doc review)
- Order-Specific Conversations, Notification Preferences & Honest WhatsApp Adapter Status
- Monetization Foundation (billing disabled by default — zero automatic charges)
"""

import json
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import assert_org_role, get_current_user, is_admin_user, require_admin
from app.services.audit import log_audit, notify_org_members
from app.services.whatsapp_adapter import get_whatsapp_status

router = APIRouter(prefix="/api/v2", tags=["TEXLINK 2.0 Enhancements"])

ARABIC_SYNONYMS: dict[str, list[str]] = {
    "هودي": ["هوديز", "سويت شيرت", "hoodie"],
    "هوديز": ["هودي", "سويت شيرت", "hoodie"],
    "سويت شيرت": ["هودي", "ميلتون"],
    "ميلتون": ["فليس", "قطن", "milton"],
    "فليس": ["ميلتون", "بولار", "fleece"],
    "تيشيرت": ["تيشرت", "بيزك", "سنجل جيرسي"],
    "تيشرت": ["تيشيرت", "بيزك"],
    "بنطلون": ["بناطيل", "جوجر", "سويت بانتس"],
    "قماش": ["أقمشة", "خامة", "خامات"],
    "أقمشة": ["قماش", "خامة", "خامات"],
}


def _expand_arabic_terms(q: str) -> list[str]:
    base = q.strip()
    if not base:
        return []
    terms = {base}
    for tok in base.split():
        terms.add(tok)
        for syn in ARABIC_SYNONYMS.get(tok, []):
            terms.add(syn)
    return list(terms)[:8]


# --- Pydantic Models ---
class PriceTierInput(BaseModel):
    min_qty: float = Field(..., gt=0)
    max_qty: Optional[float] = Field(default=None, gt=0)
    unit_price: float = Field(..., gt=0)


class NegotiationCreate(BaseModel):
    proposed_unit_price: float = Field(..., gt=0)
    proposed_lead_time_days: Optional[int] = Field(default=None, ge=1, le=365)
    message: str = Field(default="", max_length=1000)


class NegotiationDecision(BaseModel):
    status: Literal["accepted", "rejected"]
    note: str = Field(default="", max_length=500)


class VerificationRequestCreate(BaseModel):
    document_ids: list[int] = Field(default_factory=list)
    notes: str = Field(default="", max_length=1500)


class VerificationReview(BaseModel):
    decision: Literal["approved", "rejected", "under_review"]
    review_notes: str = Field(default="", max_length=1500)


class OrderMessageCreate(BaseModel):
    message: str = Field(..., min_length=1, max_length=2500)
    attachment_document_id: Optional[int] = None


class NotificationPrefsUpdate(BaseModel):
    email_enabled: bool = True
    order_updates: bool = True
    quote_updates: bool = True
    inquiry_updates: bool = True
    message_updates: bool = True
    whatsapp_enabled: bool = False


class AssignSubscriptionRequest(BaseModel):
    plan_code: str
    status: Literal["inactive", "trial", "active", "expired", "cancelled"] = "inactive"
    ends_at: str = ""
    notes: str = ""


# ======================== 1. ADVANCED MARKETPLACE ========================
@router.get("/marketplace/search")
def advanced_arabic_search(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    min_price: float | None = Query(default=None),
    max_price: float | None = Query(default=None),
    min_gsm: float | None = Query(default=None),
    max_gsm: float | None = Query(default=None),
    stock_status: str | None = Query(default=None),
    featured_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
):
    sql = """
        SELECT c.*, o.name AS supplier_name, o.org_type AS supplier_type,
               o.governorate AS supplier_governorate, o.verification_status AS supplier_verified,
               o.rating_avg AS supplier_rating
        FROM catalog_items c
        JOIN organizations o ON o.id = c.org_id
        WHERE c.is_public = 1 AND o.is_active = 1
    """
    params: list = []
    expanded_terms: list[str] = []
    if q and q.strip():
        expanded_terms = _expand_arabic_terms(q)
        or_clauses = []
        for t in expanded_terms:
            like = f"%{t}%"
            or_clauses.append("(c.name LIKE ? OR c.description LIKE ? OR c.category LIKE ? OR c.material_composition LIKE ? OR c.sku LIKE ?)")
            params.extend([like, like, like, like, like])
        sql += " AND (" + " OR ".join(or_clauses) + ")"
    if category:
        sql += " AND c.category = ?"
        params.append(category)
    if governorate:
        sql += " AND o.governorate = ?"
        params.append(governorate)
    if min_price is not None:
        sql += " AND c.reference_price >= ?"
        params.append(min_price)
    if max_price is not None:
        sql += " AND c.reference_price <= ?"
        params.append(max_price)
    if min_gsm is not None:
        sql += " AND c.gsm >= ?"
        params.append(min_gsm)
    if max_gsm is not None:
        sql += " AND c.gsm <= ?"
        params.append(max_gsm)
    if stock_status:
        sql += " AND c.stock_status = ?"
        params.append(stock_status)
    if featured_only:
        sql += " AND c.is_featured = 1"

    sql += " ORDER BY c.is_featured DESC, (o.verification_status = 'verified') DESC, c.id DESC LIMIT ?"
    params.append(limit)
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return {"query": q, "expanded_terms": expanded_terms, "items": [dict(r) for r in rows]}


@router.get("/marketplace/featured")
def list_featured_businesses():
    with get_db() as db:
        suppliers = db.execute(
            """
            SELECT id, name, org_type, governorate, verification_status, rating_avg, rating_count, specialties
            FROM organizations
            WHERE is_active = 1 AND org_type IN ('supplier', 'wholesaler') AND verification_status = 'verified'
            ORDER BY rating_avg DESC, rating_count DESC LIMIT 6
            """
        ).fetchall()
        factories = db.execute(
            """
            SELECT o.id, o.name, o.org_type, o.governorate, o.verification_status, o.rating_avg,
                   fp.daily_capacity_units, fp.available_capacity_pct, fp.min_order_qty
            FROM organizations o
            LEFT JOIN factory_profiles fp ON fp.org_id = o.id
            WHERE o.is_active = 1 AND o.org_type = 'factory' AND o.verification_status = 'verified'
            ORDER BY o.rating_avg DESC, o.rating_count DESC LIMIT 6
            """
        ).fetchall()
    return {"featured_suppliers": [dict(s) for s in suppliers], "featured_factories": [dict(f) for f in factories]}


@router.post("/marketplace/saved-products/{item_id}")
def save_product(item_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        if not db.execute("SELECT id FROM catalog_items WHERE id = ? AND is_public = 1", (item_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        db.execute("INSERT OR IGNORE INTO saved_products (user_id, catalog_item_id) VALUES (?, ?)", (user["id"], item_id))
    return {"saved": True, "message": "تم حفظ المنتج في المفضلة"}


@router.delete("/marketplace/saved-products/{item_id}")
def unsave_product(item_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("DELETE FROM saved_products WHERE user_id = ? AND catalog_item_id = ?", (user["id"], item_id))
    return {"saved": False, "message": "تم إزالة المنتج من المفضلة"}


@router.get("/marketplace/saved-products")
def list_saved_products(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT c.*, o.name AS supplier_name, sp.created_at AS saved_at
            FROM saved_products sp
            JOIN catalog_items c ON c.id = sp.catalog_item_id
            JOIN organizations o ON o.id = c.org_id
            WHERE sp.user_id = ?
            ORDER BY sp.id DESC
            """,
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/marketplace/saved-businesses/{org_id}")
def save_business(org_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        if not db.execute("SELECT id FROM organizations WHERE id = ? AND is_active = 1", (org_id,)).fetchone():
            raise HTTPException(status_code=404, detail="الشركة غير موجودة")
        db.execute("INSERT OR IGNORE INTO saved_businesses (user_id, org_id) VALUES (?, ?)", (user["id"], org_id))
    return {"saved": True, "message": "تم حفظ الشركة في قائمتك"}


@router.delete("/marketplace/saved-businesses/{org_id}")
def unsave_business(org_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("DELETE FROM saved_businesses WHERE user_id = ? AND org_id = ?", (user["id"], org_id))
    return {"saved": False, "message": "تم إزالة الشركة من قائمتك"}


@router.get("/marketplace/saved-businesses")
def list_saved_businesses(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT o.id, o.name, o.org_type, o.governorate, o.verification_status, o.rating_avg, sb.created_at AS saved_at
            FROM saved_businesses sb
            JOIN organizations o ON o.id = sb.org_id
            WHERE sb.user_id = ?
            ORDER BY sb.id DESC
            """,
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/marketplace/recently-viewed/{item_id}")
def record_recently_viewed(item_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        if not db.execute("SELECT id FROM catalog_items WHERE id = ? AND is_public = 1", (item_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        db.execute(
            """
            INSERT INTO recently_viewed_products (user_id, catalog_item_id, viewed_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(user_id, catalog_item_id) DO UPDATE SET viewed_at = datetime('now')
            """,
            (user["id"], item_id),
        )
    return {"ok": True}


@router.get("/marketplace/recently-viewed")
def list_recently_viewed(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT c.id, c.sku, c.name, c.category, c.reference_price, c.unit, c.moq,
                   o.name AS supplier_name, rv.viewed_at
            FROM recently_viewed_products rv
            JOIN catalog_items c ON c.id = rv.catalog_item_id
            JOIN organizations o ON o.id = c.org_id
            WHERE rv.user_id = ?
            ORDER BY rv.viewed_at DESC LIMIT 12
            """,
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/marketplace/compare-products")
def compare_products(ids: str = Query(..., description="Comma-separated product IDs")):
    id_list = [int(x) for x in ids.split(",") if x.strip().isdigit()][:5]
    if not id_list:
        raise HTTPException(status_code=400, detail="أدخل معرّفات منتجات صالحة للمقارنة")
    placeholders = ",".join("?" for _ in id_list)
    with get_db() as db:
        rows = db.execute(
            f"""
            SELECT c.*, o.name AS supplier_name, o.governorate AS supplier_governorate,
                   o.verification_status AS supplier_verified, o.rating_avg AS supplier_rating
            FROM catalog_items c
            JOIN organizations o ON o.id = c.org_id
            WHERE c.is_public = 1 AND c.id IN ({placeholders})
            """,
            id_list,
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/marketplace/compare-suppliers")
def compare_suppliers(ids: str = Query(..., description="Comma-separated organization IDs")):
    id_list = [int(x) for x in ids.split(",") if x.strip().isdigit()][:5]
    if not id_list:
        raise HTTPException(status_code=400, detail="أدخل معرّفات شركات صالحة للمقارنة")
    placeholders = ",".join("?" for _ in id_list)
    with get_db() as db:
        rows = db.execute(
            f"""
            SELECT o.id, o.name, o.org_type, o.governorate, o.verification_status, o.rating_avg,
                   o.rating_count, o.moq, fp.daily_capacity_units, fp.available_capacity_pct,
                   (SELECT COUNT(*) FROM catalog_items c WHERE c.org_id = o.id AND c.is_public = 1) AS products_count
            FROM organizations o
            LEFT JOIN factory_profiles fp ON fp.org_id = o.id
            WHERE o.is_active = 1 AND o.id IN ({placeholders})
            """,
            id_list,
        ).fetchall()
    return {"suppliers": [dict(r) for r in rows]}


@router.get("/marketplace/products/{item_id}/related")
def related_products(item_id: int):
    with get_db() as db:
        base = db.execute("SELECT category, org_id FROM catalog_items WHERE id = ?", (item_id,)).fetchone()
        if not base:
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        rows = db.execute(
            """
            SELECT c.id, c.sku, c.name, c.category, c.reference_price, c.unit, c.moq, o.name AS supplier_name
            FROM catalog_items c
            JOIN organizations o ON o.id = c.org_id
            WHERE c.is_public = 1 AND c.id != ? AND c.category = ?
            ORDER BY c.is_featured DESC, c.id DESC LIMIT 6
            """,
            (item_id, base["category"]),
        ).fetchall()
    return [dict(r) for r in rows]


# ======================== 2. WHOLESALE PRICE TIERS & NEGOTIATION ========================
@router.post("/wholesale/products/{item_id}/tiers", status_code=status.HTTP_201_CREATED)
def add_price_tier(item_id: int, payload: PriceTierInput, user: dict = Depends(get_current_user)):
    if payload.max_qty is not None and payload.max_qty < payload.min_qty:
        raise HTTPException(status_code=400, detail="الحد الأقصى للكمية يجب أن يكون أكبر من الحد الأدنى")
    with get_db() as db:
        item = db.execute("SELECT id, org_id FROM catalog_items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        if not is_admin_user(user):
            assert_org_role(user, item["org_id"], ("owner", "manager"))
        cur = db.execute(
            "INSERT INTO product_price_tiers (catalog_item_id, min_qty, max_qty, unit_price) VALUES (?, ?, ?, ?)",
            (item_id, payload.min_qty, payload.max_qty, payload.unit_price),
        )
    return {"id": cur.lastrowid, "message": "تم إضافة شريحة تسعير الجملة"}


@router.get("/wholesale/products/{item_id}/tiers")
def list_price_tiers(item_id: int):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM product_price_tiers WHERE catalog_item_id = ? ORDER BY min_qty ASC",
            (item_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/wholesale/products/{item_id}/price-for-qty")
def compute_price_for_qty(item_id: int, qty: float = Query(..., gt=0)):
    with get_db() as db:
        item = db.execute("SELECT id, reference_price, unit FROM catalog_items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="المنتج غير موجود")
        tier = db.execute(
            """
            SELECT * FROM product_price_tiers
            WHERE catalog_item_id = ? AND min_qty <= ? AND (max_qty IS NULL OR max_qty >= ?)
            ORDER BY min_qty DESC LIMIT 1
            """,
            (item_id, qty, qty),
        ).fetchone()
    unit_price = float(tier["unit_price"]) if tier else float(item["reference_price"])
    return {
        "catalog_item_id": item_id,
        "qty": qty,
        "unit_price": unit_price,
        "total_price": round(unit_price * qty, 2),
        "tier_applied": dict(tier) if tier else None,
        "currency": "EGP",
    }


@router.post("/wholesale/quotations/{quote_id}/negotiate", status_code=status.HTTP_201_CREATED)
def create_quotation_negotiation(quote_id: int, payload: NegotiationCreate, user: dict = Depends(get_current_user)):
    oid = user.get("active_org_id")
    if not oid:
        raise HTTPException(status_code=400, detail="يجب اختيار منشأة نشطة للتفاوض")
    with get_db() as db:
        q = db.execute(
            "SELECT q.*, r.buyer_org_id FROM quotations q JOIN rfqs r ON r.id = q.rfq_id WHERE q.id = ?",
            (quote_id,),
        ).fetchone()
        if not q:
            raise HTTPException(status_code=404, detail="عرض السعر غير موجود")
        if not is_admin_user(user) and oid not in (q["buyer_org_id"], q["supplier_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بالتفاوض على هذا العرض")
        cur = db.execute(
            """
            INSERT INTO quotation_negotiations (quotation_id, sender_org_id, sender_user_id, proposed_unit_price, proposed_lead_time_days, message)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (quote_id, oid, user["id"], payload.proposed_unit_price, payload.proposed_lead_time_days, payload.message.strip()),
        )
        other_org = q["supplier_org_id"] if oid == q["buyer_org_id"] else q["buyer_org_id"]
        notify_org_members(db, other_org, "rfq", f"عرض تفاوض جديد على {q['quote_number']}", f"السعر المقترح: {payload.proposed_unit_price:,.2f} ج.م")
        log_audit(db, user["id"], oid, "QUOTATION_NEGOTIATED", "quotation", quote_id, f"price={payload.proposed_unit_price}")
    return {"id": cur.lastrowid, "message": "تم إرسال عرض التفاوض بنجاح"}


@router.get("/wholesale/quotations/{quote_id}/negotiations")
def list_quotation_negotiations(quote_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        q = db.execute(
            "SELECT q.supplier_org_id, r.buyer_org_id FROM quotations q JOIN rfqs r ON r.id = q.rfq_id WHERE q.id = ?",
            (quote_id,),
        ).fetchone()
        if not q:
            raise HTTPException(status_code=404, detail="عرض السعر غير موجود")
        if not is_admin_user(user) and user.get("active_org_id") not in (q["buyer_org_id"], q["supplier_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بالاطلاع على مفاوضات هذا العرض")
        rows = db.execute(
            "SELECT qn.*, o.name AS sender_org_name FROM quotation_negotiations qn JOIN organizations o ON o.id = qn.sender_org_id WHERE qn.quotation_id = ? ORDER BY qn.id ASC",
            (quote_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.put("/wholesale/negotiations/{neg_id}/respond")
def respond_negotiation(neg_id: int, payload: NegotiationDecision, user: dict = Depends(get_current_user)):
    with get_db() as db:
        neg = db.execute(
            """
            SELECT qn.*, q.rfq_id, q.supplier_org_id, r.buyer_org_id, r.quantity
            FROM quotation_negotiations qn
            JOIN quotations q ON q.id = qn.quotation_id
            JOIN rfqs r ON r.id = q.rfq_id
            WHERE qn.id = ?
            """,
            (neg_id,),
        ).fetchone()
        if not neg:
            raise HTTPException(status_code=404, detail="عرض التفاوض غير موجود")
        oid = user.get("active_org_id")
        if not is_admin_user(user) and oid not in (neg["buyer_org_id"], neg["supplier_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بالرد")
        if neg["sender_org_id"] == oid and not is_admin_user(user):
            raise HTTPException(status_code=400, detail="لا يمكنك قبول عرض التفاوض الخاص بك")

        db.execute("UPDATE quotation_negotiations SET status = ? WHERE id = ?", (payload.status, neg_id))
        if payload.status == "accepted":
            new_total = round(float(neg["proposed_unit_price"]) * float(neg["quantity"]), 2)
            db.execute(
                "UPDATE quotations SET unit_price = ?, total_price = ?, lead_time_days = COALESCE(?, lead_time_days) WHERE id = ?",
                (neg["proposed_unit_price"], new_total, neg["proposed_lead_time_days"], neg["quotation_id"]),
            )
        log_audit(db, user["id"], oid, "NEGOTIATION_RESPONDED", "quotation_negotiation", neg_id, payload.status)
    return {"status": payload.status, "message": "تم تحديث حالة عرض التفاوض"}


# ======================== 3. FORMAL VERIFICATION REQUESTS ========================
@router.post("/verification/requests", status_code=status.HTTP_201_CREATED)
def submit_verification_request(payload: VerificationRequestCreate, user: dict = Depends(get_current_user)):
    oid = user.get("active_org_id")
    if not oid:
        raise HTTPException(status_code=400, detail="يجب اختيار منشأة نشطة أولاً")
    assert_org_role(user, oid, ("owner", "manager"))
    with get_db() as db:
        cur = db.execute(
            "INSERT INTO verification_requests (org_id, submitted_by, document_ids_json, notes, status) VALUES (?, ?, ?, ?, 'pending')",
            (oid, user["id"], json.dumps(payload.document_ids), payload.notes.strip()),
        )
        log_audit(db, user["id"], oid, "VERIFICATION_REQUEST_SUBMITTED", "verification_request", cur.lastrowid)
    return {"id": cur.lastrowid, "status": "pending", "message": "تم إرسال طلب توثيق الشركة للمراجعة الإدارية"}


@router.get("/verification/requests/mine")
def my_verification_requests(user: dict = Depends(get_current_user)):
    oid = user.get("active_org_id")
    if not oid:
        return []
    with get_db() as db:
        rows = db.execute("SELECT * FROM verification_requests WHERE org_id = ? ORDER BY id DESC", (oid,)).fetchall()
    return [dict(r) | {"document_ids": json.loads(r["document_ids_json"] or "[]")} for r in rows]


@router.get("/verification/admin/requests")
def admin_list_verification_requests(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT vr.*, o.name AS org_name, o.org_type, o.verification_status
            FROM verification_requests vr
            JOIN organizations o ON o.id = vr.org_id
            ORDER BY (vr.status = 'pending') DESC, vr.id DESC
            """
        ).fetchall()
    return [dict(r) | {"document_ids": json.loads(r["document_ids_json"] or "[]")} for r in rows]


@router.put("/verification/admin/requests/{req_id}/review")
def admin_review_verification_request(req_id: int, payload: VerificationReview, admin: dict = Depends(require_admin)):
    with get_db() as db:
        vr = db.execute("SELECT * FROM verification_requests WHERE id = ?", (req_id,)).fetchone()
        if not vr:
            raise HTTPException(status_code=404, detail="طلب التوثيق غير موجود")
        db.execute(
            """
            UPDATE verification_requests
            SET status = ?, reviewed_by = ?, review_notes = ?, reviewed_at = datetime('now')
            WHERE id = ?
            """,
            (payload.decision, admin["id"], payload.review_notes.strip(), req_id),
        )
        if payload.decision == "approved":
            db.execute(
                "UPDATE organizations SET verification_status = 'verified', verified_by = ?, verified_at = datetime('now') WHERE id = ?",
                (admin["id"], vr["org_id"]),
            )
        elif payload.decision == "rejected":
            db.execute("UPDATE organizations SET verification_status = 'rejected' WHERE id = ?", (vr["org_id"],))
        notify_org_members(db, vr["org_id"], "system", "نتيجة مراجعة طلب توثيق الشركة", f"الحالة: {payload.decision}")
        log_audit(db, admin["id"], None, "VERIFICATION_REQUEST_REVIEWED", "verification_request", req_id, payload.decision)
    return {"status": payload.decision, "message": "تم حفظ قرار مراجعة التوثيق"}


# ======================== 4. ORDER MESSAGING, PREFS & WHATSAPP STATUS ========================
@router.post("/communication/orders/{order_id}/messages", status_code=status.HTTP_201_CREATED)
def send_order_message(order_id: int, payload: OrderMessageCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        oid = user.get("active_org_id")
        if not is_admin_user(user) and oid not in (order["buyer_org_id"], order["seller_org_id"], order["carrier_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بالمراسلة داخل هذا الطلب")
        cur = db.execute(
            "INSERT INTO order_messages (order_id, sender_user_id, sender_org_id, message, attachment_document_id) VALUES (?, ?, ?, ?, ?)",
            (order_id, user["id"], oid, payload.message.strip(), payload.attachment_document_id),
        )
        target_org = order["seller_org_id"] if oid == order["buyer_org_id"] else order["buyer_org_id"]
        notify_org_members(db, target_org, "order", f"رسالة جديدة في الطلب {order['order_number']}", payload.message.strip()[:120])
    return {"id": cur.lastrowid, "message": "تم إرسال الرسالة بنجاح"}


@router.get("/communication/orders/{order_id}/messages")
def list_order_messages(order_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        order = db.execute("SELECT buyer_org_id, seller_org_id, carrier_org_id FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="الطلب غير موجود")
        oid = user.get("active_org_id")
        if not is_admin_user(user) and oid not in (order["buyer_org_id"], order["seller_org_id"], order["carrier_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بعرض رسائل هذا الطلب")
        # Mark other parties' messages as read
        db.execute("UPDATE order_messages SET is_read = 1 WHERE order_id = ? AND sender_user_id != ?", (order_id, user["id"]))
        rows = db.execute(
            """
            SELECT om.*, u.full_name AS sender_name, o.name AS sender_org_name
            FROM order_messages om
            JOIN users u ON u.id = om.sender_user_id
            LEFT JOIN organizations o ON o.id = om.sender_org_id
            WHERE om.order_id = ?
            ORDER BY om.id ASC
            """,
            (order_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/communication/unread-count")
def get_unread_messages_count(user: dict = Depends(get_current_user)):
    oid = user.get("active_org_id") or -1
    with get_db() as db:
        cnt = db.execute(
            """
            SELECT COUNT(*) AS c
            FROM order_messages om
            JOIN orders o ON o.id = om.order_id
            WHERE om.is_read = 0 AND om.sender_user_id != ?
              AND (? = 1 OR o.buyer_org_id = ? OR o.seller_org_id = ? OR o.carrier_org_id = ?)
            """,
            (user["id"], 1 if is_admin_user(user) else 0, oid, oid, oid),
        ).fetchone()["c"]
    return {"unread_messages": int(cnt)}


@router.get("/communication/preferences")
def get_notification_preferences(user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT * FROM notification_preferences WHERE user_id = ?", (user["id"],)).fetchone()
    if not row:
        return {
            "user_id": user["id"], "email_enabled": True, "order_updates": True,
            "quote_updates": True, "inquiry_updates": True, "message_updates": True, "whatsapp_enabled": False,
        }
    d = dict(row)
    for k in ("email_enabled", "order_updates", "quote_updates", "inquiry_updates", "message_updates", "whatsapp_enabled"):
        d[k] = bool(d[k])
    return d


@router.put("/communication/preferences")
def update_notification_preferences(payload: NotificationPrefsUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute(
            """
            INSERT INTO notification_preferences
                (user_id, email_enabled, order_updates, quote_updates, inquiry_updates, message_updates, whatsapp_enabled, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(user_id) DO UPDATE SET
                email_enabled = excluded.email_enabled,
                order_updates = excluded.order_updates,
                quote_updates = excluded.quote_updates,
                inquiry_updates = excluded.inquiry_updates,
                message_updates = excluded.message_updates,
                whatsapp_enabled = excluded.whatsapp_enabled,
                updated_at = datetime('now')
            """,
            (
                user["id"], int(payload.email_enabled), int(payload.order_updates),
                int(payload.quote_updates), int(payload.inquiry_updates),
                int(payload.message_updates), int(payload.whatsapp_enabled),
            ),
        )
    return {"message": "تم حفظ تفضيلات الإشعارات بنجاح"}


@router.get("/communication/whatsapp/status")
def whatsapp_integration_status():
    return get_whatsapp_status()


# ======================== 5. MONETIZATION FOUNDATION (BILLING DISABLED) ========================
@router.get("/monetization/plans")
def list_subscription_plans():
    with get_db() as db:
        rows = db.execute("SELECT * FROM subscription_plans WHERE is_active = 1 ORDER BY monthly_price_egp ASC, id ASC").fetchall()
    return {
        "billing_active": False,
        "notice": "البنية التحتية للاشتراكات جاهزة للتوسع المستقبلي؛ الفوترة والخصم التلقائي غير مفعّلين.",
        "plans": [dict(r) | {"features": json.loads(r["features_json"] or "[]"), "billing_enabled": bool(r["billing_enabled"])} for r in rows],
    }


@router.get("/monetization/subscription/mine")
def get_my_subscription(user: dict = Depends(get_current_user)):
    oid = user.get("active_org_id")
    if not oid:
        return {"subscription": None, "billing_active": False}
    with get_db() as db:
        row = db.execute(
            """
            SELECT cs.*, sp.name_ar, sp.max_products, sp.featured_slots, sp.commission_rate
            FROM company_subscriptions cs
            JOIN subscription_plans sp ON sp.code = cs.plan_code
            WHERE cs.org_id = ?
            """,
            (oid,),
        ).fetchone()
    return {"subscription": dict(row) if row else None, "billing_active": False}


@router.put("/monetization/admin/subscriptions/{org_id}")
def admin_assign_subscription(org_id: int, payload: AssignSubscriptionRequest, admin: dict = Depends(require_admin)):
    with get_db() as db:
        if not db.execute("SELECT code FROM subscription_plans WHERE code = ?", (payload.plan_code,)).fetchone():
            raise HTTPException(status_code=404, detail="الباقة غير موجودة")
        if not db.execute("SELECT id FROM organizations WHERE id = ?", (org_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المنشأة غير موجودة")
        db.execute(
            """
            INSERT INTO company_subscriptions (org_id, plan_code, status, starts_at, ends_at, billing_enabled, notes, updated_by)
            VALUES (?, ?, ?, datetime('now'), ?, 0, ?, ?)
            ON CONFLICT(org_id) DO UPDATE SET
                plan_code = excluded.plan_code, status = excluded.status,
                ends_at = excluded.ends_at, billing_enabled = 0,
                notes = excluded.notes, updated_by = excluded.updated_by
            """,
            (org_id, payload.plan_code, payload.status, payload.ends_at.strip(), payload.notes.strip(), admin["id"]),
        )
        log_audit(db, admin["id"], None, "SUBSCRIPTION_UPDATED", "organization", org_id, f"{payload.plan_code}:{payload.status}")
    return {"message": "تم تحديث إعدادات باقة الشركة (بدون تفعيل فوترة تلقائية)"}
