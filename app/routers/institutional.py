import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.config import settings
from app.database import get_db
from app.models import (
    CommercialProposalCreate,
    InternalTaskCreate,
    InternalTaskUpdate,
    ProposalClientDecision,
    ServiceRequestScopeUpdate,
)
from app.security import get_current_user, require_admin
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/institutional", tags=["Institutional Operations & Client Journey"])


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


def _assert_sr_access(user: dict, sr: dict) -> None:
    if user.get("platform_role") == "admin":
        return
    uid = user["id"]
    oid = user.get("active_org_id")
    email = (user.get("email") or "").lower()
    if sr["client_user_id"] == uid:
        return
    if oid and sr["client_org_id"] == oid:
        return
    if email and (sr["contact_email"] or "").lower() == email:
        return
    raise HTTPException(status_code=403, detail="غير مصرح لك بالوصول إلى طلب الخدمة هذا (RLS)")


@router.get("/service-requests")
def list_service_requests(
    business_unit: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    user: dict = Depends(get_current_user),
):
    sql = "SELECT * FROM service_requests WHERE 1=1"
    params: list = []

    if user.get("platform_role") != "admin":
        oid = user.get("active_org_id") or -1
        u_email = (user.get("email") or "").strip().lower()
        if u_email:
            sql += " AND (client_user_id = ? OR client_org_id = ? OR LOWER(contact_email) = ?)"
            params.extend([user["id"], oid, u_email])
        else:
            sql += " AND (client_user_id = ? OR client_org_id = ?)"
            params.extend([user["id"], oid])

    if business_unit:
        sql += " AND business_unit = ?"
        params.append(business_unit)
    if status_filter:
        sql += " AND status = ?"
        params.append(status_filter)

    sql += " ORDER BY id DESC"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d.get("attachment_doc_id") and user.get("platform_role") == "admin":
            d["attachment_url"] = f"/api/documents/{d['attachment_doc_id']}/download"
        else:
            d["attachment_url"] = ""
        out.append(d)
    return out


@router.get("/service-requests/{req_id}")
def get_service_request_detail(req_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        sr = db.execute("SELECT * FROM service_requests WHERE id = ?", (req_id,)).fetchone()
        if not sr:
            raise HTTPException(status_code=404, detail="طلب الخدمة غير موجود")
        _assert_sr_access(user, dict(sr))

        proposals = db.execute(
            "SELECT * FROM commercial_proposals WHERE service_request_id = ? ORDER BY id DESC",
            (req_id,),
        ).fetchall()
        contracts = db.execute(
            "SELECT * FROM contracts WHERE service_request_id = ? ORDER BY id DESC",
            (req_id,),
        ).fetchall()
        linked_order = None
        if sr["linked_order_id"]:
            ord_row = db.execute("SELECT * FROM orders WHERE id = ?", (sr["linked_order_id"],)).fetchone()
            linked_order = dict(ord_row) if ord_row else None

        fin_row = db.execute(
            "SELECT * FROM financial_records WHERE service_request_id = ? ORDER BY id DESC LIMIT 1",
            (req_id,),
        ).fetchone()

        tasks = []
        if user.get("platform_role") == "admin":
            tasks = [
                dict(t)
                for t in db.execute(
                    "SELECT * FROM internal_tasks WHERE service_request_id = ? ORDER BY id DESC",
                    (req_id,),
                ).fetchall()
            ]

    return {
        "service_request": dict(sr),
        "proposals": [dict(p) for p in proposals],
        "contracts": [dict(c) for c in contracts],
        "linked_order": linked_order,
        "financial_record": dict(fin_row) if fin_row else None,
        "internal_tasks": tasks,
    }


@router.put("/service-requests/{req_id}/scope")
def review_and_scope_service_request(
    req_id: int,
    payload: ServiceRequestScopeUpdate,
    admin: dict = Depends(require_admin),
):
    with get_db() as db:
        sr = db.execute("SELECT * FROM service_requests WHERE id = ?", (req_id,)).fetchone()
        if not sr:
            raise HTTPException(status_code=404, detail="طلب الخدمة غير موجود")

        db.execute(
            """
            UPDATE service_requests
            SET status = ?, scope_summary = ?, assigned_owner_id = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.scope_summary.strip(), admin["id"], req_id),
        )
        if sr["client_user_id"]:
            notify_user(
                db,
                sr["client_user_id"],
                "service_request",
                f"تحديث مراجعة الطلب {sr['request_number']}",
                f"تم تحديث حالة الطلب إلى ({payload.status}): {payload.scope_summary[:120]}",
                org_id=sr["client_org_id"],
            )
        log_audit(db, admin["id"], None, "SERVICE_REQUEST_SCOPED", "service_request", req_id, payload.status)
    return {"status": payload.status, "message": "تم حفظ نطاق الخدمة وحالة المراجعة"}


@router.post("/service-requests/{req_id}/proposals", status_code=status.HTTP_201_CREATED)
def create_commercial_proposal(
    req_id: int,
    payload: CommercialProposalCreate,
    admin: dict = Depends(require_admin),
):
    with get_db() as db:
        sr = db.execute("SELECT * FROM service_requests WHERE id = ?", (req_id,)).fetchone()
        if not sr:
            raise HTTPException(status_code=404, detail="طلب الخدمة غير موجود")

        proposal_number = _gen_code("PRP")
        cur = db.execute(
            """
            INSERT INTO commercial_proposals (
                proposal_number, service_request_id, prepared_by,
                scope_of_work, deliverables, total_amount, estimated_cost,
                lead_time_days, payment_terms, valid_until, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'sent')
            """,
            (
                proposal_number,
                req_id,
                admin["id"],
                payload.scope_of_work.strip(),
                payload.deliverables.strip(),
                payload.total_amount,
                payload.estimated_cost,
                payload.lead_time_days,
                payload.payment_terms.strip(),
                payload.valid_until,
            ),
        )
        prop_id = cur.lastrowid
        db.execute(
            "UPDATE service_requests SET status = 'proposal_sent', updated_at = datetime('now') WHERE id = ?",
            (req_id,),
        )
        if sr["client_user_id"]:
            notify_user(
                db,
                sr["client_user_id"],
                "service_request",
                f"عرض تجاري رسمي لطلبك {sr['request_number']}",
                f"أصدر فريق TEXLINK العرض التجاري {proposal_number} بقيمة {payload.total_amount:,.2f} ج.م",
                org_id=sr["client_org_id"],
            )
        log_audit(db, admin["id"], None, "COMMERCIAL_PROPOSAL_SENT", "commercial_proposal", prop_id, proposal_number)

    return {"id": prop_id, "proposal_number": proposal_number, "message": "تم إرسال العرض التجاري الرسمي للعميل"}


@router.post("/proposals/{proposal_id}/decide")
def decide_commercial_proposal(
    proposal_id: int,
    payload: ProposalClientDecision,
    user: dict = Depends(get_current_user),
):
    with get_db() as db:
        prop = db.execute("SELECT * FROM commercial_proposals WHERE id = ?", (proposal_id,)).fetchone()
        if not prop:
            raise HTTPException(status_code=404, detail="العرض التجاري غير موجود")

        sr = db.execute("SELECT * FROM service_requests WHERE id = ?", (prop["service_request_id"],)).fetchone()
        _assert_sr_access(user, dict(sr))

        if prop["status"] == "approved":
            raise HTTPException(status_code=400, detail="تم اعتماد هذا العرض بالفعل")

        db.execute(
            """
            UPDATE commercial_proposals
            SET status = ?, client_notes = ?, approved_by = ?, approved_at = datetime('now')
            WHERE id = ?
            """,
            (payload.decision, payload.client_notes.strip(), user["id"], proposal_id),
        )

        if payload.decision != "approved":
            new_sr_status = "under_review" if payload.decision == "revision_requested" else "rejected"
            db.execute(
                "UPDATE service_requests SET status = ?, updated_at = datetime('now') WHERE id = ?",
                (new_sr_status, sr["id"]),
            )
            log_audit(db, user["id"], user.get("active_org_id"), "PROPOSAL_DECISION", "commercial_proposal", proposal_id, payload.decision)
            return {"decision": payload.decision, "message": "تم تسجيل رد العميل على العرض التجاري"}

        # Approved -> Create Contract + Execution Order + Financial Cost/Revenue Record
        contract_number = _gen_code("CNT")
        client_org_id = sr["client_org_id"] or user.get("active_org_id")
        cnt_cur = db.execute(
            """
            INSERT INTO contracts (
                contract_number, service_request_id, proposal_id, client_org_id,
                title, terms_summary, contract_value, status, signed_by_client, signed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, datetime('now'))
            """,
            (
                contract_number,
                sr["id"],
                proposal_id,
                client_org_id,
                f"عقد تنفيذ: {sr['title']}",
                f"{prop['scope_of_work']} | شروط الدفع: {prop['payment_terms']}",
                prop["total_amount"],
                user["id"],
            ),
        )
        contract_id = cnt_cur.lastrowid

        # Determine institutional buyer/seller org references for Execution Order
        # If client has no org yet, use first active admin/institutional org or require org
        buyer_org = client_org_id
        seller_org_row = db.execute(
            "SELECT id FROM organizations WHERE is_active = 1 ORDER BY id ASC LIMIT 1"
        ).fetchone()
        seller_org = seller_org_row["id"] if seller_org_row else buyer_org
        if not buyer_org:
            buyer_org = seller_org

        order_number = _gen_code("EXE")
        qty = float(sr["quantity"] or 1)
        unit_price = round(float(prop["total_amount"]) / qty, 2)
        fee_rate = settings.PLATFORM_FEE_RATE
        fee_amount = round(float(prop["total_amount"]) * fee_rate, 2)

        ord_cur = db.execute(
            """
            INSERT INTO orders (
                order_number, buyer_org_id, seller_org_id,
                title, category, quantity, unit, unit_price,
                subtotal_amount, platform_fee_rate, platform_fee_amount, total_amount,
                delivery_governorate, status, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                order_number,
                buyer_org,
                seller_org,
                sr["title"],
                sr["business_unit"],
                qty,
                sr["unit"] or "قطعة",
                unit_price,
                prop["total_amount"],
                fee_rate,
                fee_amount,
                prop["total_amount"],
                sr["governorate"],
                user["id"],
            ),
        )
        order_id = ord_cur.lastrowid

        db.execute(
            """
            INSERT INTO order_events (order_id, event_type, description, actor_user_id, actor_org_id)
            VALUES (?, 'EXECUTION_STARTED_FROM_CONTRACT', ?, ?, ?)
            """,
            (
                order_id,
                f"اعتماد العرض {prop['proposal_number']} وتوقيع العقد {contract_number} وفتح ملف التنفيذ",
                user["id"],
                buyer_org,
            ),
        )

        # Financial Cost & Revenue Record
        rec_number = _gen_code("FIN")
        inv_ref = _gen_code("INV")
        direct_cost = float(prop["estimated_cost"] or 0)
        op_margin = round(float(prop["total_amount"]) - direct_cost, 2)
        db.execute(
            """
            INSERT INTO financial_records (
                record_number, order_id, service_request_id, buyer_org_id, seller_org_id,
                invoice_reference, gross_amount, platform_fee_amount,
                net_seller_reference, direct_cost, operational_margin, net_result, payment_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'invoiced')
            """,
            (
                rec_number,
                order_id,
                sr["id"],
                buyer_org,
                seller_org,
                inv_ref,
                prop["total_amount"],
                fee_amount,
                round(float(prop["total_amount"]) - fee_amount, 2),
                direct_cost,
                op_margin,
                op_margin,
            ),
        )

        db.execute(
            """
            UPDATE service_requests
            SET status = 'in_execution', linked_order_id = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (order_id, sr["id"]),
        )
        log_audit(db, user["id"], buyer_org, "PROPOSAL_APPROVED_EXECUTION_OPENED", "contract", contract_id, contract_number)

    return {
        "decision": "approved",
        "contract_id": contract_id,
        "contract_number": contract_number,
        "order_id": order_id,
        "order_number": order_number,
        "message": "تم اعتماد العرض وتوقيع العقد وفتح ملف التنفيذ بنجاح",
    }


@router.post("/service-requests/{req_id}/complete")
def complete_service_execution(req_id: int, admin: dict = Depends(require_admin)):
    with get_db() as db:
        sr = db.execute("SELECT * FROM service_requests WHERE id = ?", (req_id,)).fetchone()
        if not sr:
            raise HTTPException(status_code=404, detail="طلب الخدمة غير موجود")

        db.execute(
            "UPDATE service_requests SET status = 'closed', updated_at = datetime('now') WHERE id = ?",
            (req_id,),
        )
        db.execute("UPDATE contracts SET status = 'completed' WHERE service_request_id = ?", (req_id,))
        if sr["linked_order_id"]:
            db.execute("UPDATE orders SET status = 'completed', updated_at = datetime('now') WHERE id = ?", (sr["linked_order_id"],))
            db.execute(
                """
                INSERT INTO order_events (order_id, event_type, description, actor_user_id)
                VALUES (?, 'EXECUTION_CLOSED', 'تم توثيق التسليم النهائي وإغلاق ملف التنفيذ المؤسسي', ?)
                """,
                (sr["linked_order_id"], admin["id"]),
            )
        db.execute(
            "UPDATE financial_records SET payment_status = 'fee_settled', settled_at = datetime('now') WHERE service_request_id = ?",
            (req_id,),
        )
        if sr["client_user_id"]:
            notify_user(
                db,
                sr["client_user_id"],
                "service_request",
                f"إغلاق ملف التنفيذ {sr['request_number']}",
                "تم توثيق التسليم وإغلاق العملية بنجاح.",
                org_id=sr["client_org_id"],
            )
        log_audit(db, admin["id"], None, "SERVICE_EXECUTION_CLOSED", "service_request", req_id)
    return {"status": "closed", "message": "تم توثيق التسليم وإغلاق العملية وتسوية السجل المالي"}


@router.get("/contracts")
def list_contracts(user: dict = Depends(get_current_user)):
    with get_db() as db:
        if user.get("platform_role") == "admin":
            rows = db.execute(
                """
                SELECT c.*, sr.request_number, sr.business_unit, sr.contact_name
                FROM contracts c
                JOIN service_requests sr ON sr.id = c.service_request_id
                ORDER BY c.id DESC
                """
            ).fetchall()
        else:
            oid = user.get("active_org_id") or -1
            rows = db.execute(
                """
                SELECT c.*, sr.request_number, sr.business_unit, sr.contact_name
                FROM contracts c
                JOIN service_requests sr ON sr.id = c.service_request_id
                WHERE c.client_org_id = ? OR sr.client_user_id = ?
                ORDER BY c.id DESC
                """,
                (oid, user["id"]),
            ).fetchall()
    return [dict(r) for r in rows]


@router.get("/tasks")
def list_internal_tasks(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT it.*, sr.request_number, o.order_number
            FROM internal_tasks it
            LEFT JOIN service_requests sr ON sr.id = it.service_request_id
            LEFT JOIN orders o ON o.id = it.order_id
            ORDER BY it.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_internal_task(payload: InternalTaskCreate, admin: dict = Depends(require_admin)):
    approval_status = "pending" if payload.requires_approval else "none"
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO internal_tasks (
                service_request_id, order_id, title, department,
                assigned_to_user_id, requires_approval, approval_status, due_date, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.service_request_id,
                payload.order_id,
                payload.title.strip(),
                payload.department,
                admin["id"],
                1 if payload.requires_approval else 0,
                approval_status,
                payload.due_date,
                payload.notes,
            ),
        )
        log_audit(db, admin["id"], None, "INTERNAL_TASK_CREATED", "internal_task", cur.lastrowid, payload.title)
    return {"id": cur.lastrowid, "message": "تمت إضافة المهمة الداخلية"}


@router.put("/tasks/{task_id}")
def update_internal_task(task_id: int, payload: InternalTaskUpdate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        t = db.execute("SELECT id FROM internal_tasks WHERE id = ?", (task_id,)).fetchone()
        if not t:
            raise HTTPException(status_code=404, detail="المهمة غير موجودة")
        db.execute(
            """
            UPDATE internal_tasks
            SET status = COALESCE(?, status),
                approval_status = COALESCE(?, approval_status),
                notes = COALESCE(?, notes),
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.approval_status, payload.notes, task_id),
        )
        log_audit(db, admin["id"], None, "INTERNAL_TASK_UPDATED", "internal_task", task_id)
    return {"message": "تم تحديث المهمة الداخلية"}
