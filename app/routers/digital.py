"""Digital Products Router.

Includes:
- Garment Costing & Pricing Calculator (with optional log persistence)
- Fabric Consumption Calculator (with optional log persistence)
- Digital Patterns Library (real files only, controlled download access)
"""

import json
import secrets
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import get_current_user, is_admin_user, optional_current_user, require_admin
from app.services.audit import log_audit

router = APIRouter(prefix="/api/digital", tags=["Digital Products & Tools"])


class GarmentCostingInput(BaseModel):
    title: str = Field(default="حساب تكلفة موديل", max_length=160)
    fabric_cost_per_unit: float = Field(..., ge=0)
    accessories_cost_per_unit: float = Field(default=0, ge=0)
    labor_cost_per_unit: float = Field(default=0, ge=0)
    overhead_cost_per_unit: float = Field(default=0, ge=0)
    packaging_cost_per_unit: float = Field(default=0, ge=0)
    extra_expenses_total: float = Field(default=0, ge=0)
    quantity: int = Field(..., ge=1)
    desired_margin_pct: float = Field(default=25.0, ge=0, le=95)
    save_log: bool = False


class FabricConsumptionInput(BaseModel):
    title: str = Field(default="حساب استهلاك قماش", max_length=160)
    product_type: str = Field(default="هودي / سويت شيرت", max_length=100)
    consumption_per_piece: float = Field(..., gt=0)
    unit_type: Literal["kg", "meter"] = "kg"
    pieces_count: int = Field(..., ge=1)
    waste_pct: float = Field(default=8.0, ge=0, le=50)
    unit_price: float = Field(..., ge=0)
    save_log: bool = False


class DigitalProductCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    product_type: Literal["pattern", "tech_pack", "guide", "template", "calculator_pack"] = "pattern"
    category: str = Field(default="هوديز وسويت شيرت", max_length=100)
    garment_style: str = Field(default="", max_length=120)
    size_range: str = Field(default="S - XXL", max_length=80)
    description: str = Field(..., min_length=5, max_length=2500)
    usage_rights: str = Field(default="ترخيص استخدام تجاري لمنشأة واحدة — يُمنع إعادة البيع أو النشر")
    price: float = Field(default=0, ge=0)
    preview_document_id: Optional[int] = None
    status: Literal["draft", "published", "archived"] = "published"


class PatternFileAttach(BaseModel):
    document_id: int
    file_label: str = Field(..., min_length=2, max_length=160)
    file_format: str = Field(default="PDF", max_length=20)
    version_no: str = Field(default="1.0", max_length=20)
    is_preview: bool = False


class DigitalPurchaseRequest(BaseModel):
    payment_note: str = Field(default="طلب تفعيل صلاحية تحميل (دفع مباشر / خارج المنصة)", max_length=250)


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


@router.post("/calculators/costing")
def calculate_garment_costing(payload: GarmentCostingInput, user: dict | None = Depends(optional_current_user)):
    qty = int(payload.quantity)
    direct_unit = (
        float(payload.fabric_cost_per_unit)
        + float(payload.accessories_cost_per_unit)
        + float(payload.labor_cost_per_unit)
        + float(payload.overhead_cost_per_unit)
        + float(payload.packaging_cost_per_unit)
    )
    extra_per_unit = float(payload.extra_expenses_total) / qty
    unit_cost = round(direct_unit + extra_per_unit, 2)
    total_cost = round(unit_cost * qty, 2)

    margin_pct = float(payload.desired_margin_pct)
    # Suggested selling price using profit-on-selling-price margin formula (clear & standard)
    suggested_price = round(unit_cost / (1.0 - margin_pct / 100.0), 2) if margin_pct < 100 else unit_cost
    profit_per_unit = round(suggested_price - unit_cost, 2)
    total_revenue = round(suggested_price * qty, 2)
    total_profit = round(profit_per_unit * qty, 2)

    outputs = {
        "unit_cost": unit_cost,
        "total_cost": total_cost,
        "suggested_selling_price": suggested_price,
        "profit_per_unit": profit_per_unit,
        "profit_margin_pct": margin_pct,
        "expected_total_revenue": total_revenue,
        "expected_total_profit": total_profit,
        "currency": "EGP",
    }

    log_id = None
    if payload.save_log and user:
        with get_db() as db:
            cur = db.execute(
                """
                INSERT INTO calculator_logs (user_id, org_id, calc_type, title, inputs_json, outputs_json)
                VALUES (?, ?, 'garment_costing', ?, ?, ?)
                """,
                (user["id"], user.get("active_org_id"), payload.title.strip(), json.dumps(payload.model_dump(), ensure_ascii=False), json.dumps(outputs, ensure_ascii=False)),
            )
            log_id = cur.lastrowid

    return {"inputs": payload.model_dump(), "outputs": outputs, "saved_log_id": log_id}


@router.post("/calculators/fabric")
def calculate_fabric_consumption(payload: FabricConsumptionInput, user: dict | None = Depends(optional_current_user)):
    net_consumption = round(float(payload.consumption_per_piece) * int(payload.pieces_count), 3)
    waste_qty = round(net_consumption * (float(payload.waste_pct) / 100.0), 3)
    required_qty = round(net_consumption + waste_qty, 3)
    total_cost = round(required_qty * float(payload.unit_price), 2)
    unit_label = "كجم" if payload.unit_type == "kg" else "متر"

    outputs = {
        "net_consumption": net_consumption,
        "waste_quantity": waste_qty,
        "required_quantity": required_qty,
        "unit_label": unit_label,
        "material_cost_total": total_cost,
        "material_cost_per_piece": round(total_cost / int(payload.pieces_count), 2),
        "currency": "EGP",
    }

    log_id = None
    if payload.save_log and user:
        with get_db() as db:
            cur = db.execute(
                """
                INSERT INTO calculator_logs (user_id, org_id, calc_type, title, inputs_json, outputs_json)
                VALUES (?, ?, 'fabric_consumption', ?, ?, ?)
                """,
                (user["id"], user.get("active_org_id"), payload.title.strip(), json.dumps(payload.model_dump(), ensure_ascii=False), json.dumps(outputs, ensure_ascii=False)),
            )
            log_id = cur.lastrowid

    return {"inputs": payload.model_dump(), "outputs": outputs, "saved_log_id": log_id}


@router.get("/calculators/logs")
def list_my_calculator_logs(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM calculator_logs WHERE user_id = ? ORDER BY id DESC LIMIT 30",
            (user["id"],),
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["inputs"] = json.loads(d.pop("inputs_json"))
        d["outputs"] = json.loads(d.pop("outputs_json"))
        result.append(d)
    return result


@router.get("/products")
def list_digital_products(
    product_type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT dp.*,
               (SELECT COUNT(*) FROM pattern_files pf WHERE pf.digital_product_id = dp.id) AS files_count
        FROM digital_products dp
        WHERE dp.status = 'published'
    """
    params: list = []
    if is_admin_user(user):
        sql = """
            SELECT dp.*,
                   (SELECT COUNT(*) FROM pattern_files pf WHERE pf.digital_product_id = dp.id) AS files_count
            FROM digital_products dp
            WHERE 1=1
        """
    if product_type:
        sql += " AND dp.product_type = ?"
        params.append(product_type)
    if category:
        sql += " AND dp.category = ?"
        params.append(category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (dp.title LIKE ? OR dp.description LIKE ? OR dp.code LIKE ? OR dp.garment_style LIKE ?)"
        params.extend([like, like, like, like])
    sql += " ORDER BY dp.id DESC"

    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
        granted_ids = set()
        if user:
            p_rows = db.execute(
                "SELECT digital_product_id FROM digital_purchases WHERE user_id = ? AND access_status = 'granted'",
                (user["id"],),
            ).fetchall()
            granted_ids = {p["digital_product_id"] for p in p_rows}

    items = []
    for r in rows:
        d = dict(r)
        d["has_access"] = bool(is_admin_user(user) or d["price"] == 0 or d["id"] in granted_ids)
        d["preview_url"] = f"/api/documents/{d['preview_document_id']}/download" if d["preview_document_id"] else ""
        items.append(d)
    return {
        "total_available": len(items),
        "notice": "تعرض المكتبة فقط الموديلات والملفات المرفوعة فعلياً داخل النظام دون ملفات أو أعداد وهمية.",
        "items": items,
    }


@router.get("/products/{product_id}")
def get_digital_product_detail(product_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        dp = db.execute("SELECT * FROM digital_products WHERE id = ?", (product_id,)).fetchone()
        if not dp or (dp["status"] != "published" and not is_admin_user(user)):
            raise HTTPException(status_code=404, detail="المنتج الرقمي غير موجود")

        has_access = False
        purchase_status = None
        if is_admin_user(user) or dp["price"] == 0:
            has_access = True
        elif user:
            pr = db.execute(
                "SELECT access_status FROM digital_purchases WHERE digital_product_id = ? AND user_id = ?",
                (product_id, user["id"]),
            ).fetchone()
            if pr:
                purchase_status = pr["access_status"]
                has_access = pr["access_status"] == "granted"

        files = db.execute(
            """
            SELECT pf.*, d.original_filename, d.mime_type, d.file_size
            FROM pattern_files pf
            JOIN documents d ON d.id = pf.document_id
            WHERE pf.digital_product_id = ?
            ORDER BY pf.is_preview DESC, pf.id ASC
            """,
            (product_id,),
        ).fetchall()

    out_files = []
    for f in files:
        fd = dict(f)
        if fd["is_preview"] or has_access:
            fd["download_url"] = f"/api/documents/{fd['document_id']}/download"
        else:
            fd["download_url"] = ""
        out_files.append(fd)

    return {
        "product": dict(dp) | {"preview_url": f"/api/documents/{dp['preview_document_id']}/download" if dp["preview_document_id"] else ""},
        "has_access": has_access,
        "purchase_status": purchase_status,
        "files": out_files,
    }


@router.post("/products", status_code=status.HTTP_201_CREATED)
def create_digital_product(payload: DigitalProductCreate, admin: dict = Depends(require_admin)):
    code = _gen_code("PAT")
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO digital_products (
                code, title, product_type, category, garment_style, size_range,
                description, usage_rights, price, preview_document_id, status, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code, payload.title.strip(), payload.product_type, payload.category.strip(),
                payload.garment_style.strip(), payload.size_range.strip(), payload.description.strip(),
                payload.usage_rights.strip(), payload.price, payload.preview_document_id,
                payload.status, admin["id"],
            ),
        )
        log_audit(db, admin["id"], None, "DIGITAL_PRODUCT_CREATED", "digital_product", cur.lastrowid, code)
    return {"id": cur.lastrowid, "code": code, "message": "تم إضافة المنتج الرقمي إلى المكتبة"}


@router.post("/products/{product_id}/files", status_code=status.HTTP_201_CREATED)
def attach_pattern_file(product_id: int, payload: PatternFileAttach, admin: dict = Depends(require_admin)):
    with get_db() as db:
        dp = db.execute("SELECT id FROM digital_products WHERE id = ?", (product_id,)).fetchone()
        if not dp:
            raise HTTPException(status_code=404, detail="المنتج الرقمي غير موجود")
        doc = db.execute("SELECT id FROM documents WHERE id = ?", (payload.document_id,)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="الملف المرفوع غير موجود")
        db.execute(
            "UPDATE documents SET entity_type = 'pattern_file', entity_id = ?, visibility = ? WHERE id = ?",
            (product_id, "public" if payload.is_preview else "private", payload.document_id),
        )
        cur = db.execute(
            """
            INSERT INTO pattern_files (digital_product_id, document_id, file_label, file_format, version_no, is_preview)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (product_id, payload.document_id, payload.file_label.strip(), payload.file_format.upper(), payload.version_no, 1 if payload.is_preview else 0),
        )
        log_audit(db, admin["id"], None, "PATTERN_FILE_ATTACHED", "digital_product", product_id, payload.file_label)
    return {"id": cur.lastrowid, "message": "تم ربط الملف الفعلي بالمنتج الرقمي بنجاح"}


@router.post("/products/{product_id}/request-access", status_code=status.HTTP_201_CREATED)
def request_digital_product_access(product_id: int, payload: DigitalPurchaseRequest, user: dict = Depends(get_current_user)):
    with get_db() as db:
        dp = db.execute("SELECT * FROM digital_products WHERE id = ? AND status = 'published'", (product_id,)).fetchone()
        if not dp:
            raise HTTPException(status_code=404, detail="المنتج الرقمي غير موجود")
        dup = db.execute(
            "SELECT id, access_status FROM digital_purchases WHERE digital_product_id = ? AND user_id = ?",
            (product_id, user["id"]),
        ).fetchone()
        if dup:
            return {"id": dup["id"], "access_status": dup["access_status"], "message": "يوجد طلب وصول مسجل بالفعل لهذا المنتج"}
        p_status = "granted" if dp["price"] == 0 else "pending_approval"
        p_num = _gen_code("DGP")
        cur = db.execute(
            """
            INSERT INTO digital_purchases (purchase_number, digital_product_id, user_id, org_id, amount_paid, access_status, payment_note)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (p_num, product_id, user["id"], user.get("active_org_id"), 0 if dp["price"] == 0 else dp["price"], p_status, payload.payment_note.strip()),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "DIGITAL_ACCESS_REQUESTED", "digital_product", product_id, p_status)
    return {
        "id": cur.lastrowid,
        "purchase_number": p_num,
        "access_status": p_status,
        "message": "تم منح صلاحية التحميل المجاني" if p_status == "granted" else "تم تسجيل طلب الشراء وسيتم تفعيل الوصول بعد التحقق الإداري",
    }


@router.put("/purchases/{purchase_id}/grant")
def admin_manage_digital_purchase(
    purchase_id: int,
    access_status: Literal["granted", "revoked", "pending_approval"] = Query(...),
    admin: dict = Depends(require_admin),
):
    with get_db() as db:
        p = db.execute("SELECT id FROM digital_purchases WHERE id = ?", (purchase_id,)).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="طلب الشراء غير موجود")
        db.execute(
            "UPDATE digital_purchases SET access_status = ?, approved_by = ? WHERE id = ?",
            (access_status, admin["id"], purchase_id),
        )
        log_audit(db, admin["id"], None, "DIGITAL_PURCHASE_UPDATED", "digital_purchase", purchase_id, access_status)
    return {"message": f"تم تحديث صلاحية الوصول إلى {access_status}"}


@router.get("/purchases")
def list_digital_purchases(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT dp.*, p.title AS product_title, p.code AS product_code, u.full_name, u.email
            FROM digital_purchases dp
            JOIN digital_products p ON p.id = dp.digital_product_id
            JOIN users u ON u.id = dp.user_id
            ORDER BY dp.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]
