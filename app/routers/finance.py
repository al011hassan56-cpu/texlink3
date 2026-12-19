from fastapi import APIRouter, Depends, HTTPException
from app.database import get_db
from app.models import FinancialStatusUpdate
from app.security import require_active_org
from app.services.audit import log_audit

router = APIRouter(prefix="/api/finance", tags=["Financial Records (Non-Custodial)"])


@router.get("/records")
def list_financial_records(user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        if user["platform_role"] == "admin":
            rows = db.execute(
                """
                SELECT fr.*, o.order_number, o.title AS order_title,
                       b.name AS buyer_name, s.name AS seller_name
                FROM financial_records fr
                JOIN orders o ON o.id = fr.order_id
                JOIN organizations b ON b.id = fr.buyer_org_id
                JOIN organizations s ON s.id = fr.seller_org_id
                ORDER BY fr.id DESC
                """
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT fr.*, o.order_number, o.title AS order_title,
                       b.name AS buyer_name, s.name AS seller_name
                FROM financial_records fr
                JOIN orders o ON o.id = fr.order_id
                JOIN organizations b ON b.id = fr.buyer_org_id
                JOIN organizations s ON s.id = fr.seller_org_id
                WHERE fr.buyer_org_id = ? OR fr.seller_org_id = ?
                ORDER BY fr.id DESC
                """,
                (org_id, org_id),
            ).fetchall()
    return {
        "custody_notice": "توثق المنصة الفواتير والرسوم الإدارية كسجلات مرجعية فقط؛ تتم التسويات المالية مباشرة بين الأطراف أو عبر مزود دفع مرخص.",
        "records": [dict(r) for r in rows],
    }


@router.put("/records/{record_id}/status")
def update_financial_status(record_id: int, payload: FinancialStatusUpdate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        rec = db.execute("SELECT * FROM financial_records WHERE id = ?", (record_id,)).fetchone()
        if not rec:
            raise HTTPException(status_code=404, detail="السجل المالي غير موجود")
        if user["platform_role"] != "admin" and org_id not in (rec["buyer_org_id"], rec["seller_org_id"]):
            raise HTTPException(status_code=403, detail="غير مصرح لك بتحديث هذا السجل المالي")

        settled_sql = "datetime('now')" if payload.payment_status == "fee_settled" else "settled_at"
        db.execute(
            f"""
            UPDATE financial_records
            SET payment_status = ?,
                payment_method_note = COALESCE(?, payment_method_note),
                settled_at = {settled_sql}
            WHERE id = ?
            """,
            (payload.payment_status, payload.payment_method_note, record_id),
        )
        log_audit(db, user["id"], org_id, "FINANCE_STATUS_UPDATED", "financial_record", record_id, payload.payment_status)
    return {"message": "تم تحديث حالة السجل المالي المرجعي بنجاح"}


@router.get("/summary")
def financial_summary(user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        if user["platform_role"] == "admin":
            row = db.execute(
                """
                SELECT COUNT(*) AS total_records,
                       COALESCE(SUM(gross_amount), 0) AS total_gmv,
                       COALESCE(SUM(platform_fee_amount), 0) AS total_fees,
                       COALESCE(SUM(CASE WHEN payment_status = 'fee_settled' THEN platform_fee_amount ELSE 0 END), 0) AS settled_fees
                FROM financial_records
                """
            ).fetchone()
        else:
            row = db.execute(
                """
                SELECT COUNT(*) AS total_records,
                       COALESCE(SUM(gross_amount), 0) AS total_gmv,
                       COALESCE(SUM(platform_fee_amount), 0) AS total_fees,
                       COALESCE(SUM(CASE WHEN payment_status = 'fee_settled' THEN platform_fee_amount ELSE 0 END), 0) AS settled_fees
                FROM financial_records
                WHERE buyer_org_id = ? OR seller_org_id = ?
                """,
                (org_id, org_id),
            ).fetchone()
    return dict(row)
