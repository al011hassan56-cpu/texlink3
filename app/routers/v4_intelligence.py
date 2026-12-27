"""TEXLINK 4.0 Intelligence, Trust, Advertising & Admin Control Router.

Covers:
- Honest Arabic/English AI Discovery & Matching Engine (no fake external LLM calls)
- Unified Individual & Company Verification Center
- Advertising & Sponsored Placements with real impression/click tracking
- Comprehensive TEXLINK 4.0 Admin Control & Platform Analytics
"""

import json
import os
import re
from pathlib import Path
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.config import settings
from app.database import get_db
from app.security import get_current_user, is_admin_user, optional_current_user, require_admin
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/v4", tags=["TEXLINK 4.0 Intelligence & Admin"])


# ---------- 1. Honest AI Discovery Engine ----------
_SYNONYMS: dict[str, list[str]] = {
    "مصنع": ["factory", "تصنيع", "انتاج", "إنتاج", "تشغيل", "خياطة", "ملابس", "cmt", "fob"],
    "factory": ["مصنع", "تصنيع", "garment", "production", "manufacturing"],
    "قماش": ["خامة", "خامات", "اقمشة", "أقمشة", "ميلتون", "فليس", "قطن", "fabric", "textile", "تيري", "جيرسي"],
    "fabric": ["قماش", "أقمشة", "ميلتون", "cotton", "textile", "مورد"],
    "مورد": ["supplier", "توريد", "خامات", "قماش", "غزل"],
    "شحن": ["لوجيستيات", "نقل", "carrier", "logistics", "توصيل"],
    "براند": ["brand", "علامة", "تصميم", "private", "label", "كولكشن"],
    "هودي": ["هوديز", "سويت", "ميلتون", "فليس", "شتوي", "hoodie"],
    "تيشيرت": ["جيرسي", "قطن", "صيفي", "tshirt", "t-shirt"],
    "كورس": ["دورة", "تعليم", "أكاديمية", "تدريب", "course", "academy"],
    "مصبغة": ["صباغة", "تجهيز", "طباعة", "تطريز", "dyeing"],
}

_INTENT_RULES: list[tuple[str, list[str]]] = [
    ("manufacturing", ["مصنع", "تصنيع", "خطوط", "انتاج", "إنتاج", "cmt", "fob", "خياطة", "factory"]),
    ("sourcing", ["قماش", "خامة", "خامات", "أقمشة", "مورد", "ميلتون", "قطن", "تيري", "fabric", "supplier", "rfq"]),
    ("logistics", ["شحن", "نقل", "لوجيستيات", "توصيل", "logistics", "carrier"]),
    ("learning", ["كورس", "دورة", "تعلم", "تدريب", "أكاديمية", "course", "academy"]),
    ("networking", ["خبير", "مصمم", "مهندس", "توظيف", "وظيفة", "تواصل", "مجتمع", "group"]),
]


def _normalize_ar(text: str) -> str:
    t = (text or "").lower()
    t = re.sub(r"[إأآا]", "ا", t)
    t = re.sub(r"[ىي]", "ي", t)
    t = re.sub(r"ة", "ه", t)
    t = re.sub(r"[^\w\s\u0600-\u06FF]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _expand_tokens(query: str) -> tuple[list[str], str]:
    norm = _normalize_ar(query)
    raw_tokens = [tok for tok in norm.split() if len(tok) >= 2]
    expanded: set[str] = set(raw_tokens)
    for tok in raw_tokens:
        for k, vals in _SYNONYMS.items():
            if _normalize_ar(k) == tok or tok in [_normalize_ar(v) for v in vals]:
                expanded.add(_normalize_ar(k))
                for v in vals:
                    expanded.add(_normalize_ar(v))
    intent = "general_discovery"
    best_hits = 0
    for intent_name, kws in _INTENT_RULES:
        hits = sum(1 for kw in kws if _normalize_ar(kw) in expanded)
        if hits > best_hits:
            best_hits = hits
            intent = intent_name
    return sorted(expanded), intent


def _score_text(tokens: list[str], title: str, body: str, verified: bool = False, rating: float = 0.0) -> tuple[int, list[str]]:
    nt = _normalize_ar(title)
    nb = _normalize_ar(body)
    score = 0
    reasons: list[str] = []
    matched: list[str] = []
    for tok in tokens:
        if tok in nt:
            score += 18
            matched.append(tok)
        elif tok in nb:
            score += 9
            matched.append(tok)
    if matched:
        reasons.append(f"تطابق في الكلمات المفتاحية: {', '.join(matched[:3])}")
    if verified:
        score += 10
        reasons.append("كيان/حساب موثّق")
    if rating and rating >= 4.0:
        score += round(rating * 2)
        reasons.append(f"تقييم مرتفع ({rating:.1f}/5)")
    return min(99, score), reasons


@router.get("/ai/discover")
def ai_discover(
    q: str = Query(..., min_length=2, max_length=200),
    scope: Literal["all", "companies", "professionals", "products", "rfqs", "groups", "media", "academy"] = Query(default="all"),
    user: dict | None = Depends(optional_current_user),
):
    tokens, intent = _expand_tokens(q)
    results: list[dict] = []

    with get_db() as db:
        if scope in ("all", "companies"):
            for r in db.execute(
                "SELECT id, name, org_type, governorate, specialties, description, verification_status, rating_avg FROM organizations WHERE is_active = 1"
            ).fetchall():
                sc, rs = _score_text(tokens, r["name"], f"{r['org_type']} {r['governorate']} {r['specialties']} {r['description']}", r["verification_status"] == "verified", float(r["rating_avg"] or 0))
                if sc >= 18:
                    results.append({"type": "company", "id": r["id"], "title": r["name"], "subtitle": f"{r['org_type']} • {r['governorate']}", "snippet": (r["specialties"] or r["description"] or "")[:140], "verified": r["verification_status"] == "verified", "score": sc, "reasons": rs})

        if scope in ("all", "professionals"):
            for r in db.execute(
                """
                SELECT u.id, u.full_name, u.account_type, u.governorate, u.is_verified,
                       mp.headline, mp.skills, mp.company_name
                FROM users u LEFT JOIN member_profiles mp ON mp.user_id = u.id
                WHERE u.is_active = 1 AND COALESCE(mp.visibility, 'public') != 'private'
                """ + ("" if user else " AND COALESCE(mp.visibility, 'public') = 'public'")
            ).fetchall():
                sc, rs = _score_text(tokens, r["full_name"], f"{r['account_type']} {r['governorate']} {r['headline'] or ''} {r['skills'] or ''} {r['company_name'] or ''}", bool(r["is_verified"]))
                if sc >= 18:
                    results.append({"type": "professional", "id": r["id"], "title": r["full_name"], "subtitle": r["headline"] or r["account_type"], "snippet": (r["skills"] or r["governorate"] or "")[:140], "verified": bool(r["is_verified"]), "score": sc, "reasons": rs})

        if scope in ("all", "products"):
            for r in db.execute(
                """
                SELECT c.id, c.name, c.category, c.material_composition, c.description, c.reference_price, c.unit,
                       o.name AS org_name, o.verification_status
                FROM catalog_items c JOIN organizations o ON o.id = c.org_id WHERE c.is_public = 1
                """
            ).fetchall():
                sc, rs = _score_text(tokens, r["name"], f"{r['category']} {r['material_composition']} {r['description']} {r['org_name']}", r["verification_status"] == "verified")
                if sc >= 18:
                    results.append({"type": "product", "id": r["id"], "title": r["name"], "subtitle": f"{r['org_name']} • {r['reference_price']} ج.م/{r['unit']}", "snippet": (r["material_composition"] or r["description"] or "")[:140], "verified": r["verification_status"] == "verified", "score": sc, "reasons": rs})

        if scope in ("all", "rfqs"):
            for r in db.execute("SELECT id, title, category, specifications, delivery_governorate FROM rfqs WHERE status IN ('open', 'evaluating')").fetchall():
                sc, rs = _score_text(tokens, r["title"], f"{r['category']} {r['specifications']} {r['delivery_governorate']}")
                if sc >= 18:
                    results.append({"type": "rfq", "id": r["id"], "title": r["title"], "subtitle": f"طلب عرض سعر • {r['delivery_governorate']}", "snippet": (r["specifications"] or "")[:140], "verified": False, "score": sc, "reasons": rs})

        if scope in ("all", "groups"):
            for r in db.execute("SELECT id, name, category, description, members_count FROM social_groups WHERE is_active = 1").fetchall():
                sc, rs = _score_text(tokens, r["name"], f"{r['category']} {r['description']}")
                if sc >= 18:
                    results.append({"type": "group", "id": r["id"], "title": r["name"], "subtitle": f"مجموعة • {r['members_count']} عضو", "snippet": (r["description"] or "")[:140], "verified": False, "score": sc, "reasons": rs})

        if scope in ("all", "media"):
            for r in db.execute("SELECT id, title, category, summary, tags FROM media_articles WHERE status = 'published'").fetchall():
                sc, rs = _score_text(tokens, r["title"], f"{r['category']} {r['summary']} {r['tags']}")
                if sc >= 18:
                    results.append({"type": "article", "id": r["id"], "title": r["title"], "subtitle": f"مقال • {r['category']}", "snippet": (r["summary"] or "")[:140], "verified": False, "score": sc, "reasons": rs})

        if scope in ("all", "academy"):
            for r in db.execute("SELECT id, title, category, level, summary, description FROM academy_courses WHERE status = 'published'").fetchall():
                sc, rs = _score_text(tokens, r["title"], f"{r['category']} {r['level']} {r['summary']} {r['description']}")
                if sc >= 18:
                    results.append({"type": "course", "id": r["id"], "title": r["title"], "subtitle": f"دورة • {r['level']}", "snippet": (r["summary"] or r["description"] or "")[:140], "verified": False, "score": sc, "reasons": rs})

        results.sort(key=lambda x: x["score"], reverse=True)
        top = results[:40]
        db.execute(
            "INSERT INTO discovery_logs (user_id, query_text, scope, intent_detected, results_count) VALUES (?, ?, ?, ?, ?)",
            (user["id"] if user else None, q.strip()[:200], scope, intent, len(top)),
        )

    return {
        "query": q,
        "intent_detected": intent,
        "expanded_terms": tokens[:12],
        "engine_mode": "deterministic_arabic_semantic_matcher",
        "external_llm_status": "configured" if os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY") else "unconfigured_local_engine_active",
        "total": len(top),
        "results": top,
    }


# ---------- 2. Unified Verification Center ----------
class VerificationSubmit(BaseModel):
    subject_type: Literal["user", "org"] = "user"
    subject_id: Optional[int] = None
    tier: Literal["standard", "business", "enterprise"] = "standard"
    notes: str = Field(default="", max_length=1200)
    document_ids: list[int] = Field(default_factory=list)


class VerificationReview(BaseModel):
    status: Literal["under_review", "approved", "rejected"]
    reviewer_notes: str = Field(default="", max_length=1000)


@router.get("/verification/mine")
def my_verifications(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM v4_verification_requests WHERE requested_by = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/verification/requests", status_code=status.HTTP_201_CREATED)
def submit_verification(payload: VerificationSubmit, user: dict = Depends(get_current_user)):
    subject_id = user["id"] if payload.subject_type == "user" else (payload.subject_id or user.get("active_org_id"))
    if not subject_id:
        raise HTTPException(status_code=400, detail="يرجى تحديد المنشأة المطلوب توثيقها")
    with get_db() as db:
        if payload.subject_type == "org":
            mem = db.execute(
                "SELECT role FROM organization_members WHERE org_id = ? AND user_id = ? AND status = 'active'",
                (subject_id, user["id"]),
            ).fetchone()
            if (not mem or mem["role"] not in ("owner", "manager")) and not is_admin_user(user):
                raise HTTPException(status_code=403, detail="فقط مالك أو مدير المنشأة يمكنه طلب التوثيق")
        cur = db.execute(
            """
            INSERT INTO v4_verification_requests (subject_type, subject_id, requested_by, tier, notes, document_ids_json, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
            """,
            (payload.subject_type, subject_id, user["id"], payload.tier, payload.notes.strip(), json.dumps(payload.document_ids[:10])),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "V4_VERIFICATION_SUBMITTED", payload.subject_type, subject_id, payload.tier)
    return {"id": cur.lastrowid, "status": "pending", "message": "تم تقديم طلب التوثيق بنجاح وسيتم مراجعته من الإدارة"}


@router.get("/verification/admin/requests")
def admin_list_verifications(status_filter: str | None = Query(default=None), _admin: dict = Depends(require_admin)):
    sql = """
        SELECT vr.*, u.full_name AS requester_name, u.email AS requester_email,
               o.name AS org_name
        FROM v4_verification_requests vr
        JOIN users u ON u.id = vr.requested_by
        LEFT JOIN organizations o ON vr.subject_type = 'org' AND o.id = vr.subject_id
        WHERE 1=1
    """
    params: list = []
    if status_filter:
        sql += " AND vr.status = ?"
        params.append(status_filter)
    sql += " ORDER BY (vr.status = 'pending') DESC, vr.id DESC LIMIT 100"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.put("/verification/admin/requests/{req_id}")
def admin_review_verification(req_id: int, payload: VerificationReview, admin: dict = Depends(require_admin)):
    with get_db() as db:
        vr = db.execute("SELECT * FROM v4_verification_requests WHERE id = ?", (req_id,)).fetchone()
        if not vr:
            raise HTTPException(status_code=404, detail="طلب التوثيق غير موجود")
        db.execute(
            """
            UPDATE v4_verification_requests
            SET status = ?, reviewer_id = ?, reviewer_notes = ?, reviewed_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, admin["id"], payload.reviewer_notes.strip(), req_id),
        )
        if payload.status == "approved":
            if vr["subject_type"] == "user":
                db.execute("UPDATE users SET is_verified = 1 WHERE id = ?", (vr["subject_id"],))
            else:
                db.execute(
                    "UPDATE organizations SET verification_status = 'verified', verified_by = ?, verified_at = datetime('now') WHERE id = ?",
                    (admin["id"], vr["subject_id"]),
                )
        notify_user(
            db,
            vr["requested_by"],
            "system",
            "تحديث حالة التوثيق",
            f"تم تحديث طلب التوثيق رقم #{req_id} إلى: {payload.status}",
            admin.get("active_org_id"),
            "verification",
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "V4_VERIFICATION_REVIEWED", vr["subject_type"], vr["subject_id"], payload.status)
    return {"id": req_id, "status": payload.status}


# ---------- 3. Advertising & Sponsorship System ----------
class AdCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    headline: str = Field(..., min_length=5, max_length=180)
    body_text: str = Field(default="", max_length=500)
    cta_label: str = Field(default="عرض التفاصيل", max_length=40)
    target_url: str = Field(default="", max_length=400)
    image_url: str = Field(default="", max_length=400)
    placement: Literal["feed", "directory", "market", "sidebar"] = "feed"
    target_roles: str = Field(default="", max_length=200)
    target_governorate: str = Field(default="", max_length=80)
    budget_egp: float = Field(default=0, ge=0)
    start_date: str = Field(default="", max_length=30)
    end_date: str = Field(default="", max_length=30)


class AdStatusUpdate(BaseModel):
    status: Literal["active", "paused", "rejected", "completed", "pending_review"]
    admin_notes: str = Field(default="", max_length=500)


@router.get("/ads/serve")
def serve_ads(
    placement: Literal["feed", "directory", "market", "sidebar"] = Query(default="feed"),
    limit: int = Query(default=2, ge=1, le=5),
    user: dict | None = Depends(optional_current_user),
):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT a.id, a.title, a.headline, a.body_text, a.cta_label, a.target_url, a.image_url,
                   a.placement, o.name AS org_name, o.verification_status AS org_verified
            FROM ad_campaigns a
            LEFT JOIN organizations o ON o.id = a.org_id
            WHERE a.status = 'active' AND a.placement = ?
            ORDER BY RANDOM() LIMIT ?
            """,
            (placement, limit),
        ).fetchall()
        items = []
        for r in rows:
            db.execute("UPDATE ad_campaigns SET impressions_count = impressions_count + 1 WHERE id = ?", (r["id"],))
            db.execute(
                "INSERT INTO ad_events (campaign_id, event_type, user_id, placement) VALUES (?, 'impression', ?, ?)",
                (r["id"], user["id"] if user else None, placement),
            )
            items.append(dict(r))
    return {"items": items, "placement": placement}


@router.post("/ads/{campaign_id}/click")
def track_ad_click(campaign_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        row = db.execute("SELECT id, target_url FROM ad_campaigns WHERE id = ? AND status = 'active'", (campaign_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الحملة غير نشطة")
        db.execute("UPDATE ad_campaigns SET clicks_count = clicks_count + 1 WHERE id = ?", (campaign_id,))
        db.execute(
            "INSERT INTO ad_events (campaign_id, event_type, user_id, placement) VALUES (?, 'click', ?, 'click')",
            (campaign_id, user["id"] if user else None),
        )
    return {"ok": True, "target_url": row["target_url"]}


@router.get("/ads/mine")
def list_my_ads(user: dict = Depends(get_current_user)):
    with get_db() as db:
        if is_admin_user(user):
            rows = db.execute(
                "SELECT a.*, u.full_name AS owner_name, o.name AS org_name FROM ad_campaigns a JOIN users u ON u.id = a.owner_user_id LEFT JOIN organizations o ON o.id = a.org_id ORDER BY a.id DESC LIMIT 100"
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT a.*, o.name AS org_name FROM ad_campaigns a LEFT JOIN organizations o ON o.id = a.org_id WHERE a.owner_user_id = ? ORDER BY a.id DESC",
                (user["id"],),
            ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        imp = int(d["impressions_count"] or 0)
        clk = int(d["clicks_count"] or 0)
        d["ctr_pct"] = round((clk / imp) * 100, 2) if imp > 0 else 0.0
        out.append(d)
    return out


@router.post("/ads", status_code=status.HTTP_201_CREATED)
def create_ad(payload: AdCreate, user: dict = Depends(get_current_user)):
    ad_status = "active" if is_admin_user(user) else "pending_review"
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO ad_campaigns (
                owner_user_id, org_id, title, headline, body_text, cta_label, target_url,
                image_url, placement, target_roles, target_governorate, budget_egp,
                start_date, end_date, status, approved_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                user.get("active_org_id"),
                payload.title.strip(),
                payload.headline.strip(),
                payload.body_text.strip(),
                payload.cta_label.strip(),
                payload.target_url.strip(),
                payload.image_url.strip(),
                payload.placement,
                payload.target_roles.strip(),
                payload.target_governorate.strip(),
                payload.budget_egp,
                payload.start_date.strip(),
                payload.end_date.strip(),
                ad_status,
                user["id"] if ad_status == "active" else None,
            ),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "AD_CAMPAIGN_CREATED", "ad_campaign", cur.lastrowid, ad_status)
    return {"id": cur.lastrowid, "status": ad_status, "message": "تم إطلاق الحملة" if ad_status == "active" else "تم إرسال الحملة للمراجعة الإدارية"}


@router.put("/ads/{campaign_id}/status")
def update_ad_status(campaign_id: int, payload: AdStatusUpdate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT owner_user_id FROM ad_campaigns WHERE id = ?", (campaign_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الحملة غير موجودة")
        db.execute(
            "UPDATE ad_campaigns SET status = ?, admin_notes = ?, approved_by = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.status, payload.admin_notes.strip(), admin["id"], campaign_id),
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "AD_CAMPAIGN_STATUS", "ad_campaign", campaign_id, payload.status)
    return {"id": campaign_id, "status": payload.status}


# ---------- 4. Platform Analytics & Admin Control ----------
@router.get("/admin/overview")
def v4_admin_overview(_admin: dict = Depends(require_admin)):
    with get_db() as db:
        def cnt(sql: str) -> int:
            return int(db.execute(sql).fetchone()["c"])

        metrics = {
            "users_total": cnt("SELECT COUNT(*) AS c FROM users"),
            "users_verified": cnt("SELECT COUNT(*) AS c FROM users WHERE is_verified = 1"),
            "organizations_total": cnt("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1"),
            "organizations_verified": cnt("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1 AND verification_status = 'verified'"),
            "posts_published": cnt("SELECT COUNT(*) AS c FROM community_posts WHERE status = 'published'"),
            "comments_total": cnt("SELECT COUNT(*) AS c FROM community_comments WHERE status = 'published'"),
            "connections_accepted": cnt("SELECT COUNT(*) AS c FROM user_connections WHERE status = 'accepted'"),
            "messages_total": cnt("SELECT COUNT(*) AS c FROM dm_messages"),
            "groups_active": cnt("SELECT COUNT(*) AS c FROM social_groups WHERE is_active = 1"),
            "media_published": cnt("SELECT COUNT(*) AS c FROM media_articles WHERE status = 'published'"),
            "media_pending": cnt("SELECT COUNT(*) AS c FROM media_articles WHERE status = 'pending_review'"),
            "academy_courses": cnt("SELECT COUNT(*) AS c FROM academy_courses WHERE status = 'published'"),
            "academy_enrollments": cnt("SELECT COUNT(*) AS c FROM academy_enrollments"),
            "academy_certificates": cnt("SELECT COUNT(*) AS c FROM academy_enrollments WHERE certificate_code IS NOT NULL"),
            "verifications_pending": cnt("SELECT COUNT(*) AS c FROM v4_verification_requests WHERE status = 'pending'"),
            "ads_active": cnt("SELECT COUNT(*) AS c FROM ad_campaigns WHERE status = 'active'"),
            "ads_pending": cnt("SELECT COUNT(*) AS c FROM ad_campaigns WHERE status = 'pending_review'"),
            "catalog_items": cnt("SELECT COUNT(*) AS c FROM catalog_items WHERE is_public = 1"),
            "rfqs_open": cnt("SELECT COUNT(*) AS c FROM rfqs WHERE status IN ('open', 'evaluating')"),
            "orders_total": cnt("SELECT COUNT(*) AS c FROM orders"),
            "discovery_queries": cnt("SELECT COUNT(*) AS c FROM discovery_logs"),
        }
        ad_totals = db.execute(
            "SELECT COALESCE(SUM(impressions_count),0) AS imp, COALESCE(SUM(clicks_count),0) AS clk FROM ad_campaigns"
        ).fetchone()
        top_queries = [
            dict(r)
            for r in db.execute(
                "SELECT query_text, intent_detected, COUNT(*) AS hits FROM discovery_logs GROUP BY query_text ORDER BY hits DESC LIMIT 10"
            ).fetchall()
        ]
        recent_audit = [
            dict(r)
            for r in db.execute(
                """
                SELECT a.id, a.action, a.entity_type, a.entity_id, a.details, a.created_at, u.email AS actor_email
                FROM audit_logs a LEFT JOIN users u ON u.id = a.actor_user_id
                ORDER BY a.id DESC LIMIT 20
                """
            ).fetchall()
        ]
    db_path = str(settings.DB_PATH)
    is_ephemeral = db_path.startswith("/tmp") or os.getenv("VERCEL") == "1"
    return {
        "platform": "TEXLINK 4.0",
        "metrics": metrics,
        "ads_summary": {
            "impressions": int(ad_totals["imp"]),
            "clicks": int(ad_totals["clk"]),
            "ctr_pct": round((int(ad_totals["clk"]) / int(ad_totals["imp"])) * 100, 2) if int(ad_totals["imp"]) > 0 else 0.0,
        },
        "top_discovery_queries": top_queries,
        "recent_audit": recent_audit,
        "system_health": {
            "env": settings.ENV,
            "db_path": Path(db_path).name,
            "db_ephemeral_warning": is_ephemeral,
            "secret_key_persistent": bool(os.getenv("TEXLINK_SECRET_KEY")),
            "external_llm": "configured" if (os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")) else "unconfigured",
            "payments": "disabled_direct_billing_only",
            "madar_dependency": "none_100_percent_independent",
        },
    }


@router.get("/analytics/me")
def my_analytics(user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        posts = db.execute(
            "SELECT COUNT(*) AS c, COALESCE(SUM(reactions_count),0) AS likes, COALESCE(SUM(comments_count),0) AS comments, COALESCE(SUM(shares_count),0) AS shares FROM community_posts WHERE author_user_id = ? AND status = 'published'",
            (uid,),
        ).fetchone()
        conns = db.execute("SELECT COUNT(*) AS c FROM user_connections WHERE status = 'accepted' AND (requester_id = ? OR recipient_id = ?)", (uid, uid)).fetchone()["c"]
        followers = db.execute("SELECT COUNT(*) AS c FROM follows WHERE target_type = 'user' AND target_id = ?", (uid,)).fetchone()["c"]
        certs = db.execute("SELECT COUNT(*) AS c FROM academy_enrollments WHERE user_id = ? AND certificate_code IS NOT NULL", (uid,)).fetchone()["c"]
        ads = db.execute("SELECT COALESCE(SUM(impressions_count),0) AS imp, COALESCE(SUM(clicks_count),0) AS clk FROM ad_campaigns WHERE owner_user_id = ?", (uid,)).fetchone()
    return {
        "posts_count": int(posts["c"]),
        "total_likes": int(posts["likes"]),
        "total_comments": int(posts["comments"]),
        "total_shares": int(posts["shares"]),
        "connections_count": int(conns),
        "followers_count": int(followers),
        "certificates_count": int(certs),
        "ad_impressions": int(ads["imp"]),
        "ad_clicks": int(ads["clk"]),
    }
