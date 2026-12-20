import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from app.database import get_db
from app.models import (
    FactoryProfileUpsert,
    ManufacturingRequestCreate,
    ProductionUpdateCreate,
    QCInspectionCreate,
    SampleReviewRequest,
    SampleSubmitRequest,
)
from app.security import assert_org_role, require_active_org
from app.services.audit import log_audit, notify_org_members

router = APIRouter(prefix="/api/manufacturing", tags=["Manufacturing Network"])


def _gen_mfg_code() -> str:
    return f"MFG-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


@router.get("/factories")
def list_factories():
    with get_db() as db:
        rows = db.execute(
            """
            SELECT o.id AS org_id, o.name, o.governorate, o.city, o.verification_status,
                   o.rating_avg, o.rating_count, o.specialties AS org_specialties,
                   fp.production_lines, fp.total_machines, fp.daily_capacity_units,
                   fp.available_capacity_pct, fp.min_order_qty, fp.specialties,
                   fp.certifications, fp.sample_lead_days, fp.bulk_lead_days
            FROM organizations o
            LEFT JOIN factory_profiles fp ON fp.org_id = o.id
            WHERE o.is_active = 1 AND o.org_type = 'factory'
            ORDER BY (o.verification_status = 'verified') DESC, fp.available_capacity_pct DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.put("/factory-profile")
def upsert_factory_profile(payload: FactoryProfileUpsert, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    if user["active_org"]["org_type"] != "factory" and user["platform_role"] != "admin":
        raise HTTPException(status_code=403, detail="هذه الصفحة مخصصة للمصانع المسجلة")
    assert_org_role(user, org_id, ("owner", "manager"))

    with get_db() as db:
        existing = db.execute("SELECT id FROM factory_profiles WHERE org_id = ?", (org_id,)).fetchone()
        if existing:
            db.execute(
                """
                UPDATE factory_profiles
                SET production_lines = ?, total_machines = ?, daily_capacity_units = ?,
                    available_capacity_pct = ?, min_order_qty = ?, specialties = ?,
                    certifications = ?, sample_lead_days = ?, bulk_lead_days = ?,
                    updated_at = datetime('now')
                WHERE org_id = ?
                """,
                (
                    payload.production_lines,
                    payload.total_machines,
                    payload.daily_capacity_units,
                    payload.available_capacity_pct,
                    payload.min_order_qty,
                    payload.specialties,
                    payload.certifications,
                    payload.sample_lead_days,
                    payload.bulk_lead_days,
                    org_id,
                ),
            )
        else:
            db.execute(
                """
                INSERT INTO factory_profiles (
                    org_id, production_lines, total_machines, daily_capacity_units,
                    available_capacity_pct, min_order_qty, specialties,
                    certifications, sample_lead_days, bulk_lead_days
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    org_id,
                    payload.production_lines,
                    payload.total_machines,
                    payload.daily_capacity_units,
                    payload.available_capacity_pct,
                    payload.min_order_qty,
                    payload.specialties,
                    payload.certifications,
                    payload.sample_lead_days,
                    payload.bulk_lead_days,
                ),
            )
        log_audit(db, user["id"], org_id, "FACTORY_PROFILE_UPDATED", "factory_profile", org_id)
    return {"message": "تم تحديث ملف المصنع والطاقة الإنتاجية بنجاح"}


@router.get("/requests")
def list_manufacturing_requests(user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    org_type = user["active_org"]["org_type"]
    with get_db() as db:
        if user["platform_role"] == "admin":
            rows = db.execute(
                """
                SELECT mr.*, c.name AS client_name, f.name AS factory_name
                FROM manufacturing_requests mr
                JOIN organizations c ON c.id = mr.client_org_id
                LEFT JOIN organizations f ON f.id = mr.factory_org_id
                ORDER BY mr.id DESC
                """
            ).fetchall()
        elif org_type == "factory":
            rows = db.execute(
                """
                SELECT mr.*, c.name AS client_name, f.name AS factory_name
                FROM manufacturing_requests mr
                JOIN organizations c ON c.id = mr.client_org_id
                LEFT JOIN organizations f ON f.id = mr.factory_org_id
                WHERE mr.factory_org_id = ? OR mr.factory_org_id IS NULL
                ORDER BY mr.id DESC
                """,
                (org_id,),
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT mr.*, c.name AS client_name, f.name AS factory_name
                FROM manufacturing_requests mr
                JOIN organizations c ON c.id = mr.client_org_id
                LEFT JOIN organizations f ON f.id = mr.factory_org_id
                WHERE mr.client_org_id = ?
                ORDER BY mr.id DESC
                """,
                (org_id,),
            ).fetchall()
    return [dict(r) for r in rows]


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_manufacturing_request(payload: ManufacturingRequestCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    assert_org_role(user, org_id, ("owner", "manager", "operator"))
    mfg_number = _gen_mfg_code()
    stage = "assigned" if payload.factory_org_id else "pending_assignment"
    sample_status = "requested" if payload.sample_required else "not_started"

    with get_db() as db:
        if payload.factory_org_id:
            fac = db.execute(
                "SELECT id FROM organizations WHERE id = ? AND org_type = 'factory'",
                (payload.factory_org_id,),
            ).fetchone()
            if not fac:
                raise HTTPException(status_code=404, detail="المصنع المحدد غير موجود")

        cur = db.execute(
            """
            INSERT INTO manufacturing_requests (
                mfg_number, client_org_id, factory_org_id, created_by,
                title, garment_type, fabric_spec, quantity,
                target_price_per_unit, sample_required, sample_status,
                production_stage, due_date, notes,
                service_mode, colors_spec, sizes_spec, target_delivery_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mfg_number,
                org_id,
                payload.factory_org_id,
                user["id"],
                payload.title.strip(),
                payload.garment_type.strip(),
                payload.fabric_spec.strip(),
                payload.quantity,
                payload.target_price_per_unit,
                1 if payload.sample_required else 0,
                sample_status,
                stage,
                payload.due_date,
                payload.notes,
                payload.service_mode,
                payload.colors_spec.strip(),
                payload.sizes_spec.strip(),
                payload.target_delivery_date or payload.due_date,
            ),
        )
        req_id = cur.lastrowid
        if payload.factory_org_id:
            notify_org_members(
                db,
                payload.factory_org_id,
                "manufacturing",
                f"طلب تصنيع جديد ({mfg_number})",
                f"تم إسناد طلب تصنيع: {payload.title} ({payload.quantity} قطعة)",
                link_target=f"#manufacturing/{req_id}",
            )
        log_audit(db, user["id"], org_id, "MFG_REQUEST_CREATED", "manufacturing_request", req_id, mfg_number)
    return {"id": req_id, "mfg_number": mfg_number, "message": "تم إنشاء طلب التصنيع بنجاح"}


@router.post("/requests/{req_id}/assign/{factory_org_id}")
def assign_factory(req_id: int, factory_org_id: int, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        req = db.execute("SELECT * FROM manufacturing_requests WHERE id = ?", (req_id,)).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="طلب التصنيع غير موجود")
        if req["client_org_id"] != org_id and factory_org_id != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="غير مصرح لك بإسناد هذا الطلب")

        fac = db.execute("SELECT id, name FROM organizations WHERE id = ? AND org_type = 'factory'", (factory_org_id,)).fetchone()
        if not fac:
            raise HTTPException(status_code=404, detail="المصنع غير موجود")

        db.execute(
            """
            UPDATE manufacturing_requests
            SET factory_org_id = ?, production_stage = 'assigned', updated_at = datetime('now')
            WHERE id = ?
            """,
            (factory_org_id, req_id),
        )
        notify_org_members(
            db,
            req["client_org_id"],
            "manufacturing",
            f"تم إسناد طلب التصنيع {req['mfg_number']}",
            f"تولى مصنع {fac['name']} تنفيذ طلب التصنيع",
        )
        log_audit(db, user["id"], org_id, "MFG_FACTORY_ASSIGNED", "manufacturing_request", req_id, str(factory_org_id))
    return {"message": f"تم إسناد الطلب إلى {fac['name']}"}


@router.post("/requests/{req_id}/samples")
def submit_sample(req_id: int, payload: SampleSubmitRequest, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        req = db.execute("SELECT * FROM manufacturing_requests WHERE id = ?", (req_id,)).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="طلب التصنيع غير موجود")
        if req["factory_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="فقط المصنع المسند له الطلب يمكنه رفع العينة")

        ver_row = db.execute(
            "SELECT COALESCE(MAX(version_no), 0) AS max_v FROM sample_approvals WHERE manufacturing_request_id = ?",
            (req_id,),
        ).fetchone()
        next_v = ver_row["max_v"] + 1
        db.execute(
            """
            INSERT INTO sample_approvals (manufacturing_request_id, submitted_by_org_id, version_no, status, factory_notes)
            VALUES (?, ?, ?, 'submitted', ?)
            """,
            (req_id, org_id, next_v, payload.factory_notes),
        )
        db.execute(
            "UPDATE manufacturing_requests SET sample_status = 'submitted', updated_at = datetime('now') WHERE id = ?",
            (req_id,),
        )
        notify_org_members(
            db,
            req["client_org_id"],
            "manufacturing",
            f"عينة جاهزة للاعتماد ({req['mfg_number']})",
            f"رفع المصنع العينة رقم {next_v} للمراجعة والاعتماد",
        )
        log_audit(db, user["id"], org_id, "SAMPLE_SUBMITTED", "manufacturing_request", req_id, f"v{next_v}")
    return {"version": next_v, "message": "تم إرسال العينة للاعتماد"}


@router.post("/requests/{req_id}/samples/review")
def review_sample(req_id: int, payload: SampleReviewRequest, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        req = db.execute("SELECT * FROM manufacturing_requests WHERE id = ?", (req_id,)).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="طلب التصنيع غير موجود")
        if req["client_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="فقط العميل صاحب الطلب يمكنه اعتماد العينة")

        latest = db.execute(
            "SELECT * FROM sample_approvals WHERE manufacturing_request_id = ? ORDER BY id DESC LIMIT 1",
            (req_id,),
        ).fetchone()
        if not latest:
            raise HTTPException(status_code=400, detail="لا توجد عينة مقدمة للمراجعة")

        db.execute(
            """
            UPDATE sample_approvals
            SET status = ?, client_feedback = ?, reviewed_by = ?, reviewed_at = datetime('now')
            WHERE id = ?
            """,
            (payload.decision, payload.client_feedback, user["id"], latest["id"]),
        )
        db.execute(
            "UPDATE manufacturing_requests SET sample_status = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.decision, req_id),
        )
        if req["factory_org_id"]:
            notify_org_members(
                db,
                req["factory_org_id"],
                "manufacturing",
                f"قرار العينة لطلب {req['mfg_number']}",
                "تم اعتماد العينة وبدء الإنتاج" if payload.decision == "approved" else f"مطلوب تعديل العينة: {payload.client_feedback}",
            )
        log_audit(db, user["id"], org_id, "SAMPLE_REVIEWED", "manufacturing_request", req_id, payload.decision)
    return {"decision": payload.decision, "message": "تم تسجيل قرار مراجعة العينة"}


@router.post("/requests/{req_id}/progress")
def log_production_progress(req_id: int, payload: ProductionUpdateCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        req = db.execute("SELECT * FROM manufacturing_requests WHERE id = ?", (req_id,)).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="طلب التصنيع غير موجود")
        if req["factory_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="فقط المصنع المسند يمكنه تحديث مراحل الإنتاج")

        db.execute(
            """
            INSERT INTO production_updates (manufacturing_request_id, stage, progress_pct, units_completed, notes, logged_by)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (req_id, payload.stage, payload.progress_pct, payload.units_completed, payload.notes, user["id"]),
        )
        db.execute(
            "UPDATE manufacturing_requests SET production_stage = ?, progress_pct = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.stage, payload.progress_pct, req_id),
        )
        notify_org_members(
            db,
            req["client_org_id"],
            "manufacturing",
            f"تحديث إنتاج {req['mfg_number']}",
            f"المرحلة الحالية: {payload.stage} ({payload.progress_pct}%)",
        )
        log_audit(db, user["id"], org_id, "PRODUCTION_UPDATED", "manufacturing_request", req_id, f"{payload.stage}:{payload.progress_pct}%")
    return {"message": "تم تحديث حالة الإنتاج بنجاح"}


@router.post("/requests/{req_id}/qc")
def record_qc_inspection(req_id: int, payload: QCInspectionCreate, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        req = db.execute("SELECT * FROM manufacturing_requests WHERE id = ?", (req_id,)).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="طلب التصنيع غير موجود")
        if req["factory_org_id"] != org_id and req["client_org_id"] != org_id and user["platform_role"] != "admin":
            raise HTTPException(status_code=403, detail="غير مصرح لك بتسجيل فحص الجودة لهذا الطلب")

        db.execute(
            """
            INSERT INTO qc_inspections (
                manufacturing_request_id, inspector_org_id, inspected_by,
                sample_size, defects_found, result, report_notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (req_id, org_id, user["id"], payload.sample_size, payload.defects_found, payload.result, payload.report_notes),
        )
        new_stage = "completed" if payload.result == "passed" else "qc_inspection"
        new_pct = 100 if payload.result == "passed" else req["progress_pct"]
        db.execute(
            "UPDATE manufacturing_requests SET production_stage = ?, progress_pct = ?, updated_at = datetime('now') WHERE id = ?",
            (new_stage, new_pct, req_id),
        )
        log_audit(db, user["id"], org_id, "QC_RECORDED", "manufacturing_request", req_id, payload.result)
    return {"result": payload.result, "message": "تم تسجيل تقرير فحص الجودة بنجاح"}


@router.get("/requests/{req_id}/details")
def get_manufacturing_details(req_id: int, user: dict = Depends(require_active_org)):
    org_id = user["active_org"]["org_id"]
    with get_db() as db:
        req = db.execute(
            """
            SELECT mr.*, c.name AS client_name, f.name AS factory_name
            FROM manufacturing_requests mr
            JOIN organizations c ON c.id = mr.client_org_id
            LEFT JOIN organizations f ON f.id = mr.factory_org_id
            WHERE mr.id = ?
            """,
            (req_id,),
        ).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="طلب التصنيع غير موجود")
        if (
            req["client_org_id"] != org_id
            and req["factory_org_id"] not in (None, org_id)
            and user["platform_role"] != "admin"
        ):
            raise HTTPException(status_code=403, detail="غير مصرح لك بعرض هذا الطلب")

        samples = db.execute(
            "SELECT * FROM sample_approvals WHERE manufacturing_request_id = ? ORDER BY id DESC", (req_id,)
        ).fetchall()
        updates = db.execute(
            "SELECT * FROM production_updates WHERE manufacturing_request_id = ? ORDER BY id DESC", (req_id,)
        ).fetchall()
        qcs = db.execute(
            "SELECT * FROM qc_inspections WHERE manufacturing_request_id = ? ORDER BY id DESC", (req_id,)
        ).fetchall()

    return {
        "request": dict(req),
        "samples": [dict(s) for s in samples],
        "updates": [dict(u) for u in updates],
        "qc_inspections": [dict(q) for q in qcs],
    }
