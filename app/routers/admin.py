from fastapi import APIRouter, Depends, HTTPException
from app.database import get_db
from app.models import DisputeResolve, OrgVerificationUpdate
from app.security import get_current_user, require_admin
from app.services.audit import log_audit, notify_org_members

router = APIRouter(prefix="/api", tags=["Analytics, Dashboards & Admin"])


@router.get("/dashboard/summary")
def role_dashboard_summary(user: dict = Depends(get_current_user)):
    active_org = user.get("active_org")
    is_admin = user.get("platform_role") == "admin"

    with get_db() as db:
        if is_admin and not active_org:
            role_view = "admin"
        elif is_admin and active_org:
            role_view = "admin"
        elif active_org:
            role_view = active_org["org_type"]
        else:
            role_view = "unassigned"

        org_id = active_org["org_id"] if active_org else None

        if role_view == "admin":
            gmv = db.execute("SELECT COALESCE(SUM(total_amount), 0) AS v FROM orders WHERE status != 'cancelled'").fetchone()["v"]
            rev = db.execute("SELECT COALESCE(SUM(platform_fee_amount), 0) AS v FROM orders WHERE status != 'cancelled'").fetchone()["v"]
            orders_cnt = db.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]
            active_orgs = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1").fetchone()["c"]
            pending_ver = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE verification_status = 'pending'").fetchone()["c"]
            open_disputes = db.execute("SELECT COUNT(*) AS c FROM disputes WHERE status IN ('open', 'under_review')").fetchone()["c"]
            rfq_total = db.execute("SELECT COUNT(*) AS c FROM rfqs").fetchone()["c"]
            rfq_awarded = db.execute("SELECT COUNT(*) AS c FROM rfqs WHERE status = 'awarded'").fetchone()["c"]
            conv_rate = round((rfq_awarded / rfq_total * 100), 1) if rfq_total else 0.0
            return {
                "role_view": "admin",
                "kpis": {
                    "gmv": round(gmv, 2),
                    "platform_revenue": round(rev, 2),
                    "orders_count": orders_cnt,
                    "active_businesses": active_orgs,
                    "pending_verifications": pending_ver,
                    "open_disputes": open_disputes,
                    "rfq_conversion_pct": conv_rate,
                },
            }

        if not org_id:
            return {"role_view": "unassigned", "kpis": {}}

        if role_view in ("buyer", "wholesaler", "retailer", "brand"):
            my_rfqs = db.execute("SELECT COUNT(*) AS c FROM rfqs WHERE buyer_org_id = ?", (org_id,)).fetchone()["c"]
            quotes_rec = db.execute(
                "SELECT COUNT(*) AS c FROM quotations q JOIN rfqs r ON r.id = q.rfq_id WHERE r.buyer_org_id = ?",
                (org_id,),
            ).fetchone()["c"]
            active_orders = db.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE buyer_org_id = ? AND status NOT IN ('completed', 'cancelled')",
                (org_id,),
            ).fetchone()["c"]
            total_spend = db.execute(
                "SELECT COALESCE(SUM(total_amount), 0) AS v FROM orders WHERE buyer_org_id = ? AND status != 'cancelled'",
                (org_id,),
            ).fetchone()["v"]
            pools_joined = db.execute(
                "SELECT COUNT(*) AS c FROM demand_pool_members WHERE org_id = ?", (org_id,)
            ).fetchone()["c"]
            mfg_reqs = db.execute(
                "SELECT COUNT(*) AS c FROM manufacturing_requests WHERE client_org_id = ?", (org_id,)
            ).fetchone()["c"]
            return {
                "role_view": role_view,
                "kpis": {
                    "my_rfqs": my_rfqs,
                    "quotes_received": quotes_rec,
                    "active_orders": active_orders,
                    "total_spend": round(total_spend, 2),
                    "pools_joined": pools_joined,
                    "manufacturing_requests": mfg_reqs,
                },
            }

        if role_view in ("supplier", "service_provider"):
            open_market_rfqs = db.execute(
                "SELECT COUNT(*) AS c FROM rfqs WHERE status IN ('open', 'evaluating') AND buyer_org_id != ?",
                (org_id,),
            ).fetchone()["c"]
            my_quotes = db.execute(
                "SELECT COUNT(*) AS c FROM quotations WHERE supplier_org_id = ?", (org_id,)
            ).fetchone()["c"]
            won_quotes = db.execute(
                "SELECT COUNT(*) AS c FROM quotations WHERE supplier_org_id = ? AND status = 'accepted'", (org_id,)
            ).fetchone()["c"]
            active_orders = db.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE seller_org_id = ? AND status NOT IN ('completed', 'cancelled')",
                (org_id,),
            ).fetchone()["c"]
            sales_vol = db.execute(
                "SELECT COALESCE(SUM(total_amount), 0) AS v FROM orders WHERE seller_org_id = ? AND status != 'cancelled'",
                (org_id,),
            ).fetchone()["v"]
            catalog_cnt = db.execute(
                "SELECT COUNT(*) AS c FROM catalog_items WHERE org_id = ?", (org_id,)
            ).fetchone()["c"]
            return {
                "role_view": "supplier",
                "kpis": {
                    "open_market_rfqs": open_market_rfqs,
                    "submitted_quotes": my_quotes,
                    "won_quotes": won_quotes,
                    "active_orders": active_orders,
                    "sales_volume": round(sales_vol, 2),
                    "catalog_items": catalog_cnt,
                },
            }

        if role_view == "factory":
            fp = db.execute("SELECT * FROM factory_profiles WHERE org_id = ?", (org_id,)).fetchone()
            assigned_mfg = db.execute(
                "SELECT COUNT(*) AS c FROM manufacturing_requests WHERE factory_org_id = ? AND production_stage != 'completed'",
                (org_id,),
            ).fetchone()["c"]
            samples_pending = db.execute(
                "SELECT COUNT(*) AS c FROM manufacturing_requests WHERE factory_org_id = ? AND sample_status IN ('requested', 'revision_requested')",
                (org_id,),
            ).fetchone()["c"]
            completed_mfg = db.execute(
                "SELECT COUNT(*) AS c FROM manufacturing_requests WHERE factory_org_id = ? AND production_stage = 'completed'",
                (org_id,),
            ).fetchone()["c"]
            return {
                "role_view": "factory",
                "kpis": {
                    "available_capacity_pct": fp["available_capacity_pct"] if fp else 50,
                    "daily_capacity_units": fp["daily_capacity_units"] if fp else 500,
                    "active_mfg_jobs": assigned_mfg,
                    "samples_pending": samples_pending,
                    "completed_jobs": completed_mfg,
                },
            }

        if role_view == "carrier":
            assigned_ship = db.execute(
                "SELECT COUNT(*) AS c FROM shipments WHERE carrier_org_id = ? AND status != 'delivered'",
                (org_id,),
            ).fetchone()["c"]
            delivered_ship = db.execute(
                "SELECT COUNT(*) AS c FROM shipments WHERE carrier_org_id = ? AND status = 'delivered'",
                (org_id,),
            ).fetchone()["c"]
            return {
                "role_view": "carrier",
                "kpis": {
                    "active_shipments": assigned_ship,
                    "delivered_shipments": delivered_ship,
                },
            }

    return {"role_view": role_view, "kpis": {}}


@router.get("/admin/analytics")
def admin_analytics(admin: dict = Depends(require_admin)):
    with get_db() as db:
        gmv = db.execute("SELECT COALESCE(SUM(total_amount), 0) AS v FROM orders WHERE status != 'cancelled'").fetchone()["v"]
        revenue = db.execute("SELECT COALESCE(SUM(platform_fee_amount), 0) AS v FROM orders WHERE status != 'cancelled'").fetchone()["v"]
        orders_total = db.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]
        orders_completed = db.execute("SELECT COUNT(*) AS c FROM orders WHERE status = 'completed'").fetchone()["c"]
        active_businesses = db.execute("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1").fetchone()["c"]
        rfq_total = db.execute("SELECT COUNT(*) AS c FROM rfqs").fetchone()["c"]
        rfq_awarded = db.execute("SELECT COUNT(*) AS c FROM rfqs WHERE status = 'awarded'").fetchone()["c"]
        rfq_conversion_pct = round((rfq_awarded / rfq_total * 100), 1) if rfq_total else 0.0

        # Customer retention: buyers with >1 order / total buyers with >=1 order
        buyers_total = db.execute("SELECT COUNT(DISTINCT buyer_org_id) AS c FROM orders").fetchone()["c"]
        repeat_buyers = db.execute(
            "SELECT COUNT(*) AS c FROM (SELECT buyer_org_id FROM orders GROUP BY buyer_org_id HAVING COUNT(*) > 1)"
        ).fetchone()["c"]
        retention_pct = round((repeat_buyers / buyers_total * 100), 1) if buyers_total else 0.0

        supplier_perf = db.execute(
            """
            SELECT o.id, o.name, o.rating_avg, o.rating_count,
                   COUNT(ord.id) AS orders_count,
                   COALESCE(SUM(ord.total_amount), 0) AS total_sales
            FROM organizations o
            LEFT JOIN orders ord ON ord.seller_org_id = o.id AND ord.status != 'cancelled'
            WHERE o.org_type IN ('supplier', 'wholesaler')
            GROUP BY o.id
            ORDER BY total_sales DESC, o.rating_avg DESC
            LIMIT 10
            """
        ).fetchall()

        factory_perf = db.execute(
            """
            SELECT o.id, o.name, o.rating_avg,
                   fp.available_capacity_pct, fp.daily_capacity_units,
                   COUNT(mr.id) AS total_jobs,
                   SUM(CASE WHEN mr.production_stage = 'completed' THEN 1 ELSE 0 END) AS completed_jobs
            FROM organizations o
            LEFT JOIN factory_profiles fp ON fp.org_id = o.id
            LEFT JOIN manufacturing_requests mr ON mr.factory_org_id = o.id
            WHERE o.org_type = 'factory'
            GROUP BY o.id
            ORDER BY completed_jobs DESC, o.rating_avg DESC
            LIMIT 10
            """
        ).fetchall()

        status_breakdown = db.execute(
            "SELECT status, COUNT(*) AS count FROM orders GROUP BY status"
        ).fetchall()

    return {
        "gmv": round(gmv, 2),
        "platform_revenue": round(revenue, 2),
        "orders_total": orders_total,
        "orders_completed": orders_completed,
        "active_businesses": active_businesses,
        "rfq_conversion_pct": rfq_conversion_pct,
        "customer_retention_pct": retention_pct,
        "supplier_performance": [dict(s) for s in supplier_perf],
        "factory_performance": [dict(f) for f in factory_perf],
        "orders_by_status": [dict(b) for b in status_breakdown],
    }


@router.get("/admin/organizations")
def admin_list_organizations(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM organizations ORDER BY (verification_status = 'pending') DESC, id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@router.put("/admin/organizations/{org_id}/verify")
def admin_verify_organization(org_id: int, payload: OrgVerificationUpdate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        org = db.execute("SELECT id, name FROM organizations WHERE id = ?", (org_id,)).fetchone()
        if not org:
            raise HTTPException(status_code=404, detail="المنشأة غير موجودة")
        db.execute(
            """
            UPDATE organizations
            SET verification_status = ?, verified_by = ?, verified_at = datetime('now'), updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.verification_status, admin["id"], org_id),
        )
        notify_org_members(
            db,
            org_id,
            "system",
            "تحديث حالة توثيق المنشأة",
            f"أصبحت حالة توثيق منشأتكم ({org['name']}): {payload.verification_status}",
        )
        log_audit(db, admin["id"], None, "ORG_VERIFICATION_UPDATED", "organization", org_id, payload.verification_status)
    return {"message": f"تم تحديث حالة التوثيق إلى {payload.verification_status}"}


@router.get("/admin/disputes")
def admin_list_disputes(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT d.*, o.order_number, org.name AS opened_by_org_name
            FROM disputes d
            JOIN orders o ON o.id = d.order_id
            JOIN organizations org ON org.id = d.opened_by_org_id
            ORDER BY d.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.put("/admin/disputes/{dispute_id}/resolve")
def admin_resolve_dispute(dispute_id: int, payload: DisputeResolve, admin: dict = Depends(require_admin)):
    with get_db() as db:
        dsp = db.execute("SELECT * FROM disputes WHERE id = ?", (dispute_id,)).fetchone()
        if not dsp:
            raise HTTPException(status_code=404, detail="النزاع غير موجود")
        db.execute(
            """
            UPDATE disputes
            SET status = ?, resolution_notes = ?, resolved_by = ?, resolved_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.resolution_notes, admin["id"], dispute_id),
        )
        if payload.status in ("resolved", "closed"):
            db.execute("UPDATE orders SET status = 'completed', updated_at = datetime('now') WHERE id = ?", (dsp["order_id"],))
        log_audit(db, admin["id"], None, "DISPUTE_RESOLVED", "dispute", dispute_id, payload.status)
    return {"message": "تم تحديث وحفظ قرار النزاع"}


@router.get("/admin/audit-logs")
def admin_audit_logs(
    action: str | None = None,
    entity_type: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
    paginated: bool = False,
    admin: dict = Depends(require_admin),
):
    from app.services.common import normalize_pagination
    from_where = "FROM audit_logs al LEFT JOIN users u ON u.id = al.actor_user_id WHERE 1=1"
    params: list = []
    if action:
        from_where += " AND al.action = ?"
        params.append(action)
    if entity_type:
        from_where += " AND al.entity_type = ?"
        params.append(entity_type)
    select_sql = "SELECT al.*, u.full_name AS actor_name, u.email AS actor_email"
    lim, off = normalize_pagination(limit, offset, default_limit=100)
    with get_db() as db:
        if paginated:
            total = int(db.execute(f"SELECT COUNT(*) AS c {from_where}", params).fetchone()["c"])
            rows = db.execute(f"{select_sql} {from_where} ORDER BY al.id DESC LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
            return {"items": [dict(r) for r in rows], "total": total, "limit": lim, "offset": off}
        rows = db.execute(f"{select_sql} {from_where} ORDER BY al.id DESC LIMIT ? OFFSET ?", [*params, lim, off]).fetchall()
    return [dict(r) for r in rows]


@router.get("/admin/inquiries")
def admin_contact_inquiries(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute("SELECT * FROM contact_inquiries ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]
