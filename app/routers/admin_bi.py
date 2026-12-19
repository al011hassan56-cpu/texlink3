"""COMMAND 08 — Admin Business Intelligence, Date-Filtered Reports & Safe CSV Exports.

Financial Definitions (Strictly Enforced):
- GMV != Revenue
- Revenue != Profit
- Projected profit != Actual profit
- Requested funding != Funded capital
All metrics are computed strictly from real database records (zero fabricated stats).
"""

import csv
import io
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from app.config import settings
from app.database import get_db
from app.security import require_admin
from app.services.common import normalize_pagination

router = APIRouter(prefix="/api/admin/bi", tags=["Admin Business Intelligence"])


def _safe_csv_cell(val) -> str:
    """Prevent CSV formula injection (Excel/Sheets)."""
    if val is None:
        return ""
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _date_clause(col: str, date_from: str | None, date_to: str | None, params: list) -> str:
    clause = ""
    if date_from:
        clause += f" AND substr({col}, 1, 10) >= ?"
        params.append(date_from.strip()[:10])
    if date_to:
        clause += f" AND substr({col}, 1, 10) <= ?"
        params.append(date_to.strip()[:10])
    return clause


@router.get("/report")
def get_bi_report(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    exclude_demo: bool = Query(default=False),
    admin: dict = Depends(require_admin),
):
    with get_db() as db:
        # Entity counts
        u_p: list = []
        u_demo = " AND is_demo = 0" if exclude_demo else ""
        total_users = int(db.execute(f"SELECT COUNT(*) AS c FROM users WHERE 1=1{u_demo}{_date_clause('created_at', date_from, date_to, u_p)}", u_p).fetchone()["c"])

        o_demo = " AND is_demo = 0" if exclude_demo else ""
        active_companies = int(db.execute(f"SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1{o_demo}").fetchone()["c"])
        verified_factories = int(db.execute(f"SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1 AND org_type = 'factory' AND verification_status = 'verified'{o_demo}").fetchone()["c"])
        active_suppliers = int(db.execute(f"SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1 AND org_type IN ('supplier', 'wholesaler'){o_demo}").fetchone()["c"])

        # Orders & GMV / Revenue / Operating Costs
        ord_p: list = []
        ord_dc = _date_clause("created_at", date_from, date_to, ord_p)
        ord_demo = " AND is_demo = 0" if exclude_demo else ""
        ord_agg = db.execute(
            f"""
            SELECT
                COUNT(*) AS total_orders,
                SUM(CASE WHEN status NOT IN ('completed', 'cancelled') THEN 1 ELSE 0 END) AS pending_orders,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_orders,
                COALESCE(SUM(CASE WHEN status != 'cancelled' THEN total_amount ELSE 0 END), 0) AS gmv,
                COALESCE(SUM(CASE WHEN status != 'cancelled' THEN platform_fee_amount ELSE 0 END), 0) AS booked_platform_fees,
                COALESCE(SUM(CASE WHEN payment_status = 'collected' OR status = 'completed' THEN platform_fee_amount ELSE 0 END), 0) AS collected_platform_fees,
                COALESCE(SUM(CASE WHEN status != 'cancelled' THEN collected_amount ELSE 0 END), 0) AS collected_gmv,
                COALESCE(SUM(CASE WHEN status != 'cancelled' THEN estimated_profit ELSE 0 END), 0) AS projected_order_profit
            FROM orders WHERE 1=1{ord_demo}{ord_dc}
            """,
            ord_p,
        ).fetchone()

        fr_p: list = []
        fr_dc = _date_clause("created_at", date_from, date_to, fr_p)
        fr_demo = " AND is_demo = 0" if exclude_demo else ""
        operating_costs = float(db.execute(f"SELECT COALESCE(SUM(direct_cost), 0) AS v FROM financial_records WHERE 1=1{fr_demo}{fr_dc}", fr_p).fetchone()["v"])

        # Affiliate Commissions
        c_p: list = []
        c_dc = _date_clause("created_at", date_from, date_to, c_p)
        c_demo = " AND is_demo = 0" if exclude_demo else ""
        comm_agg = db.execute(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN status = 'pending_collection' THEN commission_amount ELSE 0 END), 0) AS pending_collection,
                COALESCE(SUM(CASE WHEN status IN ('eligible', 'approved') THEN commission_amount ELSE 0 END), 0) AS eligible_approved,
                COALESCE(SUM(CASE WHEN status = 'paid' THEN commission_amount ELSE 0 END), 0) AS paid_commissions
            FROM commissions WHERE 1=1{c_demo}{c_dc}
            """,
            c_p,
        ).fetchone()

        # Financing (strictly separating requested vs funded capital & projected vs actual!)
        fin_p: list = []
        fin_dc = _date_clause("created_at", date_from, date_to, fin_p)
        fin_demo = " AND is_demo = 0" if exclude_demo else ""
        fin_agg = db.execute(
            f"""
            SELECT
                COUNT(*) AS financing_requests,
                COALESCE(SUM(CASE WHEN status != 'rejected' THEN requested_amount ELSE 0 END), 0) AS requested_funding_amount,
                SUM(CASE WHEN status IN ('funded', 'in_execution', 'delivered', 'settled', 'closed') THEN 1 ELSE 0 END) AS funded_orders,
                SUM(CASE WHEN status IN ('funded', 'in_execution', 'delivered') THEN 1 ELSE 0 END) AS outstanding_settlements,
                COALESCE(SUM(CASE WHEN status != 'rejected' THEN (expected_revenue - (total_order_cost + additional_expenses)) ELSE 0 END), 0) AS projected_financing_profit
            FROM financing_requests WHERE 1=1{fin_demo}{fin_dc}
            """,
            fin_p,
        ).fetchone()

        ftx_p: list = []
        ftx_dc = _date_clause("created_at", date_from, date_to, ftx_p)
        funded_capital = float(
            db.execute(
                f"SELECT COALESCE(SUM(amount), 0) AS v FROM financing_transactions WHERE tx_type = 'funding_recorded'{ftx_dc}",
                ftx_p,
            ).fetchone()["v"]
        )

        stl_p: list = []
        stl_dc = _date_clause("created_at", date_from, date_to, stl_p)
        stl_agg = db.execute(
            f"""
            SELECT COUNT(*) AS settled_count,
                   COALESCE(SUM(platform_fee_amount), 0) AS settled_platform_fees,
                   COALESCE(SUM(gross_profit), 0) AS settled_gross_profit
            FROM settlements WHERE status = 'settled'{stl_dc}
            """,
            stl_p,
        ).fetchone()

        # Digital Product Sales
        dp_p: list = []
        dp_dc = _date_clause("created_at", date_from, date_to, dp_p)
        dig_sales = db.execute(
            f"""
            SELECT COUNT(*) AS sales_count,
                   COALESCE(SUM(amount_paid), 0) AS sales_revenue
            FROM digital_purchases WHERE access_status = 'granted' AND amount_paid > 0{dp_dc}
            """,
            dp_p,
        ).fetchone()

        # Affiliate Performance
        aff_totals = db.execute(
            """
            SELECT COUNT(*) AS total_affiliates,
                   COALESCE(SUM(total_clicks), 0) AS total_clicks
            FROM affiliate_accounts
            """
        ).fetchone()
        total_referrals = int(db.execute("SELECT COUNT(*) AS c FROM referrals").fetchone()["c"])
        top_affiliates = [
            dict(r) for r in db.execute(
                """
                SELECT a.id, a.display_name, a.referral_code, a.total_clicks,
                       COUNT(c.id) AS orders_count,
                       COALESCE(SUM(CASE WHEN c.status IN ('approved', 'paid') THEN c.commission_amount ELSE 0 END), 0) AS earned_commissions
                FROM affiliate_accounts a
                LEFT JOIN commissions c ON c.affiliate_id = a.id
                GROUP BY a.id
                ORDER BY earned_commissions DESC, a.total_clicks DESC
                LIMIT 10
                """
            ).fetchall()
        ]

        # Community Activity
        cp_p: list = []
        cp_dc = _date_clause("created_at", date_from, date_to, cp_p)
        comm_posts = int(db.execute(f"SELECT COUNT(*) AS c FROM community_posts WHERE status = 'published'{cp_dc}", cp_p).fetchone()["c"])
        cc_p: list = []
        cc_dc = _date_clause("created_at", date_from, date_to, cc_p)
        comm_comments = int(db.execute(f"SELECT COUNT(*) AS c FROM community_comments WHERE status = 'published'{cc_dc}", cc_p).fetchone()["c"])
        comm_reactions = int(db.execute("SELECT COUNT(*) AS c FROM community_reactions").fetchone()["c"])
        open_reports = int(db.execute("SELECT COUNT(*) AS c FROM community_reports WHERE status = 'open'").fetchone()["c"])
        student_profiles = int(db.execute("SELECT COUNT(*) AS c FROM member_profiles WHERE profile_type IN ('student', 'graduate')").fetchone()["c"])

    # Compute strictly separated financial figures
    gmv = round(float(ord_agg["gmv"] or 0), 2)
    actual_platform_revenue = round(float(ord_agg["collected_platform_fees"] or 0) + float(stl_agg["settled_platform_fees"] or 0) + float(dig_sales["sales_revenue"] or 0), 2)
    commission_expense = round(float(comm_agg["eligible_approved"] or 0) + float(comm_agg["paid_commissions"] or 0), 2)
    recorded_profit = round(actual_platform_revenue - operating_costs - commission_expense, 2)
    projected_profit = round(float(ord_agg["projected_order_profit"] or 0) + float(fin_agg["projected_financing_profit"] or 0), 2)

    return {
        "currency": settings.CURRENCY,
        "filters": {"date_from": date_from, "date_to": date_to, "exclude_demo": exclude_demo},
        "definitions": {
            "gmv_vs_revenue": "GMV ≠ Revenue (قيمة البضائع المباعة تختلف عن إيرادات رسوم المنصة المحصلة فعلياً)",
            "revenue_vs_profit": "Revenue ≠ Profit (الإيرادات تختلف عن صافي الربح بعد خصم التكاليف والعمولات)",
            "projected_vs_actual": "Projected profit ≠ Actual profit (الأرباح التقديرية منفصلة عن الأرباح الفعلية المحققة)",
            "requested_vs_funded": "Requested funding ≠ Funded capital (التمويل المطلوب منفصل عن رأس المال المموّل فعلياً)",
        },
        "metrics": {
            "total_registered_users": total_users,
            "active_companies": active_companies,
            "verified_factories": verified_factories,
            "active_suppliers": active_suppliers,
            "total_orders": int(ord_agg["total_orders"] or 0),
            "pending_orders": int(ord_agg["pending_orders"] or 0),
            "completed_orders": int(ord_agg["completed_orders"] or 0),
            "gmv": gmv,
            "collected_gmv": round(float(ord_agg["collected_gmv"] or 0), 2),
            "booked_platform_fees": round(float(ord_agg["booked_platform_fees"] or 0), 2),
            "actual_platform_revenue": actual_platform_revenue,
            "commission_revenue": round(float(comm_agg["paid_commissions"] or 0), 2),
            "commission_pending_collection": round(float(comm_agg["pending_collection"] or 0), 2),
            "commission_eligible_approved": round(float(comm_agg["eligible_approved"] or 0), 2),
            "operating_costs": round(operating_costs, 2),
            "recorded_profit": recorded_profit,
            "projected_profit": projected_profit,
            "financing_requests": int(fin_agg["financing_requests"] or 0),
            "requested_funding_amount": round(float(fin_agg["requested_funding_amount"] or 0), 2),
            "funded_orders": int(fin_agg["funded_orders"] or 0),
            "funded_capital": round(funded_capital, 2),
            "outstanding_settlements": int(fin_agg["outstanding_settlements"] or 0),
            "settled_financing_count": int(stl_agg["settled_count"] or 0),
            "digital_product_sales_count": int(dig_sales["sales_count"] or 0),
            "digital_product_sales_revenue": round(float(dig_sales["sales_revenue"] or 0), 2),
        },
        "affiliate_performance": {
            "total_affiliates": int(aff_totals["total_affiliates"] or 0),
            "total_clicks": int(aff_totals["total_clicks"] or 0),
            "total_referrals": total_referrals,
            "top_affiliates": top_affiliates,
        },
        "community_activity": {
            "published_posts": comm_posts,
            "published_comments": comm_comments,
            "total_reactions": comm_reactions,
            "open_reports": open_reports,
            "student_graduate_profiles": student_profiles,
        },
    }


@router.get("/transactions")
def list_detailed_transactions(
    q: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    admin: dict = Depends(require_admin),
):
    from_where = """
        FROM financial_records fr
        JOIN orders o ON o.id = fr.order_id
        JOIN organizations b ON b.id = fr.buyer_org_id
        JOIN organizations s ON s.id = fr.seller_org_id
        WHERE 1=1
    """
    params: list = []
    from_where += _date_clause("fr.created_at", date_from, date_to, params)
    if q and q.strip():
        like = f"%{q.strip()}%"
        from_where += " AND (fr.record_number LIKE ? OR fr.invoice_reference LIKE ? OR o.order_number LIKE ? OR b.name LIKE ? OR s.name LIKE ?)"
        params.extend([like, like, like, like, like])
    lim, off = normalize_pagination(limit, offset, default_limit=30)
    with get_db() as db:
        total = int(db.execute(f"SELECT COUNT(*) AS c {from_where}", params).fetchone()["c"])
        rows = db.execute(
            f"""
            SELECT fr.*, o.order_number, o.commercial_stage, b.name AS buyer_name, s.name AS seller_name
            {from_where}
            ORDER BY fr.id DESC LIMIT ? OFFSET ?
            """,
            [*params, lim, off],
        ).fetchall()
    return {"items": [dict(r) for r in rows], "total": total, "limit": lim, "offset": off}


@router.get("/export")
def export_csv_report(
    report_type: Literal["orders", "financing", "commissions", "financial_records", "users", "companies"] = Query(...),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    admin: dict = Depends(require_admin),
):
    params: list = []
    if report_type == "orders":
        sql = f"SELECT order_number, title, category, quantity, unit, total_amount, platform_fee_amount, collected_amount, commercial_stage, payment_status, created_at FROM orders WHERE 1=1{_date_clause('created_at', date_from, date_to, params)} ORDER BY id DESC"
    elif report_type == "financing":
        sql = f"SELECT financing_number, buyer_name, supplier_name, total_order_cost, additional_expenses, expected_revenue, requested_amount, collected_amount, status, created_at FROM financing_requests WHERE 1=1{_date_clause('created_at', date_from, date_to, params)} ORDER BY id DESC"
    elif report_type == "commissions":
        sql = f"SELECT commission_number, affiliate_id, order_id, order_amount, commission_rate, commission_amount, status, created_at FROM commissions WHERE 1=1{_date_clause('created_at', date_from, date_to, params)} ORDER BY id DESC"
    elif report_type == "financial_records":
        sql = f"SELECT record_number, invoice_reference, gross_amount, platform_fee_amount, direct_cost, operational_margin, net_result, payment_status, created_at FROM financial_records WHERE 1=1{_date_clause('created_at', date_from, date_to, params)} ORDER BY id DESC"
    elif report_type == "users":
        sql = f"SELECT id, full_name, email, account_type, governorate, is_verified, is_active, created_at FROM users WHERE 1=1{_date_clause('created_at', date_from, date_to, params)} ORDER BY id DESC"
    elif report_type == "companies":
        sql = f"SELECT id, name, org_type, governorate, country, verification_status, membership_status, moq, rating_avg, created_at FROM organizations WHERE 1=1{_date_clause('created_at', date_from, date_to, params)} ORDER BY id DESC"
    else:
        raise HTTPException(status_code=400, detail="نوع التقرير غير صالح")

    with get_db() as db:
        rows = db.execute(sql, params).fetchall()

    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Arabic Excel compatibility
    writer = csv.writer(buf)
    if rows:
        headers = list(rows[0].keys())
        writer.writerow(headers)
        for r in rows:
            writer.writerow([_safe_csv_cell(r[h]) for h in headers])
    else:
        writer.writerow(["لا توجد بيانات مطابقة للفترة المحددة"])

    buf.seek(0)
    filename = f"texlink_{report_type}_report.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
