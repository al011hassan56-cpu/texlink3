"""TEXLINK 4.0 Social Networking Router.

Covers:
- Individual Professional Profiles & Company Follow stats
- Rich Social Feed (create/edit/delete, repost, nested comments, reactions, bookmarks)
- Professional Connections (request/accept/decline/remove + suggestions)
- Follows (users & organizations)
- Direct 1-to-1 Messaging (conversations, read receipts, attachments)
"""

import json
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import get_current_user, is_admin_user, optional_current_user
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/v4", tags=["TEXLINK 4.0 Social Network"])


# ---------- Schemas ----------
class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=30)
    governorate: Optional[str] = Field(default=None, max_length=60)
    headline: str = Field(default="", max_length=180)
    job_title: str = Field(default="", max_length=120)
    company_name: str = Field(default="", max_length=140)
    location: str = Field(default="", max_length=120)
    bio: str = Field(default="", max_length=1500)
    skills: str = Field(default="", max_length=600)
    university: str = Field(default="", max_length=160)
    major: str = Field(default="", max_length=160)
    graduation_year: Optional[int] = Field(default=None, ge=1960, le=2035)
    portfolio_url: str = Field(default="", max_length=300)
    cover_url: str = Field(default="", max_length=400)
    avatar_url: str = Field(default="", max_length=400)
    open_to: str = Field(default="", max_length=120)
    looking_for: Literal["training", "job", "freelance", "networking", "hiring", "partnerships"] = "networking"
    visibility: Literal["public", "authenticated", "private"] = "public"
    experience: list[dict] = Field(default_factory=list)


class SocialPostCreate(BaseModel):
    post_type: Literal["update", "article", "showcase", "job", "rfq", "insight", "question", "event"] = "update"
    title: str = Field(default="", max_length=200)
    content: str = Field(..., min_length=3, max_length=5000)
    tags: str = Field(default="", max_length=300)
    location: str = Field(default="", max_length=100)
    media_url: str = Field(default="", max_length=500)
    media_type: str = Field(default="", max_length=40)
    linked_org_id: Optional[int] = None
    group_id: Optional[int] = None
    original_post_id: Optional[int] = None
    visibility: Literal["public", "connections", "group"] = "public"


class SocialPostUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    content: Optional[str] = Field(default=None, min_length=3, max_length=5000)
    tags: Optional[str] = Field(default=None, max_length=300)


class SocialCommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1500)
    parent_comment_id: Optional[int] = None


class ReactionInput(BaseModel):
    reaction_type: Literal["like", "helpful", "insightful"] = "like"


class ConnectionRequestInput(BaseModel):
    recipient_id: int
    note: str = Field(default="", max_length=300)


class ConnectionRespondInput(BaseModel):
    action: Literal["accept", "decline"]


class FollowToggleInput(BaseModel):
    target_type: Literal["user", "org"]
    target_id: int


class MessageSendInput(BaseModel):
    body: str = Field(..., min_length=1, max_length=3000)
    attachment_doc_id: Optional[int] = None


class ConversationStartInput(BaseModel):
    recipient_id: int
    initial_message: str = Field(default="", max_length=3000)


# ---------- Helpers ----------
def _canon_pair(u1: int, u2: int) -> tuple[int, int]:
    return (u1, u2) if u1 < u2 else (u2, u1)


def _connection_status(db, viewer_id: int, other_id: int) -> tuple[str, int | None]:
    if viewer_id == other_id:
        return ("self", None)
    row = db.execute(
        """
        SELECT id, requester_id, recipient_id, status
        FROM user_connections
        WHERE (requester_id = ? AND recipient_id = ?) OR (requester_id = ? AND recipient_id = ?)
        """,
        (viewer_id, other_id, other_id, viewer_id),
    ).fetchone()
    if not row:
        return ("none", None)
    if row["status"] == "accepted":
        return ("connected", row["id"])
    if row["status"] == "pending":
        return ("pending_sent" if row["requester_id"] == viewer_id else "pending_received", row["id"])
    return (row["status"], row["id"])


def _safe_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    if u.startswith("/") or u.startswith("https://") or u.startswith("http://"):
        return u
    return ""


# ---------- 1. Professional Profiles ----------
@router.get("/profiles/me")
def get_my_profile(user: dict = Depends(get_current_user)):
    with get_db() as db:
        return _build_profile(db, user["id"], user["id"])


@router.put("/profiles/me")
def update_my_profile(payload: ProfileUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        if payload.full_name:
            db.execute("UPDATE users SET full_name = ?, updated_at = datetime('now') WHERE id = ?", (payload.full_name.strip(), user["id"]))
        if payload.phone is not None:
            db.execute("UPDATE users SET phone = ?, updated_at = datetime('now') WHERE id = ?", (payload.phone.strip(), user["id"]))
        if payload.governorate is not None:
            db.execute("UPDATE users SET governorate = ?, updated_at = datetime('now') WHERE id = ?", (payload.governorate.strip(), user["id"]))
        if payload.avatar_url:
            db.execute("UPDATE users SET avatar_url = ?, updated_at = datetime('now') WHERE id = ?", (_safe_url(payload.avatar_url), user["id"]))
        if payload.bio is not None:
            db.execute("UPDATE users SET bio = ?, updated_at = datetime('now') WHERE id = ?", (payload.bio.strip(), user["id"]))

        exp_json = json.dumps(payload.experience[:20], ensure_ascii=False)
        existing = db.execute("SELECT id FROM member_profiles WHERE user_id = ?", (user["id"],)).fetchone()
        if existing:
            db.execute(
                """
                UPDATE member_profiles
                SET headline = ?, job_title = ?, company_name = ?, location = ?, bio = ?,
                    skills = ?, university = ?, major = ?, graduation_year = ?,
                    portfolio_url = ?, cover_url = ?, open_to = ?, looking_for = ?,
                    visibility = ?, experience_json = ?, updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (
                    payload.headline.strip(),
                    payload.job_title.strip(),
                    payload.company_name.strip(),
                    payload.location.strip(),
                    payload.bio.strip(),
                    payload.skills.strip(),
                    payload.university.strip(),
                    payload.major.strip(),
                    payload.graduation_year,
                    _safe_url(payload.portfolio_url),
                    _safe_url(payload.cover_url),
                    payload.open_to.strip(),
                    payload.looking_for if payload.looking_for != "partnerships" else "networking",
                    payload.visibility,
                    exp_json,
                    user["id"],
                ),
            )
        else:
            db.execute(
                """
                INSERT INTO member_profiles (
                    user_id, profile_type, headline, job_title, company_name, location, bio,
                    skills, university, major, graduation_year, portfolio_url, cover_url,
                    open_to, looking_for, visibility, experience_json
                )
                VALUES (?, 'specialist', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user["id"],
                    payload.headline.strip(),
                    payload.job_title.strip(),
                    payload.company_name.strip(),
                    payload.location.strip(),
                    payload.bio.strip(),
                    payload.skills.strip(),
                    payload.university.strip(),
                    payload.major.strip(),
                    payload.graduation_year,
                    _safe_url(payload.portfolio_url),
                    _safe_url(payload.cover_url),
                    payload.open_to.strip(),
                    payload.looking_for if payload.looking_for != "partnerships" else "networking",
                    payload.visibility,
                    exp_json,
                ),
            )
        log_audit(db, user["id"], user.get("active_org_id"), "PROFILE_UPDATED", "member_profile", user["id"], "Updated professional profile")
        return _build_profile(db, user["id"], user["id"])


def _is_blocked(db, uid_a: int, uid_b: int) -> bool:
    return bool(
        db.execute(
            "SELECT 1 FROM user_blocks WHERE (blocker_user_id = ? AND blocked_user_id = ?) OR (blocker_user_id = ? AND blocked_user_id = ?)",
            (uid_a, uid_b, uid_b, uid_a),
        ).fetchone()
    )


def _is_connected(db, uid_a: int, uid_b: int) -> bool:
    return bool(
        db.execute(
            "SELECT 1 FROM user_connections WHERE status = 'accepted' AND ((requester_id = ? AND recipient_id = ?) OR (requester_id = ? AND recipient_id = ?))",
            (uid_a, uid_b, uid_b, uid_a),
        ).fetchone()
    )


def _build_profile(db, target_user_id: int, viewer_id: int | None, is_viewer_admin: bool = False) -> dict:
    row = db.execute(
        """
        SELECT u.id, u.full_name, u.account_type, u.platform_role, u.is_verified, u.is_active,
               u.governorate, u.avatar_url, u.bio AS user_bio, u.created_at,
               mp.headline, mp.job_title, mp.company_name, mp.location, mp.bio, mp.skills,
               mp.university, mp.major, mp.graduation_year, mp.portfolio_url, mp.cover_url,
               mp.open_to, mp.looking_for, mp.visibility, mp.experience_json, mp.is_featured
        FROM users u
        LEFT JOIN member_profiles mp ON mp.user_id = u.id
        WHERE u.id = ? AND u.is_active = 1
        """,
        (target_user_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="الملف الشخصي غير موجود")
    vis = row["visibility"] or "public"
    if not is_viewer_admin and viewer_id != target_user_id:
        if vis == "private":
            raise HTTPException(status_code=403, detail="هذا الملف الشخصي خاص")
        if vis == "authenticated" and viewer_id is None:
            raise HTTPException(status_code=401, detail="يرجى تسجيل الدخول لعرض هذا الملف الشخصي")
        if viewer_id is not None and _is_blocked(db, viewer_id, target_user_id):
            raise HTTPException(status_code=403, detail="لا يمكن عرض هذا الملف الشخصي")
    d = dict(row)
    try:
        d["experience"] = json.loads(d.pop("experience_json") or "[]")
    except Exception:
        d["experience"] = []
    d["bio"] = d.get("bio") or d.get("user_bio") or ""
    d["connections_count"] = db.execute(
        "SELECT COUNT(*) AS c FROM user_connections WHERE status = 'accepted' AND (requester_id = ? OR recipient_id = ?)",
        (target_user_id, target_user_id),
    ).fetchone()["c"]
    d["followers_count"] = db.execute(
        "SELECT COUNT(*) AS c FROM follows WHERE target_type = 'user' AND target_id = ?",
        (target_user_id,),
    ).fetchone()["c"]
    d["following_count"] = db.execute(
        "SELECT COUNT(*) AS c FROM follows WHERE follower_user_id = ?",
        (target_user_id,),
    ).fetchone()["c"]
    d["posts_count"] = db.execute(
        "SELECT COUNT(*) AS c FROM community_posts WHERE author_user_id = ? AND status = 'published'",
        (target_user_id,),
    ).fetchone()["c"]
    orgs = db.execute(
        """
        SELECT o.id, o.name, o.org_type, o.verification_status, o.governorate, om.role
        FROM organization_members om
        JOIN organizations o ON o.id = om.org_id
        WHERE om.user_id = ? AND om.status = 'active' AND o.is_active = 1
        """,
        (target_user_id,),
    ).fetchall()
    d["organizations"] = [dict(o) for o in orgs]
    if viewer_id:
        conn_status, conn_id = _connection_status(db, viewer_id, target_user_id)
        d["connection_status"] = conn_status
        d["connection_id"] = conn_id
        d["is_following"] = bool(
            db.execute(
                "SELECT 1 FROM follows WHERE follower_user_id = ? AND target_type = 'user' AND target_id = ?",
                (viewer_id, target_user_id),
            ).fetchone()
        )
    else:
        d["connection_status"] = "none"
        d["connection_id"] = None
        d["is_following"] = False
    return d


@router.get("/profiles")
def list_professionals(
    q: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    account_type: str | None = Query(default=None),
    verified_only: bool = Query(default=False),
    limit: int = Query(default=40, ge=1, le=100),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT u.id, u.full_name, u.account_type, u.is_verified, u.governorate, u.avatar_url,
               mp.headline, mp.job_title, mp.company_name, mp.skills, mp.open_to, mp.location,
               (SELECT COUNT(*) FROM follows f WHERE f.target_type = 'user' AND f.target_id = u.id) AS followers_count,
               (SELECT COUNT(*) FROM user_connections uc WHERE uc.status = 'accepted' AND (uc.requester_id = u.id OR uc.recipient_id = u.id)) AS connections_count
        FROM users u
        LEFT JOIN member_profiles mp ON mp.user_id = u.id
        WHERE u.is_active = 1 AND COALESCE(mp.visibility, 'public') != 'private'
    """
    params: list = []
    if not user:
        sql += " AND COALESCE(mp.visibility, 'public') = 'public'"
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (u.full_name LIKE ? OR COALESCE(mp.headline,'') LIKE ? OR COALESCE(mp.job_title,'') LIKE ? OR COALESCE(mp.skills,'') LIKE ? OR COALESCE(mp.company_name,'') LIKE ?)"
        params.extend([like, like, like, like, like])
    if governorate:
        sql += " AND u.governorate = ?"
        params.append(governorate)
    if account_type:
        sql += " AND u.account_type = ?"
        params.append(account_type)
    if verified_only:
        sql += " AND u.is_verified = 1"
    sql += " ORDER BY u.is_verified DESC, followers_count DESC, u.id DESC LIMIT ?"
    params.append(limit)
    viewer_id = user["id"] if user else None
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            if viewer_id:
                cs, cid = _connection_status(db, viewer_id, r["id"])
                item["connection_status"] = cs
                item["connection_id"] = cid
                item["is_following"] = bool(
                    db.execute(
                        "SELECT 1 FROM follows WHERE follower_user_id = ? AND target_type = 'user' AND target_id = ?",
                        (viewer_id, r["id"]),
                    ).fetchone()
                )
            else:
                item["connection_status"] = "none"
                item["is_following"] = False
            out.append(item)
    return out


@router.get("/profiles/{user_id}")
def get_public_profile(user_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        return _build_profile(db, user_id, user["id"] if user else None, is_admin_user(user))


# ---------- 2. Rich Social Feed ----------
def _hydrate_posts(db, rows, viewer_id: int | None) -> list[dict]:
    if not rows:
        return []
    post_ids = [r["id"] for r in rows]
    placeholders = ",".join("?" for _ in post_ids)
    my_reactions = {}
    my_saves = set()
    if viewer_id:
        for rr in db.execute(
            f"SELECT post_id, reaction_type FROM community_reactions WHERE user_id = ? AND post_id IN ({placeholders})",
            [viewer_id, *post_ids],
        ).fetchall():
            my_reactions[rr["post_id"]] = rr["reaction_type"]
        for sr in db.execute(
            f"SELECT post_id FROM saved_posts WHERE user_id = ? AND post_id IN ({placeholders})",
            [viewer_id, *post_ids],
        ).fetchall():
            my_saves.add(sr["post_id"])
    items = []
    for r in rows:
        d = dict(r)
        d["likes_count"] = d.get("reactions_count", 0)
        d["my_reaction"] = my_reactions.get(d["id"])
        d["is_saved"] = d["id"] in my_saves
        items.append(d)
    return items


@router.get("/social/feed")
def get_social_feed(
    mode: Literal["for_you", "following", "latest", "trending", "saved", "mine"] = Query(default="for_you"),
    feed_filter: Literal["all", "orders", "factories", "materials"] | None = Query(default=None),
    post_type: str | None = Query(default=None),
    group_id: int | None = Query(default=None),
    author_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=80),
    offset: int = Query(default=0, ge=0),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT p.*, u.full_name AS author_name, u.account_type AS author_role,
               u.platform_role AS author_platform_role,
               u.is_verified AS author_verified, u.avatar_url AS author_avatar,
               mp.headline AS author_headline,
               o.name AS author_org_name, o.org_type AS author_org_type, o.verification_status AS org_verified,
               g.name AS group_name,
               op.content AS orig_content, op.title AS orig_title, ou.full_name AS orig_author_name
        FROM community_posts p
        JOIN users u ON u.id = p.author_user_id
        LEFT JOIN member_profiles mp ON mp.user_id = u.id
        LEFT JOIN organizations o ON o.id = p.author_org_id
        LEFT JOIN social_groups g ON g.id = p.group_id
        LEFT JOIN community_posts op ON op.id = p.original_post_id
        LEFT JOIN users ou ON ou.id = op.author_user_id
        WHERE p.status = 'published'
    """
    params: list = []
    viewer_id = user["id"] if user else None
    viewer_is_admin = is_admin_user(user)

    with get_db() as db:
        if group_id is not None:
            grp_row = db.execute("SELECT id, privacy FROM social_groups WHERE id = ? AND is_active = 1", (group_id,)).fetchone()
            if not grp_row:
                raise HTTPException(status_code=404, detail="المجموعة غير موجودة")
            if grp_row["privacy"] == "private" and not viewer_is_admin:
                if not viewer_id:
                    raise HTTPException(status_code=403, detail="هذه المجموعة خاصة، يرجى تسجيل الدخول والانضمام أولاً")
                gm = db.execute(
                    "SELECT status FROM social_group_members WHERE group_id = ? AND user_id = ?",
                    (group_id, viewer_id),
                ).fetchone()
                if not gm or gm["status"] != "active":
                    raise HTTPException(status_code=403, detail="هذه المجموعة خاصة ومقصورة على أعضائها")
            sql += " AND p.group_id = ?"
            params.append(group_id)
        if author_id is not None:
            sql += " AND p.author_user_id = ?"
            params.append(author_id)
        if post_type:
            sql += " AND (p.post_type = ? OR p.category = ?)"
            params.extend([post_type, post_type])
        if feed_filter == "orders":
            sql += " AND (p.post_type = 'rfq' OR p.category = 'rfq' OR p.tags LIKE '%طلب%' OR p.tags LIKE '%تشغيل%')"
        elif feed_filter == "factories":
            sql += " AND (o.org_type = 'factory' OR p.tags LIKE '%مصنع%' OR p.tags LIKE '%تصنيع%')"
        elif feed_filter == "materials":
            sql += " AND (o.org_type = 'supplier' OR p.tags LIKE '%قماش%' OR p.tags LIKE '%أقمشة%' OR p.tags LIKE '%خامات%' OR p.tags LIKE '%ميلتون%' OR p.tags LIKE '%غزل%')"
        if q and q.strip():
            like = f"%{q.strip()}%"
            sql += " AND (p.title LIKE ? OR p.content LIKE ? OR p.tags LIKE ?)"
            params.extend([like, like, like])

        # Enforce block list (both directions)
        if viewer_id and not viewer_is_admin:
            sql += """ AND p.author_user_id NOT IN (
                SELECT blocked_user_id FROM user_blocks WHERE blocker_user_id = ?
                UNION
                SELECT blocker_user_id FROM user_blocks WHERE blocked_user_id = ?
            )"""
            params.extend([viewer_id, viewer_id])

        # Enforce post visibility & private group isolation
        if not viewer_is_admin:
            if viewer_id:
                sql += """ AND (
                    (COALESCE(p.visibility, 'public') = 'public' AND (p.group_id IS NULL OR COALESCE(g.privacy, 'public') = 'public' OR EXISTS (SELECT 1 FROM social_group_members gm WHERE gm.group_id = p.group_id AND gm.user_id = ? AND gm.status = 'active')))
                    OR p.author_user_id = ?
                    OR (p.visibility = 'connections' AND EXISTS (
                        SELECT 1 FROM user_connections uc WHERE uc.status = 'accepted' AND ((uc.requester_id = ? AND uc.recipient_id = p.author_user_id) OR (uc.recipient_id = ? AND uc.requester_id = p.author_user_id))
                    ))
                    OR (p.visibility = 'group' AND p.group_id IS NOT NULL AND (COALESCE(g.privacy, 'public') = 'public' OR EXISTS (SELECT 1 FROM social_group_members gm WHERE gm.group_id = p.group_id AND gm.user_id = ? AND gm.status = 'active')))
                )"""
                params.extend([viewer_id, viewer_id, viewer_id, viewer_id, viewer_id])
            else:
                sql += " AND COALESCE(p.visibility, 'public') = 'public' AND (p.group_id IS NULL OR COALESCE(g.privacy, 'public') = 'public')"

        if mode == "saved":
            if not viewer_id:
                return {"items": [], "count": 0, "has_more": False}
            sql += " AND p.id IN (SELECT post_id FROM saved_posts WHERE user_id = ?)"
            params.append(viewer_id)
        elif mode == "mine":
            if not viewer_id:
                return {"items": [], "count": 0, "has_more": False}
            sql += " AND p.author_user_id = ?"
            params.append(viewer_id)
        elif mode == "following" and viewer_id:
            sql += """ AND (
                p.author_user_id = ?
                OR p.author_user_id IN (SELECT target_id FROM follows WHERE follower_user_id = ? AND target_type = 'user')
                OR p.author_org_id IN (SELECT target_id FROM follows WHERE follower_user_id = ? AND target_type = 'org')
                OR p.author_user_id IN (
                    SELECT CASE WHEN requester_id = ? THEN recipient_id ELSE requester_id END
                    FROM user_connections WHERE status = 'accepted' AND (requester_id = ? OR recipient_id = ?)
                )
            )"""
            params.extend([viewer_id, viewer_id, viewer_id, viewer_id, viewer_id, viewer_id])

        if mode == "trending":
            sql += " ORDER BY (p.reactions_count * 2 + p.comments_count * 3 + p.shares_count * 4) DESC, p.id DESC"
        elif mode == "for_you":
            sql += " ORDER BY p.is_pinned DESC, (u.is_verified * 5 + p.reactions_count * 2 + p.comments_count * 3) DESC, p.id DESC"
        else:
            sql += " ORDER BY p.is_pinned DESC, p.id DESC"

        sql += " LIMIT ? OFFSET ?"
        params.extend([limit + 1, offset])

        rows = db.execute(sql, params).fetchall()
        has_more = len(rows) > limit
        rows = rows[:limit]
        items = _hydrate_posts(db, rows, viewer_id)
    return {"items": items, "count": len(items), "has_more": has_more, "next_offset": offset + len(items)}


@router.post("/social/posts", status_code=status.HTTP_201_CREATED)
def create_social_post(payload: SocialPostCreate, user: dict = Depends(get_current_user)):
    cat_map = {
        "update": "discussion",
        "article": "insight",
        "showcase": "insight",
        "job": "job",
        "rfq": "question",
        "insight": "insight",
        "question": "question",
        "event": "event",
    }
    category = cat_map.get(payload.post_type, "discussion")
    title = (payload.title.strip() or payload.content.strip()[:72])
    if len(title) < 4:
        title = f"منشور من {user['full_name']}"

    with get_db() as db:
        author_org_id = None
        if payload.linked_org_id:
            mem = db.execute(
                "SELECT 1 FROM organization_members WHERE org_id = ? AND user_id = ? AND status = 'active'",
                (payload.linked_org_id, user["id"]),
            ).fetchone()
            if not mem and not is_admin_user(user):
                raise HTTPException(status_code=403, detail="غير مصرح لك بالنشر باسم هذه المنشأة")
            author_org_id = payload.linked_org_id
        else:
            author_org_id = user.get("active_org_id")

        if payload.group_id:
            grp = db.execute("SELECT id, privacy FROM social_groups WHERE id = ? AND is_active = 1", (payload.group_id,)).fetchone()
            if not grp:
                raise HTTPException(status_code=404, detail="المجموعة غير موجودة")
            gm = db.execute(
                "SELECT status FROM social_group_members WHERE group_id = ? AND user_id = ?",
                (payload.group_id, user["id"]),
            ).fetchone()
            if (not gm or gm["status"] != "active") and not is_admin_user(user):
                raise HTTPException(status_code=403, detail="يجب الانضمام إلى المجموعة أولاً للنشر فيها")

        if payload.original_post_id:
            orig = db.execute("SELECT id, author_user_id FROM community_posts WHERE id = ? AND status = 'published'", (payload.original_post_id,)).fetchone()
            if not orig:
                raise HTTPException(status_code=404, detail="المنشور الأصلي غير موجود")
            db.execute("UPDATE community_posts SET shares_count = shares_count + 1 WHERE id = ?", (orig["id"],))
            if orig["author_user_id"] != user["id"]:
                notify_user(db, orig["author_user_id"], "system", "تمت إعادة نشر منشورك", f"قام {user['full_name']} بمشاركة منشورك", user.get("active_org_id"), f"feed:{orig['id']}")

        cur = db.execute(
            """
            INSERT INTO community_posts (
                author_user_id, author_org_id, category, post_type, title, content, tags,
                location, media_url, media_type, group_id, original_post_id, visibility, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'published')
            """,
            (
                user["id"],
                author_org_id,
                category,
                payload.post_type,
                title,
                payload.content.strip(),
                payload.tags.strip(),
                payload.location.strip(),
                _safe_url(payload.media_url),
                payload.media_type.strip(),
                payload.group_id,
                payload.original_post_id,
                payload.visibility,
            ),
        )
        post_id = cur.lastrowid
        if payload.group_id:
            db.execute("UPDATE social_groups SET posts_count = posts_count + 1 WHERE id = ?", (payload.group_id,))
        log_audit(db, user["id"], author_org_id, "SOCIAL_POST_CREATED", "community_post", post_id, payload.post_type)
        row = db.execute(
            """
            SELECT p.*, u.full_name AS author_name, u.account_type AS author_role,
                   u.is_verified AS author_verified, u.avatar_url AS author_avatar,
                   mp.headline AS author_headline, o.name AS author_org_name
            FROM community_posts p
            JOIN users u ON u.id = p.author_user_id
            LEFT JOIN member_profiles mp ON mp.user_id = u.id
            LEFT JOIN organizations o ON o.id = p.author_org_id
            WHERE p.id = ?
            """,
            (post_id,),
        ).fetchone()
    return dict(row) | {"my_reaction": None, "is_saved": False}


@router.put("/social/posts/{post_id}")
def update_social_post(post_id: int, payload: SocialPostUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT * FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        if post["author_user_id"] != user["id"] and not is_admin_user(user):
            raise HTTPException(status_code=403, detail="غير مصرح لك بتعديل هذا المنشور")
        new_title = payload.title.strip() if payload.title is not None else post["title"]
        new_content = payload.content.strip() if payload.content is not None else post["content"]
        new_tags = payload.tags.strip() if payload.tags is not None else post["tags"]
        db.execute(
            "UPDATE community_posts SET title = ?, content = ?, tags = ?, updated_at = datetime('now') WHERE id = ?",
            (new_title or new_content[:72], new_content, new_tags, post_id),
        )
    return {"message": "تم تحديث المنشور بنجاح", "id": post_id}


@router.delete("/social/posts/{post_id}")
def delete_social_post(post_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT author_user_id, group_id FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        if post["author_user_id"] != user["id"] and not is_admin_user(user):
            raise HTTPException(status_code=403, detail="غير مصرح لك بحذف هذا المنشور")
        db.execute("UPDATE community_posts SET status = 'removed' WHERE id = ?", (post_id,))
        if post["group_id"]:
            db.execute("UPDATE social_groups SET posts_count = MAX(0, posts_count - 1) WHERE id = ?", (post["group_id"],))
        log_audit(db, user["id"], user.get("active_org_id"), "SOCIAL_POST_REMOVED", "community_post", post_id, "")
    return {"message": "تم حذف المنشور"}


@router.post("/social/posts/{post_id}/react")
def react_social_post(post_id: int, payload: ReactionInput, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT id, author_user_id FROM community_posts WHERE id = ? AND status = 'published'", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        existing = db.execute(
            "SELECT id, reaction_type FROM community_reactions WHERE post_id = ? AND user_id = ?",
            (post_id, user["id"]),
        ).fetchone()
        if existing:
            if existing["reaction_type"] == payload.reaction_type:
                db.execute("DELETE FROM community_reactions WHERE id = ?", (existing["id"],))
                my_reaction = None
            else:
                db.execute("UPDATE community_reactions SET reaction_type = ? WHERE id = ?", (payload.reaction_type, existing["id"]))
                my_reaction = payload.reaction_type
        else:
            db.execute(
                "INSERT INTO community_reactions (post_id, user_id, reaction_type) VALUES (?, ?, ?)",
                (post_id, user["id"], payload.reaction_type),
            )
            my_reaction = payload.reaction_type
            if post["author_user_id"] != user["id"]:
                notify_user(db, post["author_user_id"], "system", "تفاعل جديد على منشورك", f"تفاعل {user['full_name']} مع منشورك", user.get("active_org_id"), f"feed:{post_id}")
        likes_count = db.execute("SELECT COUNT(*) AS c FROM community_reactions WHERE post_id = ?", (post_id,)).fetchone()["c"]
        db.execute("UPDATE community_posts SET reactions_count = ? WHERE id = ?", (likes_count, post_id))
    return {"likes_count": likes_count, "reactions_count": likes_count, "my_reaction": my_reaction}


@router.post("/social/posts/{post_id}/save")
def toggle_save_post(post_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT id FROM community_posts WHERE id = ? AND status = 'published'", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        existing = db.execute("SELECT id FROM saved_posts WHERE user_id = ? AND post_id = ?", (user["id"], post_id)).fetchone()
        if existing:
            db.execute("DELETE FROM saved_posts WHERE id = ?", (existing["id"],))
            is_saved = False
        else:
            db.execute("INSERT INTO saved_posts (user_id, post_id) VALUES (?, ?)", (user["id"], post_id))
            is_saved = True
        saves_count = db.execute("SELECT COUNT(*) AS c FROM saved_posts WHERE post_id = ?", (post_id,)).fetchone()["c"]
        db.execute("UPDATE community_posts SET saves_count = ? WHERE id = ?", (saves_count, post_id))
    return {"is_saved": is_saved, "saves_count": saves_count}


@router.get("/social/posts/{post_id}/comments")
def list_post_comments(post_id: int):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT c.*, u.full_name AS author_name, u.is_verified AS author_verified, u.avatar_url AS author_avatar
            FROM community_comments c
            JOIN users u ON u.id = c.author_user_id
            WHERE c.post_id = ? AND c.status = 'published'
            ORDER BY c.id ASC
            """,
            (post_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/social/posts/{post_id}/comments", status_code=status.HTTP_201_CREATED)
def add_post_comment(post_id: int, payload: SocialCommentCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        post = db.execute("SELECT id, author_user_id, group_id FROM community_posts WHERE id = ? AND status = 'published'", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        if not is_admin_user(user) and post["author_user_id"] != user["id"]:
            if _is_blocked(db, user["id"], post["author_user_id"]):
                raise HTTPException(status_code=403, detail="غير مصرح لك بالتعليق على هذا المنشور")
            if post["group_id"]:
                grp = db.execute("SELECT privacy FROM social_groups WHERE id = ?", (post["group_id"],)).fetchone()
                if grp and grp["privacy"] == "private":
                    gm = db.execute("SELECT status FROM social_group_members WHERE group_id = ? AND user_id = ?", (post["group_id"], user["id"])).fetchone()
                    if not gm or gm["status"] != "active":
                        raise HTTPException(status_code=403, detail="يجب الانضمام للمجموعة الخاصة أولاً للتعليق")
        cur = db.execute(
            """
            INSERT INTO community_comments (post_id, author_user_id, parent_comment_id, content, status)
            VALUES (?, ?, ?, ?, 'published')
            """,
            (post_id, user["id"], payload.parent_comment_id, payload.content.strip()),
        )
        cnt = db.execute("SELECT COUNT(*) AS c FROM community_comments WHERE post_id = ? AND status = 'published'", (post_id,)).fetchone()["c"]
        db.execute("UPDATE community_posts SET comments_count = ? WHERE id = ?", (cnt, post_id))
        if post["author_user_id"] != user["id"]:
            notify_user(db, post["author_user_id"], "system", "تعليق جديد على منشورك", f"علّق {user['full_name']}: {payload.content.strip()[:60]}", user.get("active_org_id"), f"feed:{post_id}")
        row = db.execute(
            """
            SELECT c.*, u.full_name AS author_name, u.is_verified AS author_verified, u.avatar_url AS author_avatar
            FROM community_comments c JOIN users u ON u.id = c.author_user_id WHERE c.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
    return dict(row) | {"comments_count": cnt}


# ---------- 3. Connections & Follows ----------
@router.get("/connections")
def list_connections(user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        accepted = db.execute(
            """
            SELECT uc.id AS connection_id, uc.responded_at,
                   u.id, u.full_name, u.account_type, u.is_verified, u.governorate, u.avatar_url,
                   mp.headline, mp.job_title, mp.company_name
            FROM user_connections uc
            JOIN users u ON u.id = CASE WHEN uc.requester_id = ? THEN uc.recipient_id ELSE uc.requester_id END
            LEFT JOIN member_profiles mp ON mp.user_id = u.id
            WHERE uc.status = 'accepted' AND (uc.requester_id = ? OR uc.recipient_id = ?) AND u.is_active = 1
            ORDER BY uc.responded_at DESC, uc.id DESC
            """,
            (uid, uid, uid),
        ).fetchall()
        incoming = db.execute(
            """
            SELECT uc.id AS connection_id, uc.note, uc.created_at,
                   u.id, u.full_name, u.account_type, u.is_verified, u.governorate, u.avatar_url,
                   mp.headline, mp.company_name
            FROM user_connections uc
            JOIN users u ON u.id = uc.requester_id
            LEFT JOIN member_profiles mp ON mp.user_id = u.id
            WHERE uc.status = 'pending' AND uc.recipient_id = ? AND u.is_active = 1
            ORDER BY uc.id DESC
            """,
            (uid,),
        ).fetchall()
        outgoing = db.execute(
            """
            SELECT uc.id AS connection_id, uc.note, uc.created_at,
                   u.id, u.full_name, u.account_type, u.is_verified, u.governorate, u.avatar_url,
                   mp.headline, mp.company_name
            FROM user_connections uc
            JOIN users u ON u.id = uc.recipient_id
            LEFT JOIN member_profiles mp ON mp.user_id = u.id
            WHERE uc.status = 'pending' AND uc.requester_id = ? AND u.is_active = 1
            ORDER BY uc.id DESC
            """,
            (uid,),
        ).fetchall()
        suggestions = db.execute(
            """
            SELECT u.id, u.full_name, u.account_type, u.is_verified, u.governorate, u.avatar_url,
                   mp.headline, mp.company_name, mp.skills
            FROM users u
            LEFT JOIN member_profiles mp ON mp.user_id = u.id
            WHERE u.is_active = 1 AND u.id != ?
              AND u.id NOT IN (
                  SELECT CASE WHEN requester_id = ? THEN recipient_id ELSE requester_id END
                  FROM user_connections WHERE requester_id = ? OR recipient_id = ?
              )
            ORDER BY u.is_verified DESC, (u.governorate = ?) DESC, u.id DESC
            LIMIT 12
            """,
            (uid, uid, uid, uid, user.get("governorate") or ""),
        ).fetchall()
        followed_orgs = db.execute(
            """
            SELECT o.id, o.name, o.org_type, o.governorate, o.verification_status, o.rating_avg
            FROM follows f JOIN organizations o ON o.id = f.target_id
            WHERE f.follower_user_id = ? AND f.target_type = 'org' AND o.is_active = 1
            """,
            (uid,),
        ).fetchall()
    return {
        "connections": [dict(r) for r in accepted],
        "incoming": [dict(r) for r in incoming],
        "outgoing": [dict(r) for r in outgoing],
        "suggestions": [dict(r) for r in suggestions],
        "followed_orgs": [dict(r) for r in followed_orgs],
    }


@router.post("/connections/request", status_code=status.HTTP_201_CREATED)
def send_connection_request(payload: ConnectionRequestInput, user: dict = Depends(get_current_user)):
    if payload.recipient_id == user["id"]:
        raise HTTPException(status_code=400, detail="لا يمكنك إرسال طلب تواصل لنفسك")
    with get_db() as db:
        target = db.execute("SELECT id, full_name FROM users WHERE id = ? AND is_active = 1", (payload.recipient_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        if not is_admin_user(user) and _is_blocked(db, user["id"], payload.recipient_id):
            raise HTTPException(status_code=403, detail="لا يمكن إرسال طلب تواصل بسبب إعدادات الحظر")
        existing = db.execute(
            """
            SELECT id, status FROM user_connections
            WHERE (requester_id = ? AND recipient_id = ?) OR (requester_id = ? AND recipient_id = ?)
            """,
            (user["id"], payload.recipient_id, payload.recipient_id, user["id"]),
        ).fetchone()
        if existing:
            if existing["status"] == "accepted":
                raise HTTPException(status_code=409, detail="أنتما متصلان بالفعل")
            if existing["status"] == "pending":
                raise HTTPException(status_code=409, detail="يوجد طلب تواصل معلق بالفعل")
            db.execute(
                "UPDATE user_connections SET requester_id = ?, recipient_id = ?, status = 'pending', note = ?, responded_at = NULL, created_at = datetime('now') WHERE id = ?",
                (user["id"], payload.recipient_id, payload.note.strip(), existing["id"]),
            )
            cid = existing["id"]
        else:
            cur = db.execute(
                "INSERT INTO user_connections (requester_id, recipient_id, status, note) VALUES (?, ?, 'pending', ?)",
                (user["id"], payload.recipient_id, payload.note.strip()),
            )
            cid = cur.lastrowid
        notify_user(db, payload.recipient_id, "system", "طلب تواصل مهني جديد", f"أرسل لك {user['full_name']} طلب تواصل", user.get("active_org_id"), "connections")
    return {"id": cid, "status": "pending", "message": "تم إرسال طلب التواصل بنجاح"}


@router.post("/connections/{connection_id}/respond")
def respond_connection(connection_id: int, payload: ConnectionRespondInput, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT * FROM user_connections WHERE id = ?", (connection_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="طلب التواصل غير موجود")
        if row["recipient_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="فقط مستلم الطلب يمكنه قبوله أو رفضه")
        if row["status"] != "pending":
            raise HTTPException(status_code=409, detail="تم التعامل مع هذا الطلب مسبقاً")
        new_status = "accepted" if payload.action == "accept" else "declined"
        db.execute("UPDATE user_connections SET status = ?, responded_at = datetime('now') WHERE id = ?", (new_status, connection_id))
        if new_status == "accepted":
            notify_user(db, row["requester_id"], "system", "تم قبول طلب التواصل", f"قبل {user['full_name']} طلب التواصل الخاص بك", user.get("active_org_id"), "connections")
    return {"id": connection_id, "status": new_status}


@router.delete("/connections/{connection_id}")
def remove_connection(connection_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT * FROM user_connections WHERE id = ?", (connection_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="السجل غير موجود")
        if user["id"] not in (row["requester_id"], row["recipient_id"]) and not is_admin_user(user):
            raise HTTPException(status_code=403, detail="غير مصرح لك بهذا الإجراء")
        db.execute("DELETE FROM user_connections WHERE id = ?", (connection_id,))
    return {"message": "تمت إزالة الاتصال"}


@router.post("/follows/toggle")
def toggle_follow(payload: FollowToggleInput, user: dict = Depends(get_current_user)):
    if payload.target_type == "user" and payload.target_id == user["id"]:
        raise HTTPException(status_code=400, detail="لا يمكنك متابعة نفسك")
    with get_db() as db:
        if payload.target_type == "user":
            exists = db.execute("SELECT 1 FROM users WHERE id = ? AND is_active = 1", (payload.target_id,)).fetchone()
        else:
            exists = db.execute("SELECT 1 FROM organizations WHERE id = ? AND is_active = 1", (payload.target_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="الكيان غير موجود")

        row = db.execute(
            "SELECT id FROM follows WHERE follower_user_id = ? AND target_type = ? AND target_id = ?",
            (user["id"], payload.target_type, payload.target_id),
        ).fetchone()
        if row:
            db.execute("DELETE FROM follows WHERE id = ?", (row["id"],))
            is_following = False
        else:
            db.execute(
                "INSERT INTO follows (follower_user_id, target_type, target_id) VALUES (?, ?, ?)",
                (user["id"], payload.target_type, payload.target_id),
            )
            is_following = True
        cnt = db.execute(
            "SELECT COUNT(*) AS c FROM follows WHERE target_type = ? AND target_id = ?",
            (payload.target_type, payload.target_id),
        ).fetchone()["c"]
    return {"is_following": is_following, "followers_count": cnt}


# ---------- 4. Direct Messaging (1-to-1) ----------
@router.get("/messages/unread-count")
def dm_unread_count(user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        cnt = db.execute(
            """
            SELECT COUNT(*) AS c FROM dm_messages m
            JOIN dm_conversations c ON c.id = m.conversation_id
            WHERE (c.user_a_id = ? OR c.user_b_id = ?) AND m.sender_user_id != ? AND m.is_read = 0
            """,
            (uid, uid, uid),
        ).fetchone()["c"]
    return {"unread_count": cnt}


@router.get("/messages/conversations")
def list_conversations(user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        rows = db.execute(
            """
            SELECT c.*,
                   u.id AS peer_id, u.full_name AS peer_name, u.account_type AS peer_role,
                   u.is_verified AS peer_verified, u.avatar_url AS peer_avatar,
                   mp.headline AS peer_headline,
                   (SELECT COUNT(*) FROM dm_messages m WHERE m.conversation_id = c.id AND m.sender_user_id != ? AND m.is_read = 0) AS unread_count
            FROM dm_conversations c
            JOIN users u ON u.id = CASE WHEN c.user_a_id = ? THEN c.user_b_id ELSE c.user_a_id END
            LEFT JOIN member_profiles mp ON mp.user_id = u.id
            WHERE c.user_a_id = ? OR c.user_b_id = ?
            ORDER BY c.last_message_at DESC, c.id DESC
            """,
            (uid, uid, uid, uid),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/messages/conversations")
def start_conversation(payload: ConversationStartInput, user: dict = Depends(get_current_user)):
    if payload.recipient_id == user["id"]:
        raise HTTPException(status_code=400, detail="لا يمكنك مراسلة نفسك")
    ua, ub = _canon_pair(user["id"], payload.recipient_id)
    with get_db() as db:
        target = db.execute("SELECT id, full_name FROM users WHERE id = ? AND is_active = 1", (payload.recipient_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        if not is_admin_user(user):
            if _is_blocked(db, user["id"], payload.recipient_id):
                raise HTTPException(status_code=403, detail="لا يمكن مراسلة هذا المستخدم بسبب إعدادات الحظر")
            pref = db.execute("SELECT allow_dm_from FROM user_preferences WHERE user_id = ?", (payload.recipient_id,)).fetchone()
            if pref and pref["allow_dm_from"] == "connections" and not _is_connected(db, user["id"], payload.recipient_id):
                raise HTTPException(status_code=403, detail="هذا المستخدم يقبل الرسائل من الاتصالات المهنية فقط")
        conv = db.execute("SELECT * FROM dm_conversations WHERE user_a_id = ? AND user_b_id = ?", (ua, ub)).fetchone()
        if not conv:
            cur = db.execute("INSERT INTO dm_conversations (user_a_id, user_b_id) VALUES (?, ?)", (ua, ub))
            conv_id = cur.lastrowid
        else:
            conv_id = conv["id"]
        if payload.initial_message.strip():
            msg = payload.initial_message.strip()
            db.execute(
                "INSERT INTO dm_messages (conversation_id, sender_user_id, body) VALUES (?, ?, ?)",
                (conv_id, user["id"], msg),
            )
            db.execute(
                "UPDATE dm_conversations SET last_message_at = datetime('now'), last_message_preview = ? WHERE id = ?",
                (msg[:120], conv_id),
            )
            notify_user(db, payload.recipient_id, "system", f"رسالة جديدة من {user['full_name']}", msg[:80], user.get("active_org_id"), f"messages:{conv_id}")
    return {"conversation_id": conv_id, "peer_id": payload.recipient_id, "peer_name": target["full_name"]}


@router.get("/messages/conversations/{conv_id}")
def get_conversation_messages(conv_id: int, user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        conv = db.execute("SELECT * FROM dm_conversations WHERE id = ?", (conv_id,)).fetchone()
        if not conv or uid not in (conv["user_a_id"], conv["user_b_id"]):
            raise HTTPException(status_code=404, detail="المحادثة غير موجودة أو غير مصرح بالوصول")
        peer_id = conv["user_b_id"] if conv["user_a_id"] == uid else conv["user_a_id"]
        db.execute(
            "UPDATE dm_messages SET is_read = 1, read_at = datetime('now') WHERE conversation_id = ? AND sender_user_id != ? AND is_read = 0",
            (conv_id, uid),
        )
        rows = db.execute(
            """
            SELECT m.*, u.full_name AS sender_name, u.avatar_url AS sender_avatar,
                   d.original_filename AS attachment_name
            FROM dm_messages m
            JOIN users u ON u.id = m.sender_user_id
            LEFT JOIN documents d ON d.id = m.attachment_doc_id
            WHERE m.conversation_id = ?
            ORDER BY m.id ASC
            LIMIT 200
            """,
            (conv_id,),
        ).fetchall()
    return {"conversation_id": conv_id, "messages": [dict(r) for r in rows]}


@router.post("/messages/conversations/{conv_id}", status_code=status.HTTP_201_CREATED)
def send_conversation_message(conv_id: int, payload: MessageSendInput, user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        conv = db.execute("SELECT * FROM dm_conversations WHERE id = ?", (conv_id,)).fetchone()
        if not conv or uid not in (conv["user_a_id"], conv["user_b_id"]):
            raise HTTPException(status_code=404, detail="المحادثة غير موجودة أو غير مصرح بالوصول")
        peer_id = conv["user_b_id"] if conv["user_a_id"] == uid else conv["user_a_id"]
        if not is_admin_user(user) and _is_blocked(db, uid, peer_id):
            raise HTTPException(status_code=403, detail="لا يمكن إرسال رسائل في هذه المحادثة بسبب الحظر")
        if payload.attachment_doc_id:
            doc = db.execute("SELECT owner_user_id FROM documents WHERE id = ?", (payload.attachment_doc_id,)).fetchone()
            if not doc or (doc["owner_user_id"] != uid and not is_admin_user(user)):
                raise HTTPException(status_code=403, detail="المرفق غير متاح أو غير مصرح به")
        body = payload.body.strip()
        cur = db.execute(
            "INSERT INTO dm_messages (conversation_id, sender_user_id, body, attachment_doc_id) VALUES (?, ?, ?, ?)",
            (conv_id, uid, body, payload.attachment_doc_id),
        )
        db.execute(
            "UPDATE dm_conversations SET last_message_at = datetime('now'), last_message_preview = ? WHERE id = ?",
            (body[:120], conv_id),
        )
        peer_id = conv["user_b_id"] if conv["user_a_id"] == uid else conv["user_a_id"]
        notify_user(db, peer_id, "system", f"رسالة جديدة من {user['full_name']}", body[:80], user.get("active_org_id"), f"messages:{conv_id}")
        row = db.execute(
            "SELECT m.*, u.full_name AS sender_name, u.avatar_url AS sender_avatar FROM dm_messages m JOIN users u ON u.id = m.sender_user_id WHERE m.id = ?",
            (cur.lastrowid,),
        ).fetchone()
    return dict(row)
