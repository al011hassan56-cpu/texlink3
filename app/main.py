import logging
import re
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.config import settings
from app.database import init_db
from app.routers import (
    admin,
    admin_bi,
    admin_ext,
    affiliate,
    auth,
    commerce_ext,
    community,
    demand_pool,
    digital,
    documents,
    finance,
    financing,
    institutional,
    manufacturing,
    marketplace,
    master_control,
    network,
    notifications,
    orders,
    organizations,
    procurement,
    public,
    texlink2,
    v4_ecosystem,
    v4_intelligence,
    v4_master,
    v4_social,
)

BASE_DIR = Path(__file__).resolve().parent.parent
logger = logging.getLogger("texlink")


def _bootstrap_admin_from_env() -> None:
    """Optionally bootstrap/update an admin account from environment variables only.
    Never stores or hardcodes any password in source code.
    """
    import os
    raw_id = (os.getenv("TEXLINK_ADMIN_USERNAME") or os.getenv("TEXLINK_ADMIN_EMAIL") or "").strip().lower()
    raw_pw = os.getenv("TEXLINK_ADMIN_PASSWORD") or ""
    if not raw_id or not raw_pw:
        return
    email = raw_id if "@" in raw_id else f"{raw_id}@texlink.eg"
    display_name = os.getenv("TEXLINK_ADMIN_NAME", raw_id.split("@")[0].title()).strip() or "Admin"
    from app.database import get_db
    from app.security import hash_password
    pw_hash = hash_password(raw_pw)
    with get_db() as db:
        existing = db.execute("SELECT id FROM users WHERE lower(email) = ?", (email,)).fetchone()
        if existing:
            db.execute(
                """
                UPDATE users
                SET password_hash = ?, platform_role = 'admin', account_type = 'super_admin',
                    is_verified = 1, is_active = 1, updated_at = datetime('now')
                WHERE id = ?
                """,
                (pw_hash, existing["id"]),
            )
        else:
            db.execute(
                """
                INSERT INTO users (full_name, email, phone, password_hash, platform_role, account_type, is_verified, is_active)
                VALUES (?, ?, '', ?, 'admin', 'super_admin', 1, 1)
                """,
                (display_name, email, pw_hash),
            )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.AUTO_SEED and settings.ENV.lower() != "production":
        from scripts.seed_demo import seed_if_empty
        seed_if_empty()
        from scripts.seed_v4 import seed_v4_if_empty
        seed_v4_if_empty()
    _bootstrap_admin_from_env()
    yield


app = FastAPI(
    title="TEXLINK 4.0 — Apparel Industry Social Network & B2B Platform",
    version="4.0.0",
    description="الشبكة المهنية والمنظومة التجارية والصناعية المستقلة لقطاع الملابس والنسيج",
    lifespan=lifespan,
)

_is_prod = settings.ENV.lower() == "production"
_exact_origins: list[str] = []
_wildcard_regex_parts: list[str] = []
for _o in settings.ALLOWED_ORIGINS:
    if _o == "*":
        if not _is_prod:
            _exact_origins.append("*")
    elif "*" in _o:
        # Convert patterns like https://*.hf.space safely to allow_origin_regex
        _wildcard_regex_parts.append(re.escape(_o).replace(r"\*", r"[a-zA-Z0-9-]+"))
    else:
        _exact_origins.append(_o)

if settings.ALLOWED_ORIGIN_REGEX:
    _wildcard_regex_parts.append(settings.ALLOWED_ORIGIN_REGEX)

_cors_regex = f"^({'|'.join(_wildcard_regex_parts)})$" if _wildcard_regex_parts else None
_allow_creds = not ("*" in _exact_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_exact_origins or (["*"] if (not _is_prod and not _cors_regex) else []),
    allow_origin_regex=_cors_regex,
    allow_credentials=_allow_creds,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Simple sliding-window in-memory rate limiter for abuse-sensitive endpoints
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_RATE_RULES: dict[str, tuple[int, int]] = {
    "/api/auth/login": (15, 60),
    "/api/auth/signup": (15, 300),
    "/api/auth/password-reset/request": (10, 300),
    "/api/public/service-requests": (15, 300),
    "/api/public/contact": (15, 300),
}


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = req_id

    if settings.RATE_LIMIT_ENABLED and request.method == "POST":
        rule = _RATE_RULES.get(request.url.path)
        if rule:
            max_hits, window_sec = rule
            client_ip = (request.client.host if request.client else "unknown")
            key = f"{request.url.path}:{client_ip}"
            now = time.monotonic()
            bucket = _RATE_BUCKETS[key]
            while bucket and (now - bucket[0]) > window_sec:
                bucket.popleft()
            if len(bucket) >= max_hits:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "تم تجاوز الحد المسموح من المحاولات، يرجى الانتظار قليلاً ثم المحاولة مجدداً", "request_id": req_id},
                    headers={"X-Request-ID": req_id, "Retry-After": str(window_sec)},
                )
            bucket.append(now)

    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    if settings.ALLOW_HF_IFRAME:
        response.headers["Content-Security-Policy"] = "frame-ancestors 'self' https://huggingface.co https://*.hf.space"
    else:
        response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if _is_prod:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    req_id = getattr(request.state, "request_id", "")
    errors = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
        errors.append({"field": loc, "message": err.get("msg", "قيمة غير صالحة")})
    return JSONResponse(
        status_code=422,
        content={"detail": "بيانات الإدخال غير صالحة", "errors": errors, "request_id": req_id},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    req_id = getattr(request.state, "request_id", "")
    logger.exception("Unhandled error [%s] on %s %s", req_id, request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "حدث خطأ داخلي غير متوقع، يرجى المحاولة لاحقاً", "request_id": req_id},
    )


app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Include all routers
app.include_router(auth.router)
app.include_router(public.router)
app.include_router(institutional.router)
app.include_router(organizations.router)
app.include_router(documents.router)
app.include_router(network.router)
app.include_router(marketplace.router)
app.include_router(commerce_ext.router)
app.include_router(procurement.router)
app.include_router(manufacturing.router)
app.include_router(demand_pool.router)
app.include_router(orders.router)
app.include_router(financing.router)
app.include_router(digital.router)
app.include_router(affiliate.router)
app.include_router(community.router)
app.include_router(finance.router)
app.include_router(notifications.router)
app.include_router(admin.router)
app.include_router(admin_ext.router)
app.include_router(admin_bi.router)
app.include_router(texlink2.router)
app.include_router(master_control.router)
app.include_router(v4_social.router)
app.include_router(v4_ecosystem.router)
app.include_router(v4_intelligence.router)
app.include_router(v4_master.router)


@app.get("/manifest.webmanifest")
def pwa_manifest():
    return JSONResponse(
        content={
            "name": "TEXLINK 4.0 — Apparel & Textile Network",
            "short_name": "TEXLINK",
            "description": "The Professional Social & Business Network for the Global Apparel & Textile Industry",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#111315",
            "theme_color": "#10B981",
            "dir": "rtl",
            "lang": "ar",
        },
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
def pwa_service_worker():
    from fastapi.responses import PlainTextResponse
    js = """// TEXLINK 4.0 Safe Static-Only Service Worker (never caches private API/auth responses)
const CACHE = 'texlink-v4-static-1';
const ASSETS = ['/static/css/texlink.css?v=4.0', '/static/css/v4.css?v=4.1'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ASSETS)).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api/')) return;
  if (url.pathname.startsWith('/static/')) {
    e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request)));
  }
});
"""
    return PlainTextResponse(js, media_type="application/javascript")


@app.get("/robots.txt")
def robots_txt():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(
        "User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /app\nSitemap: /sitemap.xml\n",
        media_type="text/plain",
    )


@app.get("/sitemap.xml")
def sitemap_xml(request: Request):
    from fastapi.responses import Response
    base = str(request.base_url).rstrip("/")
    urls = [f"{base}/", f"{base}/#directory", f"{base}/#market", f"{base}/#media", f"{base}/#academy", f"{base}/#events", f"{base}/#groups"]
    try:
        from app.database import get_db
        with get_db() as db:
            for r in db.execute("SELECT id FROM organizations WHERE is_active = 1 LIMIT 50").fetchall():
                urls.append(f"{base}/#company/{r['id']}")
            for r in db.execute("SELECT id FROM media_articles WHERE status = 'published' LIMIT 50").fetchall():
                urls.append(f"{base}/#media/{r['id']}")
            for r in db.execute("SELECT id FROM academy_courses WHERE status = 'published' LIMIT 50").fetchall():
                urls.append(f"{base}/#academy/{r['id']}")
            for r in db.execute("SELECT id FROM events WHERE status = 'published' LIMIT 50").fetchall():
                urls.append(f"{base}/#events/{r['id']}")
    except Exception:
        pass
    xml_items = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{xml_items}</urlset>'
    return Response(content=xml, media_type="application/xml")


@app.get("/api/health")
def health_check():
    import os
    db_path = str(settings.DB_PATH)
    return {
        "status": "ok",
        "app": "TEXLINK 4.0",
        "version": "4.0.0",
        "env": settings.ENV,
        "db_ephemeral": db_path.startswith("/tmp") or os.getenv("VERCEL") == "1",
        "secret_key_persistent": bool(os.getenv("TEXLINK_SECRET_KEY")),
        "madar_independent": True,
    }


def _landing_stats() -> dict:
    try:
        from app.database import get_db
        with get_db() as db:
            def _c(q: str) -> int:
                return int(db.execute(q).fetchone()["c"])
            return {
                "companies": _c("SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1"),
                "professionals": _c("SELECT COUNT(*) AS c FROM users WHERE is_active = 1"),
                "products": _c("SELECT COUNT(*) AS c FROM catalog_items WHERE is_public = 1"),
                "posts": _c("SELECT COUNT(*) AS c FROM community_posts WHERE status = 'published'"),
                "groups": _c("SELECT COUNT(*) AS c FROM social_groups WHERE is_active = 1"),
                "courses": _c("SELECT COUNT(*) AS c FROM academy_courses WHERE status = 'published'"),
                "articles": _c("SELECT COUNT(*) AS c FROM media_articles WHERE status = 'published'"),
                "events": _c("SELECT COUNT(*) AS c FROM events WHERE status = 'published'"),
            }
    except Exception:
        return {"companies": 0, "professionals": 0, "products": 0, "posts": 0, "groups": 0, "courses": 0, "articles": 0, "events": 0}


@app.get("/", response_class=HTMLResponse)
def serve_home(request: Request):
    return templates.TemplateResponse(request, "index.html", {"stats": _landing_stats()})


@app.get("/admin", response_class=HTMLResponse)
def serve_admin(request: Request):
    return templates.TemplateResponse(request, "index.html", {"stats": _landing_stats()})


@app.get("/app", response_class=HTMLResponse)
@app.get("/app/{path:path}", response_class=HTMLResponse)
def serve_workspace(request: Request, path: str = ""):
    return templates.TemplateResponse(request, "index.html", {"stats": _landing_stats()})
