"""Professional Textile Community Router."""

from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import get_current_user, is_admin_user, optional_current_user, require_admin
from app.services.audit import log_audit

router = APIRouter(prefix="/api/community", tags=["Professional Community"])


class PostCreate(BaseModel):
    category: Literal["discussion", "question", "training", "job", "event", "insight"] = "discussion"
    title: str = Field(..., min_length=4, max_length=200)
    content: str = Field(..., min_length=10, max_length=4000)
    tags: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=100)
    event_date: str = Field(default="", max_length=30)


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=2, max_length=1500)


class ReactionToggle(BaseModel):
    reaction_type: Literal["like", "helpful", "insightful"] = "like"


class ReportCreate(BaseModel):
    reason: str = Field(..., min_length=3, max_length=160)
    details: str = Field(default="", max_length=1000)


class ReportResolve(BaseModel):
    status: Literal["reviewed", "dismissed", "action_taken"]
    hide_post: bool = False
    resolution_notes: str = Field(default="", max_length=1000)


@router.get("/posts")
def list_posts(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    include_hidden: bool = Query(default=False),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT p.*, u.full_name AS author_name, u.account_type AS author_role,
               o.name AS author_org_name
        FROM community_posts p
        JOIN users u ON u.id = p.author_user_id
        LEFT JOIN organizations o ON o.id = p.author_org_id
        WHERE 1=1
    """
    params: list = []
    if not (include_hidden and is_admin_user(user)):
        sql += " AND p.status = 'published'"
    if category:
        sql += " AND p.category = ?"
        params.append(category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (p.title LIKE ? OR p.content LIKE ? OR p.tags LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY p.is_pinned DESC, p.id DESC LIMIT 60"

    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
        my_reactions = {}
        if user:
            rr = db.execute(
                "SELECT post_id, reaction_type FROM community_reactions WHERE user_id = ?",
                (user["id"],),
            ).fetchall()
            my_reactions = {r["post_id"]: r["reaction_type"] for r in rr}

    return [dict(r) | {"my_reaction": my_reactions.get(r["id"])} for r in rows]


@router.post("/posts", status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO community_posts (
                author_user_id, author_org_id, category, title, content, tags, location, event_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"], user.get("active_org_id"), payload.category,
                payload.title.strip(), payload.content.strip(), payload.tags.strip(),
                payload.location.strip(), payload.event_date.strip(),
            ),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "COMMUNITY_POST_CREATED", "community_post", cur.lastrowid, payload.category)
    return {"id": cur.lastrowid, "message": "تم نشر المحتوى في المجتمع المهني بنجاح"}


@router.get("/posts/{post_id}")
def get_post_detail(post_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        post = db.execute(
            """
            SELECT p.*, u.full_name AS author_name, u.account_type AS author_role, o.name AS author_org_name
            FROM community_posts p
            JOIN users u ON u.id = p.author_user_id
            LEFT JOIN organizations o ON o.id = p.author_org_id
            WHERE p.id = ?
            """,
            (post_id,),
        ).fetchone()
        if not post or (post["status"] != "published" and not is_admin_user(user)):
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        comments = db.execute(
            """
            SELECT c.*, u.full_name AS author_name, u.account_type AS author_role
            FROM community_comments c
            JOIN users u ON u.id = c.author_user_id
            WHERE c.post_id = ? AND c.status = 'published'
            ORDER BY c.id ASC
            """,
            (post_id,),
        ).fetchall()
    return {"post": dict(post), "comments": [dict(c) for c in comments]}


@router.post("/posts/{post_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(post_id: int, payload: CommentCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT id, status FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not post or post["status"] != "published":
            raise HTTPException(status_code=404, detail="المنشور غير موجود أو مخفي")
        cur = db.execute(
            "INSERT INTO community_comments (post_id, author_user_id, content) VALUES (?, ?, ?)",
            (post_id, user["id"], payload.content.strip()),
        )
        db.execute("UPDATE community_posts SET comments_count = comments_count + 1 WHERE id = ?", (post_id,))
    return {"id": cur.lastrowid, "message": "تم إضافة التعليق"}


@router.post("/posts/{post_id}/react")
def toggle_reaction(post_id: int, payload: ReactionToggle, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT id FROM community_posts WHERE id = ? AND status = 'published'", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        existing = db.execute(
            "SELECT id, reaction_type FROM community_reactions WHERE post_id = ? AND user_id = ?",
            (post_id, user["id"]),
        ).fetchone()
        if existing and existing["reaction_type"] == payload.reaction_type:
            db.execute("DELETE FROM community_reactions WHERE id = ?", (existing["id"],))
            active = None
        elif existing:
            db.execute("UPDATE community_reactions SET reaction_type = ? WHERE id = ?", (payload.reaction_type, existing["id"]))
            active = payload.reaction_type
        else:
            db.execute(
                "INSERT INTO community_reactions (post_id, user_id, reaction_type) VALUES (?, ?, ?)",
                (post_id, user["id"], payload.reaction_type),
            )
            active = payload.reaction_type
        cnt = db.execute("SELECT COUNT(*) AS c FROM community_reactions WHERE post_id = ?", (post_id,)).fetchone()["c"]
        db.execute("UPDATE community_posts SET reactions_count = ? WHERE id = ?", (cnt, post_id))
    return {"active_reaction": active, "reactions_count": cnt}


@router.post("/posts/{post_id}/report", status_code=status.HTTP_201_CREATED)
def report_post(post_id: int, payload: ReportCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT id FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        cur = db.execute(
            "INSERT INTO community_reports (post_id, reporter_user_id, reason, details) VALUES (?, ?, ?, ?)",
            (post_id, user["id"], payload.reason.strip(), payload.details.strip()),
        )
        log_audit(db, user["id"], None, "COMMUNITY_POST_REPORTED", "community_post", post_id, payload.reason)
    return {"id": cur.lastrowid, "message": "تم إرسال البلاغ لفريق الإشراف لمراجعته"}


@router.get("/admin/reports")
def list_reports(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT cr.*, p.title AS post_title, p.status AS post_status, u.full_name AS reporter_name
            FROM community_reports cr
            JOIN community_posts p ON p.id = cr.post_id
            JOIN users u ON u.id = cr.reporter_user_id
            ORDER BY (cr.status = 'open') DESC, cr.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.put("/admin/reports/{report_id}")
def resolve_report(report_id: int, payload: ReportResolve, admin: dict = Depends(require_admin)):
    with get_db() as db:
        rep = db.execute("SELECT * FROM community_reports WHERE id = ?", (report_id,)).fetchone()
        if not rep:
            raise HTTPException(status_code=404, detail="البلاغ غير موجود")
        db.execute(
            """
            UPDATE community_reports
            SET status = ?, resolution_notes = ?, resolved_by = ?, resolved_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.resolution_notes.strip(), admin["id"], report_id),
        )
        if payload.hide_post:
            db.execute("UPDATE community_posts SET status = 'hidden' WHERE id = ?", (rep["post_id"],))
        log_audit(db, admin["id"], None, "COMMUNITY_REPORT_RESOLVED", "community_report", report_id, payload.status)
    return {"message": "تم معالجة البلاغ بنجاح"}


@router.put("/admin/posts/{post_id}/moderate")
def moderate_post(
    post_id: int,
    status_val: Literal["published", "hidden", "removed"] = Query(alias="status"),
    is_pinned: Optional[bool] = Query(default=None),
    admin: dict = Depends(require_admin),
):
    with get_db() as db:
        p = db.execute("SELECT id FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        if is_pinned is not None:
            db.execute("UPDATE community_posts SET status = ?, is_pinned = ? WHERE id = ?", (status_val, int(is_pinned), post_id))
        else:
            db.execute("UPDATE community_posts SET status = ? WHERE id = ?", (status_val, post_id))
        log_audit(db, admin["id"], None, "COMMUNITY_POST_MODERATED", "community_post", post_id, status_val)
    return {"message": "تم تحديث حالة المنشور"}
