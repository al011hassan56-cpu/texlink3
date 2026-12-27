"""TEXLINK 4.0 Master Product Router.

Adds:
- Industry Events & Registrations
- Polls inside Social Feed posts
- User Blocking & Unified Reports / Moderation Queue
- Admin User Management (suspend / restore)
- Discovery-only Business Inquiries (no payments, wallets, or production execution)
- Service Listings Directory
- Unified Search across all 9 entity types (Arabic + English)
- Onboarding, Language (AR/EN), Privacy Settings & Deletion Request
- Company Dashboard (profile, listings, team, inquiries — zero deal execution)
"""

import json
import re
import secrets
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import assert_org_role, get_current_user, is_admin_user, optional_current_user, require_admin
from app.services.audit import log_audit, notify_org_members, notify_user

router = APIRouter(prefix="/api/v4", tags=["TEXLINK 4.0 Master Modules"])


def _slugify(text: str, prefix: str = "ev") -> str:
    clean = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "-", (text or "").strip().lower()).strip("-")
    return f"{(clean or prefix)[:40]}-{secrets.token_hex(3)}"


def _safe_url(url: str) -> str:
    u = (url or "").strip()
    return u if (u.startswith("/") or u.startswith("https://") or u.startswith("http://")) else ""


# ---------- 1. Events ----------
class EventCreate(BaseModel):
    title: str = Field(..., min_length=4, max_length=200)
    event_type: Literal["trade_event", "exhibition", "workshop", "webinar", "networking", "training", "conference"] = "networking"
    mode: Literal["online", "offline", "hybrid"] = "offline"
    description: str = Field(default="", max_length=4000)
    location: str = Field(default="", max_length=200)
    governorate: str = Field(default="القاهرة", max_length=60)
    meeting_url: str = Field(default="", max_length=400)
    cover_url: str = Field(default="", max_length=400)
    start_datetime: str = Field(..., min_length=8, max_length=40)
    end_datetime: str = Field(default="", max_length=40)
    capacity: int = Field(default=100, ge=1, le=50000)


@router.get("/events")
def list_events(
    event_type: str | None = Query(default=None),
    mode: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    q: str | None = Query(default=None),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT e.*, u.full_name AS organizer_name, o.name AS organizer_org_name
        FROM events e
        JOIN users u ON u.id = e.organizer_user_id
        LEFT JOIN organizations o ON o.id = e.organizer_org_id
        WHERE e.status = 'published'
    """
    params: list = []
    if event_type:
        sql += " AND e.event_type = ?"
        params.append(event_type)
    if mode:
        sql += " AND e.mode = ?"
        params.append(mode)
    if governorate:
        sql += " AND e.governorate = ?"
        params.append(governorate)
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (e.title LIKE ? OR e.description LIKE ? OR e.location LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY e.is_featured DESC, e.start_datetime ASC LIMIT 60"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
        my_regs: set[int] = set()
        if user:
            my_regs = {
                r["event_id"]
                for r in db.execute(
                    "SELECT event_id FROM event_registrations WHERE user_id = ? AND status = 'registered'",
                    (user["id"],),
                ).fetchall()
            }
    return [dict(r) | {"is_registered": r["id"] in my_regs} for r in rows]


@router.post("/events", status_code=status.HTTP_201_CREATED)
def create_event(payload: EventCreate, user: dict = Depends(get_current_user)):
    slug = _slugify(payload.title, "event")
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO events (
                slug, title, event_type, mode, description, location, governorate,
                meeting_url, cover_url, start_datetime, end_datetime, capacity,
                organizer_user_id, organizer_org_id, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'published')
            """,
            (
                slug,
                payload.title.strip(),
                payload.event_type,
                payload.mode,
                payload.description.strip(),
                payload.location.strip(),
                payload.governorate.strip(),
                _safe_url(payload.meeting_url),
                _safe_url(payload.cover_url),
                payload.start_datetime.strip(),
                payload.end_datetime.strip(),
                payload.capacity,
                user["id"],
                user.get("active_org_id"),
            ),
        )
        eid = cur.lastrowid
        log_audit(db, user["id"], user.get("active_org_id"), "EVENT_CREATED", "event", eid, payload.title)
    return {"id": eid, "slug": slug, "message": "تم نشر الفعالية بنجاح"}


@router.get("/events/{event_id}")
def get_event_detail(event_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        row = db.execute(
            """
            SELECT e.*, u.full_name AS organizer_name, o.name AS organizer_org_name
            FROM events e JOIN users u ON u.id = e.organizer_user_id
            LEFT JOIN organizations o ON o.id = e.organizer_org_id
            WHERE e.id = ?
            """,
            (event_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الفعالية غير موجودة")
        is_reg = bool(
            user
            and db.execute(
                "SELECT 1 FROM event_registrations WHERE event_id = ? AND user_id = ? AND status = 'registered'",
                (event_id, user["id"]),
            ).fetchone()
        )
    return dict(row) | {"is_registered": is_reg}


@router.post("/events/{event_id}/register")
def register_event(event_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        ev = db.execute("SELECT * FROM events WHERE id = ? AND status = 'published'", (event_id,)).fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="الفعالية غير متاحة")
        existing = db.execute("SELECT id, status FROM event_registrations WHERE event_id = ? AND user_id = ?", (event_id, user["id"])).fetchone()
        if existing and existing["status"] == "registered":
            return {"status": "registered", "message": "أنت مسجل بالفعل في هذه الفعالية"}
        if int(ev["registered_count"]) >= int(ev["capacity"]):
            raise HTTPException(status_code=409, detail="اكتملت السعة الاستيعابية للفعالية")
        if existing:
            db.execute("UPDATE event_registrations SET status = 'registered' WHERE id = ?", (existing["id"],))
        else:
            db.execute("INSERT INTO event_registrations (event_id, user_id, status) VALUES (?, ?, 'registered')", (event_id, user["id"]))
        db.execute("UPDATE events SET registered_count = registered_count + 1 WHERE id = ?", (event_id,))
        notify_user(db, ev["organizer_user_id"], "system", "تسجيل جديد في فعاليتك", f"سجل {user['full_name']} في {ev['title']}", user.get("active_org_id"), f"events:{event_id}")
    return {"status": "registered", "message": "تم تأكيد تسجيلك في الفعالية"}


@router.delete("/events/{event_id}/register")
def unregister_event(event_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        existing = db.execute("SELECT id, status FROM event_registrations WHERE event_id = ? AND user_id = ?", (event_id, user["id"])).fetchone()
        if not existing or existing["status"] != "registered":
            raise HTTPException(status_code=404, detail="لست مسجلاً في هذه الفعالية")
        db.execute("UPDATE event_registrations SET status = 'cancelled' WHERE id = ?", (existing["id"],))
        db.execute("UPDATE events SET registered_count = MAX(0, registered_count - 1) WHERE id = ?", (event_id,))
    return {"status": "cancelled", "message": "تم إلغاء التسجيل"}


# ---------- 2. Polls ----------
class PollCreate(BaseModel):
    post_id: Optional[int] = None
    question: str = Field(..., min_length=4, max_length=240)
    options: list[str] = Field(..., min_length=2, max_length=6)
    content: str = Field(default="", max_length=1500)


class PollVoteInput(BaseModel):
    option_id: int


@router.post("/polls", status_code=status.HTTP_201_CREATED)
def create_poll_post(payload: PollCreate, user: dict = Depends(get_current_user)):
    clean_opts = [o.strip() for o in payload.options if o.strip()]
    if len(clean_opts) < 2:
        raise HTTPException(status_code=400, detail="يجب إدخال خيارين على الأقل للاستطلاع")
    with get_db() as db:
        post_id = payload.post_id
        if post_id:
            target_post = db.execute("SELECT id, author_user_id FROM community_posts WHERE id = ? AND status = 'published'", (post_id,)).fetchone()
            if not target_post:
                raise HTTPException(status_code=404, detail="المنشور غير موجود")
            if target_post["author_user_id"] != user["id"] and not is_admin_user(user):
                raise HTTPException(status_code=403, detail="غير مصرح بإضافة استطلاع إلى منشور مستخدم آخر")
        if not post_id:
            cur_p = db.execute(
                """
                INSERT INTO community_posts (author_user_id, author_org_id, category, post_type, title, content, status)
                VALUES (?, ?, 'discussion', 'poll', ?, ?, 'published')
                """,
                (user["id"], user.get("active_org_id"), payload.question.strip(), payload.content.strip() or payload.question.strip()),
            )
            post_id = cur_p.lastrowid
        cur = db.execute("INSERT INTO post_polls (post_id, question, total_votes) VALUES (?, ?, 0)", (post_id, payload.question.strip()))
        poll_id = cur.lastrowid
        for opt in clean_opts:
            db.execute("INSERT INTO poll_options (poll_id, option_text, votes_count) VALUES (?, ?, 0)", (poll_id, opt[:120]))
    return {"poll_id": poll_id, "post_id": post_id, "message": "تم نشر الاستطلاع"}


@router.get("/social/posts/{post_id}/poll")
def get_post_poll(post_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        poll = db.execute("SELECT * FROM post_polls WHERE post_id = ?", (post_id,)).fetchone()
        if not poll:
            return {"has_poll": False}
        opts = [dict(r) for r in db.execute("SELECT * FROM poll_options WHERE poll_id = ? ORDER BY id ASC", (poll["id"],)).fetchall()]
        my_vote = None
        if user:
            vr = db.execute("SELECT option_id FROM poll_votes WHERE poll_id = ? AND user_id = ?", (poll["id"], user["id"])).fetchone()
            my_vote = vr["option_id"] if vr else None
        total = max(int(poll["total_votes"]), 0)
        for o in opts:
            o["pct"] = round((int(o["votes_count"]) / total) * 100) if total > 0 else 0
    return {"has_poll": True, "poll": dict(poll), "options": opts, "my_vote_option_id": my_vote}


@router.post("/polls/{poll_id}/vote")
def vote_poll(poll_id: int, payload: PollVoteInput, user: dict = Depends(get_current_user)):
    with get_db() as db:
        poll = db.execute("SELECT * FROM post_polls WHERE id = ?", (poll_id,)).fetchone()
        if not poll:
            raise HTTPException(status_code=404, detail="الاستطلاع غير موجود")
        opt = db.execute("SELECT * FROM poll_options WHERE id = ? AND poll_id = ?", (payload.option_id, poll_id)).fetchone()
        if not opt:
            raise HTTPException(status_code=404, detail="الخيار غير موجود")
        existing = db.execute("SELECT id FROM poll_votes WHERE poll_id = ? AND user_id = ?", (poll_id, user["id"])).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="لقد صوّتت في هذا الاستطلاع بالفعل")
        db.execute("INSERT INTO poll_votes (poll_id, option_id, user_id) VALUES (?, ?, ?)", (poll_id, payload.option_id, user["id"]))
        db.execute("UPDATE poll_options SET votes_count = votes_count + 1 WHERE id = ?", (payload.option_id,))
        db.execute("UPDATE post_polls SET total_votes = total_votes + 1 WHERE id = ?", (poll_id,))
        opts = [dict(r) for r in db.execute("SELECT * FROM poll_options WHERE poll_id = ? ORDER BY id ASC", (poll_id,)).fetchall()]
        total = int(poll["total_votes"]) + 1
        for o in opts:
            o["pct"] = round((int(o["votes_count"]) / total) * 100) if total > 0 else 0
    return {"poll_id": poll_id, "total_votes": total, "options": opts, "my_vote_option_id": payload.option_id}


# ---------- 3. Post Pinning & View Count ----------
@router.post("/social/posts/{post_id}/pin")
def toggle_pin_post(post_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT id, author_user_id, is_pinned FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        if post["author_user_id"] != user["id"] and not is_admin_user(user):
            raise HTTPException(status_code=403, detail="غير مصرح بتثبيت هذا المنشور")
        new_pin = 0 if post["is_pinned"] else 1
        db.execute("UPDATE community_posts SET is_pinned = ? WHERE id = ?", (new_pin, post_id))
    return {"id": post_id, "is_pinned": bool(new_pin)}


@router.post("/social/posts/{post_id}/view")
def record_post_view(post_id: int):
    with get_db() as db:
        db.execute("UPDATE community_posts SET views_count = views_count + 1 WHERE id = ?", (post_id,))
    return {"ok": True}


# ---------- 4. Blocks & Reports / Moderation ----------
class BlockInput(BaseModel):
    blocked_user_id: int
    reason: str = Field(default="", max_length=200)


class ReportInput(BaseModel):
    target_type: Literal["post", "comment", "user", "company", "group", "event", "message", "article"]
    target_id: int
    reason: str = Field(..., min_length=3, max_length=160)
    details: str = Field(default="", max_length=1000)


class ReportModerateInput(BaseModel):
    status: Literal["reviewed", "action_taken", "dismissed"]
    moderator_notes: str = Field(default="", max_length=1000)
    hide_target: bool = False


@router.get("/blocks")
def list_blocked_users(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT b.*, u.full_name, u.account_type FROM user_blocks b JOIN users u ON u.id = b.blocked_user_id WHERE b.blocker_user_id = ? ORDER BY b.id DESC",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/blocks", status_code=status.HTTP_201_CREATED)
def block_user(payload: BlockInput, user: dict = Depends(get_current_user)):
    if payload.blocked_user_id == user["id"]:
        raise HTTPException(status_code=400, detail="لا يمكنك حظر نفسك")
    with get_db() as db:
        db.execute(
            "INSERT OR IGNORE INTO user_blocks (blocker_user_id, blocked_user_id, reason) VALUES (?, ?, ?)",
            (user["id"], payload.blocked_user_id, payload.reason.strip()),
        )
        # Also remove any existing follows/connections between the two
        db.execute(
            "DELETE FROM follows WHERE (follower_user_id = ? AND target_type = 'user' AND target_id = ?) OR (follower_user_id = ? AND target_type = 'user' AND target_id = ?)",
            (user["id"], payload.blocked_user_id, payload.blocked_user_id, user["id"]),
        )
        db.execute(
            "DELETE FROM user_connections WHERE (requester_id = ? AND recipient_id = ?) OR (requester_id = ? AND recipient_id = ?)",
            (user["id"], payload.blocked_user_id, payload.blocked_user_id, user["id"]),
        )
    return {"message": "تم حظر المستخدم بنجاح"}


@router.delete("/blocks/{blocked_user_id}")
def unblock_user(blocked_user_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("DELETE FROM user_blocks WHERE blocker_user_id = ? AND blocked_user_id = ?", (user["id"], blocked_user_id))
    return {"message": "تم إلغاء الحظر"}


@router.post("/reports", status_code=status.HTTP_201_CREATED)
def submit_report(payload: ReportInput, user: dict = Depends(get_current_user)):
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO v4_reports (reporter_user_id, target_type, target_id, reason, details, status)
            VALUES (?, ?, ?, ?, ?, 'pending')
            """,
            (user["id"], payload.target_type, payload.target_id, payload.reason.strip(), payload.details.strip()),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "V4_REPORT_SUBMITTED", payload.target_type, payload.target_id, payload.reason)
    return {"id": cur.lastrowid, "status": "pending", "message": "تم إرسال البلاغ لفريق الإشراف"}


@router.get("/admin/reports")
def admin_list_reports(status_filter: str | None = Query(default=None), _admin: dict = Depends(require_admin)):
    sql = """
        SELECT r.*, u.full_name AS reporter_name, u.email AS reporter_email
        FROM v4_reports r JOIN users u ON u.id = r.reporter_user_id
        WHERE 1=1
    """
    params: list = []
    if status_filter:
        sql += " AND r.status = ?"
        params.append(status_filter)
    sql += " ORDER BY (r.status = 'pending') DESC, r.id DESC LIMIT 100"
    with get_db() as db:
        return [dict(r) for r in db.execute(sql, params).fetchall()]


@router.put("/admin/reports/{report_id}")
def admin_moderate_report(report_id: int, payload: ReportModerateInput, admin: dict = Depends(require_admin)):
    with get_db() as db:
        rep = db.execute("SELECT * FROM v4_reports WHERE id = ?", (report_id,)).fetchone()
        if not rep:
            raise HTTPException(status_code=404, detail="البلاغ غير موجود")
        action_note = ""
        if payload.hide_target:
            if rep["target_type"] == "post":
                db.execute("UPDATE community_posts SET status = 'hidden' WHERE id = ?", (rep["target_id"],))
                action_note = "post_hidden"
            elif rep["target_type"] == "comment":
                db.execute("UPDATE community_comments SET status = 'hidden' WHERE id = ?", (rep["target_id"],))
                action_note = "comment_hidden"
            elif rep["target_type"] == "article":
                db.execute("UPDATE media_articles SET status = 'archived' WHERE id = ?", (rep["target_id"],))
                action_note = "article_archived"
            elif rep["target_type"] == "event":
                db.execute("UPDATE events SET status = 'cancelled' WHERE id = ?", (rep["target_id"],))
                action_note = "event_cancelled"
        db.execute(
            """
            UPDATE v4_reports
            SET status = ?, moderator_id = ?, moderator_notes = ?, action_taken = ?, resolved_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, admin["id"], payload.moderator_notes.strip(), action_note, report_id),
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "V4_REPORT_MODERATED", rep["target_type"], rep["target_id"], f"{payload.status}:{action_note}")
    return {"id": report_id, "status": payload.status, "action_taken": action_note}


# ---------- 5. Admin User Governance ----------
class UserStatusUpdate(BaseModel):
    is_active: bool
    reason: str = Field(default="", max_length=400)


@router.get("/admin/users")
def admin_list_users(q: str | None = Query(default=None), _admin: dict = Depends(require_admin)):
    sql = """
        SELECT id, full_name, email, phone, platform_role, account_type, is_verified, is_active, governorate, created_at
        FROM users WHERE 1=1
    """
    params: list = []
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (full_name LIKE ? OR email LIKE ?)"
        params.extend([like, like])
    sql += " ORDER BY id DESC LIMIT 100"
    with get_db() as db:
        return [dict(r) for r in db.execute(sql, params).fetchall()]


@router.put("/admin/users/{target_user_id}/status")
def admin_set_user_status(target_user_id: int, payload: UserStatusUpdate, admin: dict = Depends(require_admin)):
    if target_user_id == admin["id"] and not payload.is_active:
        raise HTTPException(status_code=400, detail="لا يمكنك تعطيل حسابك الإداري النشط")
    with get_db() as db:
        u = db.execute("SELECT id, email, platform_role, account_type FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        if not payload.is_active and (u["platform_role"] == "admin" or u["account_type"] == "super_admin"):
            raise HTTPException(status_code=403, detail="لا يمكن تعطيل حساب مدير عبر هذه الواجهة")
        db.execute(
            "UPDATE users SET is_active = ?, token_version = COALESCE(token_version, 1) + 1, updated_at = datetime('now') WHERE id = ?",
            (1 if payload.is_active else 0, target_user_id),
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "USER_STATUS_CHANGED", "user", target_user_id, f"active={payload.is_active} {payload.reason}")
    return {"id": target_user_id, "is_active": payload.is_active}


# ---------- 6. Business Inquiries (Discovery Only) ----------
class InquiryCreate(BaseModel):
    target_org_id: int
    listing_type: Literal["company", "product", "service"] = "company"
    listing_id: Optional[int] = None
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=5, max_length=3000)
    contact_email: str = Field(default="", max_length=160)
    contact_phone: str = Field(default="", max_length=30)


class InquiryReply(BaseModel):
    status: Literal["read", "replied", "closed"] = "replied"
    reply_text: str = Field(default="", max_length=2000)


@router.post("/inquiries", status_code=status.HTTP_201_CREATED)
def send_business_inquiry(payload: InquiryCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        org = db.execute("SELECT id, name FROM organizations WHERE id = ? AND is_active = 1", (payload.target_org_id,)).fetchone()
        if not org:
            raise HTTPException(status_code=404, detail="الشركة غير موجودة")
        cur = db.execute(
            """
            INSERT INTO business_inquiries (
                sender_user_id, target_org_id, listing_type, listing_id,
                subject, message, contact_email, contact_phone, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'new')
            """,
            (
                user["id"],
                payload.target_org_id,
                payload.listing_type,
                payload.listing_id,
                payload.subject.strip(),
                payload.message.strip(),
                payload.contact_email.strip() or user.get("email") or "",
                payload.contact_phone.strip() or user.get("phone") or "",
            ),
        )
        notify_org_members(db, payload.target_org_id, "system", f"استفسار أعمال جديد: {payload.subject.strip()[:50]}", f"من {user['full_name']}", "inquiries")
        log_audit(db, user["id"], user.get("active_org_id"), "BIZ_INQUIRY_SENT", "organization", payload.target_org_id, payload.subject[:80])
    return {"id": cur.lastrowid, "status": "new", "message": "تم إرسال استفسارك إلى الشركة بنجاح"}


@router.get("/inquiries/sent")
def list_sent_inquiries(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT i.*, o.name AS org_name, o.org_type
            FROM business_inquiries i JOIN organizations o ON o.id = i.target_org_id
            WHERE i.sender_user_id = ?
            ORDER BY i.id DESC LIMIT 80
            """,
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/inquiries/inbox")
def list_inbox_inquiries(user: dict = Depends(get_current_user)):
    org_ids = [o["org_id"] for o in (user.get("organizations") or [])]
    if not org_ids and not is_admin_user(user):
        return []
    with get_db() as db:
        if is_admin_user(user):
            rows = db.execute(
                """
                SELECT i.*, u.full_name AS sender_name, o.name AS org_name
                FROM business_inquiries i JOIN users u ON u.id = i.sender_user_id JOIN organizations o ON o.id = i.target_org_id
                ORDER BY i.id DESC LIMIT 100
                """
            ).fetchall()
        else:
            ph = ",".join("?" for _ in org_ids)
            rows = db.execute(
                f"""
                SELECT i.*, u.full_name AS sender_name, o.name AS org_name
                FROM business_inquiries i JOIN users u ON u.id = i.sender_user_id JOIN organizations o ON o.id = i.target_org_id
                WHERE i.target_org_id IN ({ph})
                ORDER BY i.id DESC LIMIT 100
                """,
                org_ids,
            ).fetchall()
    return [dict(r) for r in rows]


@router.put("/inquiries/{inquiry_id}/reply")
def reply_inquiry(inquiry_id: int, payload: InquiryReply, user: dict = Depends(get_current_user)):
    with get_db() as db:
        inq = db.execute("SELECT * FROM business_inquiries WHERE id = ?", (inquiry_id,)).fetchone()
        if not inq:
            raise HTTPException(status_code=404, detail="الاستفسار غير موجود")
        is_member = db.execute(
            "SELECT 1 FROM organization_members WHERE org_id = ? AND user_id = ? AND status = 'active'",
            (inq["target_org_id"], user["id"]),
        ).fetchone()
        if not is_member and not is_admin_user(user):
            raise HTTPException(status_code=403, detail="غير مصرح بالرد على هذا الاستفسار")
        db.execute(
            """
            UPDATE business_inquiries
            SET status = ?, reply_text = ?, replied_by = ?, replied_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.reply_text.strip(), user["id"], inquiry_id),
        )
        notify_user(db, inq["sender_user_id"], "system", "رد جديد على استفسارك", payload.reply_text.strip()[:80], inq["target_org_id"], "inquiries")
    return {"id": inquiry_id, "status": payload.status}


# ---------- 7. Services Discovery ----------
class ServiceCreateV4(BaseModel):
    service_name: str = Field(..., min_length=3, max_length=160)
    service_type: Literal["dyeing", "printing", "embroidery", "pattern_making", "qc_inspection", "shipping", "packaging", "other"] = "other"
    governorate: str = Field(default="القاهرة", max_length=60)
    pricing_model: str = Field(default="", max_length=120)
    turnaround_days: int = Field(default=3, ge=1, le=365)
    description: str = Field(default="", max_length=1000)


@router.get("/services")
def list_services_v4(service_type: str | None = Query(default=None), governorate: str | None = Query(default=None), q: str | None = Query(default=None)):
    sql = """
        SELECT s.*, o.name AS org_name, o.verification_status AS org_verified
        FROM services_directory s JOIN organizations o ON o.id = s.org_id
        WHERE s.is_active = 1 AND o.is_active = 1
    """
    params: list = []
    if service_type:
        sql += " AND s.service_type = ?"
        params.append(service_type)
    if governorate:
        sql += " AND s.governorate = ?"
        params.append(governorate)
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (s.service_name LIKE ? OR s.description LIKE ? OR o.name LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY (o.verification_status = 'verified') DESC, s.id DESC LIMIT 60"
    with get_db() as db:
        return [dict(r) for r in db.execute(sql, params).fetchall()]


@router.post("/services", status_code=status.HTTP_201_CREATED)
def create_service_v4(payload: ServiceCreateV4, user: dict = Depends(get_current_user)):
    org_id = user.get("active_org_id")
    if not org_id:
        raise HTTPException(status_code=400, detail="يجب أن تكون مرتبطاً بشركة أو منشأة لإضافة خدمة")
    assert_org_role(user, org_id, ("owner", "manager", "operator"))
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO services_directory (org_id, service_name, service_type, governorate, pricing_model, turnaround_days, description, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (org_id, payload.service_name.strip(), payload.service_type, payload.governorate.strip(), payload.pricing_model.strip(), payload.turnaround_days, payload.description.strip()),
        )
    return {"id": cur.lastrowid, "message": "تم إضافة الخدمة إلى الدليل بنجاح"}


# ---------- 8. Unified Search Engine (All 9 Entity Types) ----------
@router.get("/search")
def unified_search(
    q: str = Query(..., min_length=1, max_length=200),
    type: Literal["all", "people", "companies", "products", "services", "posts", "groups", "articles", "courses", "events"] = Query(default="all"),
    user: dict | None = Depends(optional_current_user),
):
    like = f"%{q.strip()}%"
    out: dict[str, list] = {}
    with get_db() as db:
        if type in ("all", "people"):
            vis_filter = "" if user else " AND COALESCE(mp.visibility,'public') = 'public'"
            out["people"] = [dict(r) for r in db.execute(
                f"SELECT u.id, u.full_name, u.is_verified, u.governorate, mp.headline, mp.skills FROM users u LEFT JOIN member_profiles mp ON mp.user_id = u.id WHERE u.is_active = 1 AND COALESCE(mp.visibility,'public') != 'private'{vis_filter} AND (u.full_name LIKE ? OR COALESCE(mp.headline,'') LIKE ? OR COALESCE(mp.skills,'') LIKE ?) LIMIT 15",
                (like, like, like),
            ).fetchall()]
        if type in ("all", "companies"):
            out["companies"] = [dict(r) for r in db.execute(
                "SELECT id, name, org_type, governorate, verification_status, specialties FROM organizations WHERE is_active = 1 AND (name LIKE ? OR specialties LIKE ? OR description LIKE ?) LIMIT 15",
                (like, like, like),
            ).fetchall()]
        if type in ("all", "products"):
            out["products"] = [dict(r) for r in db.execute(
                "SELECT c.id, c.name, c.category, c.reference_price, c.unit, o.name AS org_name, c.org_id FROM catalog_items c JOIN organizations o ON o.id = c.org_id WHERE c.is_public = 1 AND (c.name LIKE ? OR c.category LIKE ? OR c.description LIKE ?) LIMIT 15",
                (like, like, like),
            ).fetchall()]
        if type in ("all", "services"):
            out["services"] = [dict(r) for r in db.execute(
                "SELECT s.id, s.service_name, s.service_type, s.governorate, o.name AS org_name, s.org_id FROM services_directory s JOIN organizations o ON o.id = s.org_id WHERE s.is_active = 1 AND (s.service_name LIKE ? OR s.description LIKE ?) LIMIT 15",
                (like, like),
            ).fetchall()]
        if type in ("all", "posts"):
            out["posts"] = [dict(r) for r in db.execute(
                "SELECT p.id, p.title, p.content, p.post_type, u.full_name AS author_name FROM community_posts p JOIN users u ON u.id = p.author_user_id WHERE p.status = 'published' AND (p.title LIKE ? OR p.content LIKE ? OR p.tags LIKE ?) LIMIT 15",
                (like, like, like),
            ).fetchall()]
        if type in ("all", "groups"):
            out["groups"] = [dict(r) for r in db.execute(
                "SELECT id, name, category, members_count FROM social_groups WHERE is_active = 1 AND (name LIKE ? OR description LIKE ?) LIMIT 15",
                (like, like),
            ).fetchall()]
        if type in ("all", "articles"):
            out["articles"] = [dict(r) for r in db.execute(
                "SELECT id, title, category, summary FROM media_articles WHERE status = 'published' AND (title LIKE ? OR summary LIKE ? OR tags LIKE ?) LIMIT 15",
                (like, like, like),
            ).fetchall()]
        if type in ("all", "courses"):
            out["courses"] = [dict(r) for r in db.execute(
                "SELECT id, title, category, level FROM academy_courses WHERE status = 'published' AND (title LIKE ? OR summary LIKE ?) LIMIT 15",
                (like, like),
            ).fetchall()]
        if type in ("all", "events"):
            out["events"] = [dict(r) for r in db.execute(
                "SELECT id, title, event_type, mode, start_datetime, governorate FROM events WHERE status = 'published' AND (title LIKE ? OR description LIKE ? OR location LIKE ?) LIMIT 15",
                (like, like, like),
            ).fetchall()]

        total = sum(len(v) for v in out.values())
        db.execute(
            "INSERT INTO discovery_logs (user_id, query_text, scope, intent_detected, results_count) VALUES (?, ?, ?, 'unified_search', ?)",
            (user["id"] if user else None, q.strip()[:200], type, total),
        )
    return {"query": q, "type": type, "total": total, "results": out}


# ---------- 9. Preferences, Onboarding & Privacy ----------
class PreferencesUpdate(BaseModel):
    language: Optional[Literal["ar", "en"]] = None
    interests: Optional[list[str]] = None
    industries: Optional[list[str]] = None
    profile_visibility: Optional[Literal["public", "authenticated", "private"]] = None
    show_email: Optional[bool] = None
    show_phone: Optional[bool] = None
    allow_dm_from: Optional[Literal["everyone", "connections"]] = None
    onboarding_completed: Optional[bool] = None


@router.get("/settings/preferences")
def get_preferences(user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user["id"],)).fetchone()
        if not row:
            db.execute("INSERT INTO user_preferences (user_id) VALUES (?)", (user["id"],))
            row = db.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user["id"],)).fetchone()
        d = dict(row)
        d["interests"] = json.loads(d.pop("interests_json") or "[]")
        d["industries"] = json.loads(d.pop("industries_json") or "[]")
    return d


@router.put("/settings/preferences")
def update_preferences(payload: PreferencesUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        existing = db.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user["id"],)).fetchone()
        if not existing:
            db.execute("INSERT INTO user_preferences (user_id) VALUES (?)", (user["id"],))
            existing = db.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user["id"],)).fetchone()
        lang = payload.language or existing["language"]
        interests = json.dumps(payload.interests[:20], ensure_ascii=False) if payload.interests is not None else existing["interests_json"]
        industries = json.dumps(payload.industries[:10], ensure_ascii=False) if payload.industries is not None else existing["industries_json"]
        vis = payload.profile_visibility or existing["profile_visibility"]
        show_em = int(payload.show_email) if payload.show_email is not None else existing["show_email"]
        show_ph = int(payload.show_phone) if payload.show_phone is not None else existing["show_phone"]
        dm = payload.allow_dm_from or existing["allow_dm_from"]
        onb = int(payload.onboarding_completed) if payload.onboarding_completed is not None else existing["onboarding_completed"]
        db.execute(
            """
            UPDATE user_preferences
            SET language = ?, interests_json = ?, industries_json = ?, profile_visibility = ?,
                show_email = ?, show_phone = ?, allow_dm_from = ?, onboarding_completed = ?, updated_at = datetime('now')
            WHERE user_id = ?
            """,
            (lang, interests, industries, vis, show_em, show_ph, dm, onb, user["id"]),
        )
        if payload.profile_visibility:
            db.execute("UPDATE member_profiles SET visibility = ? WHERE user_id = ?", (vis, user["id"]))
    return {"message": "تم حفظ الإعدادات بنجاح", "language": lang, "onboarding_completed": bool(onb)}


@router.post("/settings/request-deletion")
def request_account_deletion(user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("INSERT OR IGNORE INTO user_preferences (user_id) VALUES (?)", (user["id"],))
        db.execute("UPDATE user_preferences SET deletion_requested = 1, updated_at = datetime('now') WHERE user_id = ?", (user["id"],))
        log_audit(db, user["id"], user.get("active_org_id"), "ACCOUNT_DELETION_REQUESTED", "user", user["id"], "User requested account deletion")
    return {"message": "تم تسجيل طلب حذف الحساب وسيتم مراجعته من الإدارة"}


# ---------- 10. Company Dashboard (Identity, Listings, Team & Inquiries Only) ----------
@router.get("/company/dashboard")
def company_dashboard(user: dict = Depends(get_current_user)):
    org_id = user.get("active_org_id")
    if not org_id:
        return {"has_company": False}
    with get_db() as db:
        org = db.execute("SELECT * FROM organizations WHERE id = ?", (org_id,)).fetchone()
        if not org:
            return {"has_company": False}
        products = [dict(r) for r in db.execute("SELECT * FROM catalog_items WHERE org_id = ? ORDER BY id DESC LIMIT 50", (org_id,)).fetchall()]
        services = [dict(r) for r in db.execute("SELECT * FROM services_directory WHERE org_id = ? ORDER BY id DESC LIMIT 50", (org_id,)).fetchall()]
        members = [dict(r) for r in db.execute(
            "SELECT om.id, om.role, om.status, u.id AS user_id, u.full_name, u.email FROM organization_members om JOIN users u ON u.id = om.user_id WHERE om.org_id = ?",
            (org_id,),
        ).fetchall()]
        inquiries = [dict(r) for r in db.execute(
            "SELECT i.*, u.full_name AS sender_name FROM business_inquiries i JOIN users u ON u.id = i.sender_user_id WHERE i.target_org_id = ? ORDER BY i.id DESC LIMIT 40",
            (org_id,),
        ).fetchall()]
        followers = db.execute("SELECT COUNT(*) AS c FROM follows WHERE target_type = 'org' AND target_id = ?", (org_id,)).fetchone()["c"]
    return {
        "has_company": True,
        "company": dict(org),
        "followers_count": int(followers),
        "products": products,
        "services": services,
        "members": members,
        "inquiries": inquiries,
    }
