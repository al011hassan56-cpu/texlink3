import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from app.database import get_db
from app.models import DemandPoolCreate, DemandPoolJoin
from app.security import assert_org_role, require_active_org
from app.services.audit import log_audit, notify_org_members

router = APIRouter(prefix="/api/demand-pools", tags=["Demand Pool"])


@router.get("")
def list_demand_pools(user: dict = Depends(require_active_org)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT dp.*, o.name AS creator_org_name,
                   (SELECT COUNT(*) FROM demand_pool_members dpm WHERE dpm.pool_id = dp.id) AS members_count
            FROM demand_pools dp
            JOIN organizations o ON o.id = dp.creator_org_id
            ORDER BY dp.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_demand_pool(payload: DemandPoolCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))
    pool_code = f"POOL-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"
    pool_status = "target_reached" if payload.initial_commitment >= payload.target_quantity else "open"

    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO demand_pools (
                pool_code, pool_type, creator_org_id, created_by,
                title, category, specifications, unit, target_quantity,
                current_quantity, estimated_unit_price, deadline_date, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pool_code,
                payload.pool_type,
                org_id,
                user["id"],
                payload.title.strip(),
                payload.category.strip(),
                payload.specifications.strip(),
                payload.unit,
                payload.target_quantity,
                payload.initial_commitment,
                payload.estimated_unit_price,
                payload.deadline_date,
                pool_status,
            ),
        )
        pool_id = cur.lastrowid
        db.execute(
            """
            INSERT INTO demand_pool_members (pool_id, org_id, user_id, committed_quantity, notes)
            VALUES (?, ?, ?, ?, 'العضو المؤسس للتجمع')
            """,
            (pool_id, org_id, user["id"], payload.initial_commitment),
        )
        log_audit(db, user["id"], org_id, "DEMAND_POOL_CREATED", "demand_pool", pool_id, pool_code)
    return {"id": pool_id, "pool_code": pool_code, "message": "تم إنشاء تجمع الطلب الجماعي بنجاح"}


@router.get("/{pool_id}")
def get_demand_pool(pool_id: int, user: dict = Depends(require_active_org)):
    with get_db() as db:
        pool = db.execute(
            """
            SELECT dp.*, o.name AS creator_org_name
            FROM demand_pools dp
            JOIN organizations o ON o.id = dp.creator_org_id
            WHERE dp.id = ?
            """,
            (pool_id,),
        ).fetchone()
        if not pool:
            raise HTTPException(status_code=404, detail="تجمع الطلب غير موجود")
        members = db.execute(
            """
            SELECT dpm.*, o.name AS org_name, o.governorate
            FROM demand_pool_members dpm
            JOIN organizations o ON o.id = dpm.org_id
            WHERE dpm.pool_id = ?
            ORDER BY dpm.id ASC
            """,
            (pool_id,),
        ).fetchall()
    return {"pool": dict(pool), "members": [dict(m) for m in members]}


@router.post("/{pool_id}/join")
def join_demand_pool(pool_id: int, payload: DemandPoolJoin, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))

    with get_db() as db:
        pool = db.execute("SELECT * FROM demand_pools WHERE id = ?", (pool_id,)).fetchone()
        if not pool:
            raise HTTPException(status_code=404, detail="تجمع الطلب غير موجود")
        if pool["status"] not in ("open", "target_reached"):
            raise HTTPException(status_code=400, detail="هذا التجمع مغلق حالياً")

        existing = db.execute(
            "SELECT id FROM demand_pool_members WHERE pool_id = ? AND org_id = ?",
            (pool_id, org_id),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="منشأتك منضمة بالفعل لهذا التجمع")

        db.execute(
            """
            INSERT INTO demand_pool_members (pool_id, org_id, user_id, committed_quantity, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (pool_id, org_id, user["id"], payload.committed_quantity, payload.notes),
        )
        agg = db.execute(
            "SELECT COALESCE(SUM(committed_quantity), 0) AS total_qty FROM demand_pool_members WHERE pool_id = ?",
            (pool_id,),
        ).fetchone()
        new_qty = float(agg["total_qty"])
        new_status = "target_reached" if new_qty >= pool["target_quantity"] else "open"
        db.execute(
            "UPDATE demand_pools SET current_quantity = ?, status = ? WHERE id = ?",
            (new_qty, new_status, pool_id),
        )
        notify_org_members(
            db,
            pool["creator_org_id"],
            "demand_pool",
            f"انضمام عضو جديد لتجمع {pool['pool_code']}",
            f"انضمت {user['active_org']['org_name']} بكمية {payload.committed_quantity} {pool['unit']}",
        )
        log_audit(db, user["id"], org_id, "DEMAND_POOL_JOINED", "demand_pool", pool_id, str(payload.committed_quantity))

    return {"current_quantity": new_qty, "status": new_status, "message": "تم الانضمام للتجمع وتجميع الكمية بنجاح"}


@router.post("/{pool_id}/lock")
def lock_demand_pool(pool_id: int, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        pool = db.execute("SELECT * FROM demand_pools WHERE id = ?", (pool_id,)).fetchone()
        if not pool:
            raise HTTPException(status_code=404, detail="تجمع الطلب غير موجود")
        if pool["creator_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="فقط منشئ التجمع أو مدير النظام يمكنه إغلاق التجمع للتنفيذ")
        db.execute("UPDATE demand_pools SET status = 'locked' WHERE id = ?", (pool_id,))
        log_audit(db, user["id"], org_id, "DEMAND_POOL_LOCKED", "demand_pool", pool_id)
    return {"message": "تم إغلاق التجمع وتثبيت الكميات المجمعة"}
