"""TEXLINK 4.0 Ecosystem Router.

Covers:
- Unified Industry Directory (companies + professionals)
- Market Discovery Hub (products + RFQs + demand pools)
- Professional Groups (create/join/leave/manage/posts)
- Industry Media (articles, reports, trends, editorial approval, bookmarks/likes)
- TEXLINK Academy (courses, lessons, enrollment, progress tracking, certificates)
"""

import re
import secrets
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import get_current_user, is_admin_user, optional_current_user, require_admin
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/v4", tags=["TEXLINK 4.0 Ecosystem"])


def _slugify(text: str, prefix: str = "item") -> str:
    clean = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "-", (text or "").strip().lower()).strip("-")
    if not clean:
        clean = prefix
    return f"{clean[:40]}-{secrets.token_hex(3)}"


def _safe_url(url: str) -> str:
    u = (url or "").strip()
    return u if (u.startswith("/") or u.startswith("https://") or u.startswith("http://")) else ""


# ---------- 1. Unified Industry Directory ----------
@router.get("/directory")
def unified_directory(
    entity: Literal["all", "companies", "professionals"] = Query(default="all"),
    org_type: str | None = Query(default=None),
    account_type: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    verified_only: bool = Query(default=False),
    q: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    user: dict | None = Depends(optional_current_user),
):
    viewer_id = user["id"] if user else None
    companies: list[dict] = []
    professionals: list[dict] = []
    with get_db() as db:
        if entity in ("all", "companies"):
            sql = """
                SELECT o.id, o.name, o.slug, o.org_type, o.governorate, o.city,
                       o.description, o.specialties, o.verification_status, o.rating_avg,
                       o.rating_count, o.moq, o.logo_url,
                       (SELECT COUNT(*) FROM catalog_items c WHERE c.org_id = o.id AND c.is_public = 1) AS products_count,
                       (SELECT COUNT(*) FROM follows f WHERE f.target_type = 'org' AND f.target_id = o.id) AS followers_count
                FROM organizations o
                WHERE o.is_active = 1
            """
            params: list = []
            if org_type:
                sql += " AND o.org_type = ?"
                params.append(org_type)
            if governorate:
                sql += " AND o.governorate = ?"
                params.append(governorate)
            if verified_only:
                sql += " AND o.verification_status = 'verified'"
            if q and q.strip():
                like = f"%{q.strip()}%"
                sql += " AND (o.name LIKE ? OR o.specialties LIKE ? OR o.description LIKE ? OR o.city LIKE ?)"
                params.extend([like, like, like, like])
            sql += " ORDER BY (o.verification_status = 'verified') DESC, followers_count DESC, o.rating_avg DESC, o.id DESC LIMIT ?"
            params.append(limit)
            for r in db.execute(sql, params).fetchall():
                item = dict(r)
                item["is_following"] = bool(
                    viewer_id and db.execute(
                        "SELECT 1 FROM follows WHERE follower_user_id = ? AND target_type = 'org' AND target_id = ?",
                        (viewer_id, r["id"]),
                    ).fetchone()
                )
                companies.append(item)

        if entity in ("all", "professionals"):
            sql = """
                SELECT u.id, u.full_name, u.account_type, u.is_verified, u.governorate, u.avatar_url,
                       mp.headline, mp.job_title, mp.company_name, mp.skills, mp.open_to,
                       (SELECT COUNT(*) FROM follows f WHERE f.target_type = 'user' AND f.target_id = u.id) AS followers_count
                FROM users u
                LEFT JOIN member_profiles mp ON mp.user_id = u.id
                WHERE u.is_active = 1 AND COALESCE(mp.visibility, 'public') != 'private'
            """
            params = []
            if not user:
                sql += " AND COALESCE(mp.visibility, 'public') = 'public'"
            if account_type:
                sql += " AND u.account_type = ?"
                params.append(account_type)
            if governorate:
                sql += " AND u.governorate = ?"
                params.append(governorate)
            if verified_only:
                sql += " AND u.is_verified = 1"
            if q and q.strip():
                like = f"%{q.strip()}%"
                sql += " AND (u.full_name LIKE ? OR COALESCE(mp.headline,'') LIKE ? OR COALESCE(mp.skills,'') LIKE ? OR COALESCE(mp.company_name,'') LIKE ?)"
                params.extend([like, like, like, like])
            sql += " ORDER BY u.is_verified DESC, followers_count DESC, u.id DESC LIMIT ?"
            params.append(limit)
            for r in db.execute(sql, params).fetchall():
                item = dict(r)
                item["is_following"] = bool(
                    viewer_id and db.execute(
                        "SELECT 1 FROM follows WHERE follower_user_id = ? AND target_type = 'user' AND target_id = ?",
                        (viewer_id, r["id"]),
                    ).fetchone()
                )
                professionals.append(item)

        govs = [
            r["governorate"]
            for r in db.execute(
                "SELECT DISTINCT governorate FROM organizations WHERE is_active = 1 AND governorate != '' ORDER BY governorate"
            ).fetchall()
        ]
    return {
        "companies": companies,
        "professionals": professionals,
        "governorates": govs,
        "counts": {"companies": len(companies), "professionals": len(professionals)},
    }


# ---------- 2. Market Discovery Hub ----------
@router.get("/market/discover")
def market_discover(
    kind: Literal["all", "products", "rfqs", "pools"] = Query(default="all"),
    category: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=24, ge=1, le=80),
):
    products: list[dict] = []
    rfqs: list[dict] = []
    pools: list[dict] = []
    with get_db() as db:
        if kind in ("all", "products"):
            sql = """
                SELECT c.*, o.name AS org_name, o.governorate, o.verification_status AS org_verified
                FROM catalog_items c
                JOIN organizations o ON o.id = c.org_id
                WHERE c.is_public = 1 AND o.is_active = 1
            """
            params: list = []
            if category:
                sql += " AND c.category = ?"
                params.append(category)
            if governorate:
                sql += " AND o.governorate = ?"
                params.append(governorate)
            if q and q.strip():
                like = f"%{q.strip()}%"
                sql += " AND (c.name LIKE ? OR c.category LIKE ? OR c.material_composition LIKE ? OR c.description LIKE ? OR o.name LIKE ?)"
                params.extend([like, like, like, like, like])
            sql += " ORDER BY (o.verification_status = 'verified') DESC, c.id DESC LIMIT ?"
            params.append(limit)
            products = [dict(r) for r in db.execute(sql, params).fetchall()]

        if kind in ("all", "rfqs"):
            sql = """
                SELECT r.id, r.rfq_number, r.title, r.category, r.specifications, r.quantity,
                       r.unit, r.target_budget, r.delivery_governorate, r.deadline_date, r.status,
                       o.name AS buyer_name, o.verification_status AS buyer_verified
                FROM rfqs r JOIN organizations o ON o.id = r.buyer_org_id
                WHERE r.status IN ('open', 'evaluating')
            """
            params = []
            if category:
                sql += " AND r.category = ?"
                params.append(category)
            if governorate:
                sql += " AND r.delivery_governorate = ?"
                params.append(governorate)
            if q and q.strip():
                like = f"%{q.strip()}%"
                sql += " AND (r.title LIKE ? OR r.category LIKE ? OR r.specifications LIKE ?)"
                params.extend([like, like, like])
            sql += " ORDER BY r.id DESC LIMIT ?"
            params.append(limit)
            rfqs = [dict(r) for r in db.execute(sql, params).fetchall()]

        if kind in ("all", "pools"):
            sql = """
                SELECT dp.*, o.name AS creator_org_name
                FROM demand_pools dp JOIN organizations o ON o.id = dp.creator_org_id
                WHERE dp.status IN ('open', 'target_reached')
            """
            params = []
            if category:
                sql += " AND dp.category = ?"
                params.append(category)
            if q and q.strip():
                like = f"%{q.strip()}%"
                sql += " AND (dp.title LIKE ? OR dp.category LIKE ? OR dp.specifications LIKE ?)"
                params.extend([like, like, like])
            sql += " ORDER BY dp.id DESC LIMIT ?"
            params.append(limit)
            pools = [dict(r) for r in db.execute(sql, params).fetchall()]

        cats = [
            r["category"]
            for r in db.execute("SELECT DISTINCT category FROM catalog_items WHERE is_public = 1 ORDER BY category").fetchall()
        ]
    return {"products": products, "rfqs": rfqs, "pools": pools, "categories": cats}


# ---------- 3. Professional Groups ----------
class GroupCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    category: str = Field(default="manufacturing", max_length=60)
    description: str = Field(default="", max_length=1200)
    rules: str = Field(default="", max_length=1200)
    privacy: Literal["public", "private"] = "public"
    cover_url: str = Field(default="", max_length=400)


@router.get("/groups")
def list_groups(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    mine: bool = Query(default=False),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT g.*, u.full_name AS creator_name
        FROM social_groups g
        JOIN users u ON u.id = g.created_by
        WHERE g.is_active = 1
    """
    params: list = []
    if category:
        sql += " AND g.category = ?"
        params.append(category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (g.name LIKE ? OR g.description LIKE ? OR g.category LIKE ?)"
        params.extend([like, like, like])
    if mine and user:
        sql += " AND g.id IN (SELECT group_id FROM social_group_members WHERE user_id = ? AND status = 'active')"
        params.append(user["id"])
    sql += " ORDER BY g.members_count DESC, g.id DESC LIMIT 60"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
        my_memberships = {}
        if user:
            for m in db.execute(
                "SELECT group_id, role, status FROM social_group_members WHERE user_id = ?",
                (user["id"],),
            ).fetchall():
                my_memberships[m["group_id"]] = {"role": m["role"], "status": m["status"]}
    return [dict(r) | {"my_membership": my_memberships.get(r["id"])} for r in rows]


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_group(payload: GroupCreate, user: dict = Depends(get_current_user)):
    slug = _slugify(payload.name, "grp")
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO social_groups (name, slug, category, description, rules, cover_url, privacy, created_by, members_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                payload.name.strip(),
                slug,
                payload.category.strip(),
                payload.description.strip(),
                payload.rules.strip(),
                _safe_url(payload.cover_url),
                payload.privacy,
                user["id"],
            ),
        )
        gid = cur.lastrowid
        db.execute(
            "INSERT INTO social_group_members (group_id, user_id, role, status) VALUES (?, ?, 'admin', 'active')",
            (gid, user["id"]),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "GROUP_CREATED", "social_group", gid, payload.name)
    return {"id": gid, "slug": slug, "name": payload.name.strip(), "message": "تم إنشاء المجموعة بنجاح"}


@router.get("/groups/{group_id}")
def get_group_detail(group_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        g = db.execute(
            "SELECT g.*, u.full_name AS creator_name FROM social_groups g JOIN users u ON u.id = g.created_by WHERE g.id = ? AND g.is_active = 1",
            (group_id,),
        ).fetchone()
        if not g:
            raise HTTPException(status_code=404, detail="المجموعة غير موجودة")
        d = dict(g)
        my_mem = None
        if user:
            m = db.execute(
                "SELECT role, status FROM social_group_members WHERE group_id = ? AND user_id = ?",
                (group_id, user["id"]),
            ).fetchone()
            my_mem = dict(m) if m else None
        d["my_membership"] = my_mem
        is_member = bool(my_mem and my_mem.get("status") == "active")
        if g["privacy"] == "private" and not is_member and not is_admin_user(user):
            d["members"] = []
            d["members_restricted"] = True
        else:
            members = db.execute(
                """
                SELECT gm.role, gm.status, gm.joined_at, u.id, u.full_name, u.is_verified, u.account_type, mp.headline
                FROM social_group_members gm
                JOIN users u ON u.id = gm.user_id
                LEFT JOIN member_profiles mp ON mp.user_id = u.id
                WHERE gm.group_id = ? AND gm.status = 'active'
                ORDER BY (gm.role = 'admin') DESC, gm.id ASC LIMIT 50
                """,
                (group_id,),
            ).fetchall()
            d["members"] = [dict(r) for r in members]
            d["members_restricted"] = False
    return d


@router.post("/groups/{group_id}/join")
def join_group(group_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        g = db.execute("SELECT id, privacy, created_by, name FROM social_groups WHERE id = ? AND is_active = 1", (group_id,)).fetchone()
        if not g:
            raise HTTPException(status_code=404, detail="المجموعة غير موجودة")
        existing = db.execute(
            "SELECT id, status FROM social_group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user["id"]),
        ).fetchone()
        if existing:
            return {"status": existing["status"], "message": "أنت عضو بالفعل أو طلبك قيد المراجعة"}
        st = "pending" if g["privacy"] == "private" else "active"
        db.execute(
            "INSERT INTO social_group_members (group_id, user_id, role, status) VALUES (?, ?, 'member', ?)",
            (group_id, user["id"], st),
        )
        if st == "active":
            db.execute("UPDATE social_groups SET members_count = members_count + 1 WHERE id = ?", (group_id,))
        else:
            notify_user(db, g["created_by"], "system", "طلب انضمام لمجموعة", f"طلب {user['full_name']} الانضمام إلى {g['name']}", user.get("active_org_id"), f"group:{group_id}")
    return {"status": st, "message": "تم الانضمام للمجموعة بنجاح" if st == "active" else "تم إرسال طلب الانضمام للمشرف"}


@router.post("/groups/{group_id}/leave")
def leave_group(group_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        existing = db.execute(
            "SELECT id, status FROM social_group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user["id"]),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="لست عضواً في هذه المجموعة")
        db.execute("DELETE FROM social_group_members WHERE id = ?", (existing["id"],))
        if existing["status"] == "active":
            db.execute("UPDATE social_groups SET members_count = MAX(0, members_count - 1) WHERE id = ?", (group_id,))
    return {"message": "تمت مغادرة المجموعة"}


# ---------- 4. Industry Media ----------
class ArticleCreate(BaseModel):
    title: str = Field(..., min_length=5, max_length=220)
    summary: str = Field(default="", max_length=500)
    content: str = Field(..., min_length=20, max_length=20000)
    category: Literal["news", "report", "trend", "case_study", "interview", "video"] = "news"
    cover_url: str = Field(default="", max_length=400)
    external_media_url: str = Field(default="", max_length=500)
    tags: str = Field(default="", max_length=300)


class ArticleModerate(BaseModel):
    status: Literal["published", "rejected", "archived", "pending_review"]
    is_featured: Optional[bool] = None


@router.get("/media/articles")
def list_articles(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    include_all: bool = Query(default=False),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT a.id, a.slug, a.title, a.summary, a.category, a.cover_url, a.external_media_url,
               a.tags, a.status, a.is_featured, a.views_count, a.likes_count, a.published_at,
               a.created_at, u.full_name AS author_name, u.is_verified AS author_verified,
               o.name AS author_org_name
        FROM media_articles a
        JOIN users u ON u.id = a.author_user_id
        LEFT JOIN organizations o ON o.id = a.author_org_id
        WHERE 1=1
    """
    params: list = []
    if not (include_all and is_admin_user(user)):
        sql += " AND a.status = 'published'"
    if category:
        sql += " AND a.category = ?"
        params.append(category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (a.title LIKE ? OR a.summary LIKE ? OR a.tags LIKE ? OR a.content LIKE ?)"
        params.extend([like, like, like, like])
    sql += " ORDER BY a.is_featured DESC, a.id DESC LIMIT 60"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.get("/media/articles/{article_id}")
def get_article(article_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        row = db.execute(
            """
            SELECT a.*, u.full_name AS author_name, u.is_verified AS author_verified, o.name AS author_org_name
            FROM media_articles a
            JOIN users u ON u.id = a.author_user_id
            LEFT JOIN organizations o ON o.id = a.author_org_id
            WHERE a.id = ?
            """,
            (article_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="المقال غير موجود")
        if row["status"] != "published" and not (user and (user["id"] == row["author_user_id"] or is_admin_user(user))):
            raise HTTPException(status_code=403, detail="المقال غير منشور بعد")
        db.execute("UPDATE media_articles SET views_count = views_count + 1 WHERE id = ?", (article_id,))
        d = dict(row)
        d["views_count"] = int(d["views_count"]) + 1
        d["is_liked"] = bool(user and db.execute("SELECT 1 FROM media_bookmarks WHERE user_id = ? AND article_id = ? AND is_like = 1", (user["id"], article_id)).fetchone())
        d["is_bookmarked"] = bool(user and db.execute("SELECT 1 FROM media_bookmarks WHERE user_id = ? AND article_id = ? AND is_like = 0", (user["id"], article_id)).fetchone())
    return d


@router.post("/media/articles", status_code=status.HTTP_201_CREATED)
def create_article(payload: ArticleCreate, user: dict = Depends(get_current_user)):
    art_status = "published" if is_admin_user(user) else "pending_review"
    slug = _slugify(payload.title, "art")
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO media_articles (
                slug, title, summary, content, category, cover_url, external_media_url,
                tags, author_user_id, author_org_id, status, published_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CASE WHEN ? = 'published' THEN datetime('now') ELSE NULL END)
            """,
            (
                slug,
                payload.title.strip(),
                payload.summary.strip() or payload.content.strip()[:160],
                payload.content.strip(),
                payload.category,
                _safe_url(payload.cover_url),
                _safe_url(payload.external_media_url),
                payload.tags.strip(),
                user["id"],
                user.get("active_org_id"),
                art_status,
                art_status,
            ),
        )
        aid = cur.lastrowid
        log_audit(db, user["id"], user.get("active_org_id"), "MEDIA_ARTICLE_CREATED", "media_article", aid, art_status)
    return {"id": aid, "status": art_status, "message": "تم نشر المقال" if art_status == "published" else "تم إرسال المقال للمراجعة التحريرية"}


@router.post("/media/articles/{article_id}/toggle")
def toggle_article_bookmark(article_id: int, kind: Literal["like", "bookmark"] = Query(default="like"), user: dict = Depends(get_current_user)):
    is_like = 1 if kind == "like" else 0
    with get_db() as db:
        art = db.execute("SELECT id, status, author_user_id FROM media_articles WHERE id = ?", (article_id,)).fetchone()
        if not art:
            raise HTTPException(status_code=404, detail="المقال غير موجود")
        if art["status"] != "published" and art["author_user_id"] != user["id"] and not is_admin_user(user):
            raise HTTPException(status_code=403, detail="المقال غير منشور بعد")
        existing = db.execute(
            "SELECT id FROM media_bookmarks WHERE user_id = ? AND article_id = ? AND is_like = ?",
            (user["id"], article_id, is_like),
        ).fetchone()
        if existing:
            db.execute("DELETE FROM media_bookmarks WHERE id = ?", (existing["id"],))
            active = False
        else:
            db.execute("INSERT INTO media_bookmarks (user_id, article_id, is_like) VALUES (?, ?, ?)", (user["id"], article_id, is_like))
            active = True
        likes = db.execute("SELECT COUNT(*) AS c FROM media_bookmarks WHERE article_id = ? AND is_like = 1", (article_id,)).fetchone()["c"]
        db.execute("UPDATE media_articles SET likes_count = ? WHERE id = ?", (likes, article_id))
    return {"active": active, "likes_count": likes}


@router.put("/media/articles/{article_id}/moderate")
def moderate_article(article_id: int, payload: ArticleModerate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT id FROM media_articles WHERE id = ?", (article_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="المقال غير موجود")
        if payload.is_featured is not None:
            db.execute("UPDATE media_articles SET is_featured = ? WHERE id = ?", (1 if payload.is_featured else 0, article_id))
        db.execute(
            """
            UPDATE media_articles
            SET status = ?, published_at = CASE WHEN ? = 'published' AND published_at IS NULL THEN datetime('now') ELSE published_at END,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.status, article_id),
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "MEDIA_ARTICLE_MODERATED", "media_article", article_id, payload.status)
    return {"id": article_id, "status": payload.status}


# ---------- 5. TEXLINK Academy ----------
class CourseCreate(BaseModel):
    title: str = Field(..., min_length=4, max_length=200)
    category: str = Field(default="manufacturing", max_length=60)
    level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    summary: str = Field(default="", max_length=400)
    description: str = Field(default="", max_length=5000)
    instructor_name: str = Field(default="فريق TEXLINK Academy", max_length=120)
    duration_minutes: int = Field(default=60, ge=5, le=2000)
    cover_url: str = Field(default="", max_length=400)


class LessonCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    content: str = Field(..., min_length=10, max_length=15000)
    video_url: str = Field(default="", max_length=500)
    duration_minutes: int = Field(default=10, ge=1, le=240)
    sort_order: int = Field(default=1, ge=1)


@router.get("/academy/courses")
def list_courses(
    category: str | None = Query(default=None),
    level: str | None = Query(default=None),
    q: str | None = Query(default=None),
    user: dict | None = Depends(optional_current_user),
):
    sql = """
        SELECT c.*,
               (SELECT COUNT(*) FROM academy_lessons l WHERE l.course_id = c.id) AS lessons_count
        FROM academy_courses c
        WHERE c.status = 'published'
    """
    params: list = []
    if category:
        sql += " AND c.category = ?"
        params.append(category)
    if level:
        sql += " AND c.level = ?"
        params.append(level)
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (c.title LIKE ? OR c.summary LIKE ? OR c.description LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY c.is_featured DESC, c.id DESC LIMIT 60"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
        my_enr = {}
        if user:
            for e in db.execute(
                "SELECT course_id, progress_pct, status, certificate_code FROM academy_enrollments WHERE user_id = ?",
                (user["id"],),
            ).fetchall():
                my_enr[e["course_id"]] = dict(e)
    return [dict(r) | {"my_enrollment": my_enr.get(r["id"])} for r in rows]


@router.post("/academy/courses", status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseCreate, admin: dict = Depends(require_admin)):
    slug = _slugify(payload.title, "course")
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO academy_courses (
                slug, title, category, level, summary, description, cover_url,
                instructor_name, instructor_user_id, duration_minutes, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'published')
            """,
            (
                slug,
                payload.title.strip(),
                payload.category.strip(),
                payload.level,
                payload.summary.strip(),
                payload.description.strip(),
                _safe_url(payload.cover_url),
                payload.instructor_name.strip(),
                admin["id"],
                payload.duration_minutes,
            ),
        )
        cid = cur.lastrowid
        log_audit(db, admin["id"], admin.get("active_org_id"), "ACADEMY_COURSE_CREATED", "academy_course", cid, payload.title)
    return {"id": cid, "slug": slug, "message": "تم إنشاء الدورة التدريبية"}


@router.get("/academy/courses/{course_id}")
def get_course_detail(course_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        c = db.execute("SELECT * FROM academy_courses WHERE id = ? AND status = 'published'", (course_id,)).fetchone()
        if not c:
            raise HTTPException(status_code=404, detail="الدورة غير موجودة")
        lessons = [dict(r) for r in db.execute("SELECT * FROM academy_lessons WHERE course_id = ? ORDER BY sort_order ASC, id ASC", (course_id,)).fetchall()]
        enr = None
        completed_ids: set[int] = set()
        if user:
            erow = db.execute("SELECT * FROM academy_enrollments WHERE course_id = ? AND user_id = ?", (course_id, user["id"])).fetchone()
            if erow:
                enr = dict(erow)
                completed_ids = {
                    r["lesson_id"]
                    for r in db.execute("SELECT lesson_id FROM academy_lesson_progress WHERE enrollment_id = ?", (erow["id"],)).fetchall()
                }
        for ls in lessons:
            ls["is_completed"] = ls["id"] in completed_ids
    return dict(c) | {"lessons": lessons, "my_enrollment": enr}


@router.post("/academy/courses/{course_id}/lessons", status_code=status.HTTP_201_CREATED)
def add_lesson(course_id: int, payload: LessonCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        c = db.execute("SELECT id FROM academy_courses WHERE id = ?", (course_id,)).fetchone()
        if not c:
            raise HTTPException(status_code=404, detail="الدورة غير موجودة")
        cur = db.execute(
            """
            INSERT INTO academy_lessons (course_id, sort_order, title, content, video_url, duration_minutes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (course_id, payload.sort_order, payload.title.strip(), payload.content.strip(), _safe_url(payload.video_url), payload.duration_minutes),
        )
    return {"id": cur.lastrowid, "message": "تم إضافة الدرس"}


@router.post("/academy/courses/{course_id}/enroll")
def enroll_course(course_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        c = db.execute("SELECT id FROM academy_courses WHERE id = ? AND status = 'published'", (course_id,)).fetchone()
        if not c:
            raise HTTPException(status_code=404, detail="الدورة غير موجودة")
        existing = db.execute("SELECT * FROM academy_enrollments WHERE course_id = ? AND user_id = ?", (course_id, user["id"])).fetchone()
        if existing:
            return dict(existing) | {"message": "أنت مسجل بالفعل في هذه الدورة"}
        cur = db.execute(
            "INSERT INTO academy_enrollments (course_id, user_id, progress_pct, status) VALUES (?, ?, 0, 'active')",
            (course_id, user["id"]),
        )
        db.execute("UPDATE academy_courses SET enrollments_count = enrollments_count + 1 WHERE id = ?", (course_id,))
    return {"id": cur.lastrowid, "course_id": course_id, "progress_pct": 0, "status": "active", "message": "تم التسجيل في الدورة بنجاح"}


@router.post("/academy/courses/{course_id}/lessons/{lesson_id}/complete")
def complete_lesson(course_id: int, lesson_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        enr = db.execute("SELECT * FROM academy_enrollments WHERE course_id = ? AND user_id = ?", (course_id, user["id"])).fetchone()
        if not enr:
            raise HTTPException(status_code=400, detail="يجب التسجيل في الدورة أولاً")
        ls = db.execute("SELECT id FROM academy_lessons WHERE id = ? AND course_id = ?", (lesson_id, course_id)).fetchone()
        if not ls:
            raise HTTPException(status_code=404, detail="الدرس غير موجود")
        db.execute(
            "INSERT OR IGNORE INTO academy_lesson_progress (enrollment_id, lesson_id) VALUES (?, ?)",
            (enr["id"], lesson_id),
        )
        total = db.execute("SELECT COUNT(*) AS c FROM academy_lessons WHERE course_id = ?", (course_id,)).fetchone()["c"]
        done = db.execute("SELECT COUNT(*) AS c FROM academy_lesson_progress WHERE enrollment_id = ?", (enr["id"],)).fetchone()["c"]
        pct = min(100, round((done / max(total, 1)) * 100))
        cert = enr["certificate_code"]
        new_status = enr["status"]
        if pct >= 100 and not cert:
            cert = f"TXA-{course_id}-{user['id']}-{secrets.token_hex(3).upper()}"
            new_status = "completed"
            db.execute(
                "UPDATE academy_enrollments SET progress_pct = 100, status = 'completed', certificate_code = ?, completed_at = datetime('now') WHERE id = ?",
                (cert, enr["id"]),
            )
            notify_user(db, user["id"], "system", "تهانينا! صدرت شهادة إتمام الدورة", f"كود الشهادة: {cert}", user.get("active_org_id"), f"academy:{course_id}")
        else:
            db.execute("UPDATE academy_enrollments SET progress_pct = ? WHERE id = ?", (pct, enr["id"]))
    return {"progress_pct": pct, "status": new_status, "certificate_code": cert}


@router.get("/academy/my-certificates")
def my_certificates(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT e.*, c.title AS course_title, c.category, c.level, c.instructor_name
            FROM academy_enrollments e JOIN academy_courses c ON c.id = e.course_id
            WHERE e.user_id = ?
            ORDER BY e.enrolled_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]
