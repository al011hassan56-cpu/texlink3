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
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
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
    enterprise_admin,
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
    v4_growth,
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

_is_prod = settings.is_production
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

app.add_middleware(GZipMiddleware, minimum_size=500)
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
    "/api/public/order-requests": (10, 300),
    "/api/public/analytics/event": (60, 60),
    "/api/public/contact": (15, 300),
}


def _is_trusted_origin(origin_value: str, request: Request) -> bool:
    """Check whether an Origin/Referer URL matches this server or an explicitly allowed origin."""
    from urllib.parse import urlparse
    try:
        parsed = urlparse(origin_value)
        if not parsed.scheme or not parsed.netloc:
            return False
        candidate = f"{parsed.scheme}://{parsed.netloc}".lower()
    except Exception:
        return False

    # Same host as the incoming request (supports proxies via Host header)
    req_host = (request.headers.get("host") or "").strip().lower()
    if req_host and parsed.netloc.lower() == req_host:
        return True
    if candidate in {o.lower().rstrip("/") for o in _exact_origins if o != "*"}:
        return True
    if _cors_regex and re.match(_cors_regex, candidate):
        return True
    return False


_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_CSP_FRAME_ANCESTORS = (
    "frame-ancestors 'self' https://huggingface.co https://*.hf.space"
    if settings.ALLOW_HF_IFRAME
    else "frame-ancestors 'none'"
)
_FULL_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob: https:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    f"{_CSP_FRAME_ANCESTORS}"
)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = req_id

    # CSRF protection for cookie-authenticated unsafe requests (Bearer API clients unaffected)
    if (
        request.method in _UNSAFE_METHODS
        and request.cookies.get("texlink_token")
        and not (request.headers.get("Authorization") or "").startswith("Bearer ")
    ):
        origin_hdr = (request.headers.get("Origin") or "").strip()
        referer_hdr = (request.headers.get("Referer") or "").strip()
        source = origin_hdr or referer_hdr
        if source and not _is_trusted_origin(source, request):
            return JSONResponse(
                status_code=403,
                content={"detail": "تم رفض الطلب لعدم تطابق مصدر الحماية (CSRF)", "request_id": req_id},
                headers={"X-Request-ID": req_id},
            )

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
    response.headers["Content-Security-Policy"] = _FULL_CSP
    if not settings.ALLOW_HF_IFRAME:
        response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/static/") and response.status_code == 200:
        if request.query_params.get("v"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers.setdefault("Cache-Control", "public, max-age=3600, stale-while-revalidate=86400")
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
app.include_router(enterprise_admin.router)
app.include_router(texlink2.router)
app.include_router(master_control.router)
app.include_router(v4_social.router)
app.include_router(v4_ecosystem.router)
app.include_router(v4_intelligence.router)
app.include_router(v4_master.router)
app.include_router(v4_growth.router)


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


_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="16" fill="#0F1115"/>'
    '<path d="M12 18H52M32 18V50M20 35H44" stroke="#B8F135" stroke-width="6" stroke-linecap="round"/>'
    '<circle cx="46" cy="46" r="6" fill="#10B981"/></svg>'
)

_PUBLIC_ROUTE_META: dict[str, tuple[str, str]] = {
    "/": (
        "TEXLINK | البيئة الصناعية الرقمية لصناعة الملابس والمنسوجات",
        "TEXLINK — البيئة الصناعية الرقمية المتكاملة التي تجمع المصانع والموردين والبراندات والمشترين ومقدمي الخدمات لتحويل العلاقات والاحتياجات إلى أعمال فعلية.",
    ),
    "/feed": (
        "الموجز المهني | TEXLINK",
        "موجز صناعة الملابس والمنسوجات — نقاشات المصانع، الموردين، البراندات، وطلبات التصنيع.",
    ),
    "/directory": (
        "الدليل الصناعي للمصانع والموردين | TEXLINK",
        "ابحث في دليل المصانع، موردي الأقمشة والغزول، البراندات، ومقدمي الخدمات المساندة حسب المحافظة والتخصص.",
    ),
    "/market": (
        "السوق والمنتجات والخدمات الصناعية | TEXLINK",
        "اكتشف الأقمشة والخامات والخدمات المساندة وأرسل استفسارات أعمال مباشرة للموردين والمصانع.",
    ),
    "/groups": (
        "المجتمعات المهنية | TEXLINK",
        "انضم إلى مجموعات متخصصة لمصنّعي الملابس، موردي الأقمشة، مؤسسي البراندات، ومهندسي الجودة.",
    ),
    "/media": (
        "الإعلام الصناعي وتقارير السوق | TEXLINK",
        "مقالات وأدلة عملية وتقارير حول صناعة الملابس والمنسوجات وتوريد الخامات والجودة.",
    ),
    "/academy": (
        "أكاديمية TEXLINK للتدريب الصناعي | TEXLINK",
        "دورات مجانية وشهادات إتمام في تأسيس البراندات، توريد الأقمشة، وفحص الجودة.",
    ),
    "/events": (
        "الفعاليات والمعارض الصناعية | TEXLINK",
        "تابع ملتقيات وورش عمل ومعارض صناعة الملابس والمنسوجات وسجّل حضورك.",
    ),
    "/ai": (
        "TEXLINK Intelligence — البحث الصناعي الذكي",
        "مساعد بحث بالعربية والإنجليزية مرتبط بقاعدة بيانات الدليل الصناعي دون اختلاق أي بيانات.",
    ),
    "/search": (
        "البحث الموحد | TEXLINK",
        "ابحث في المصانع والشركات والأشخاص والمنتجات والخدمات والمقالات والفعاليات.",
    ),
    "/join": (
        "بوابات الانضمام المتخصصة | TEXLINK",
        "اختر دورك في صناعة الملابس والمنسوجات واكتشف قيمتك داخل منظومة TEXLINK.",
    ),
}


@app.get("/favicon.svg")
@app.get("/favicon.ico")
def serve_favicon():
    return Response(
        content=_FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )


@app.get("/sw.js")
def pwa_service_worker():
    from fastapi.responses import PlainTextResponse
    js = """// TEXLINK Safe Static-Only Service Worker (never caches private API/auth responses)
const CACHE = 'texlink-v4-static-10';
const ASSETS = ['/static/css/texlink.css?v=5.0', '/static/css/v4.css?v=5.0', '/favicon.svg'];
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
  if (url.pathname.startsWith('/static/') || url.pathname === '/favicon.svg') {
    e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request)));
  }
});
"""
    return PlainTextResponse(js, media_type="application/javascript", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/robots.txt")
def robots_txt(request: Request):
    from fastapi.responses import PlainTextResponse
    base = str(request.base_url).rstrip("/")
    return PlainTextResponse(
        f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /app\nDisallow: /admin\nSitemap: {base}/sitemap.xml\n",
        media_type="text/plain",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/sitemap.xml")
def sitemap_xml(request: Request):
    from html import escape as xml_escape
    base = str(request.base_url).rstrip("/")
    urls = [f"{base}{p}" for p in _PUBLIC_ROUTE_META.keys()]
    xml_items = "".join(f"<url><loc>{xml_escape(u, quote=True)}</loc></url>" for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{xml_items}</urlset>'
    return Response(content=xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/health")
def health_check():
    import os
    from app.database import check_db_health
    from app.services.storage import get_storage_status
    from app.services.email_service import get_email_status

    db_info = check_db_health()
    storage_info = get_storage_status()
    email_info = get_email_status()
    overall = "ok" if db_info["connected"] else "degraded"
    return {
        "status": overall,
        "app": "TEXLINK 4.0",
        "version": "4.0.0",
        "env": settings.ENV,
        "database": db_info,
        "db_ephemeral": not db_info["persistent"],
        "storage": storage_info,
        "email": email_info,
        "secret_key_persistent": bool(os.getenv("TEXLINK_SECRET_KEY")),
        "debug_tokens_enabled": bool(settings.DEBUG_RETURN_AUTH_TOKENS),
        "madar_independent": True,
    }


def _render_shell(request: Request, route_key: str = "/"):
    base = str(request.base_url).rstrip("/")
    title, desc = _PUBLIC_ROUTE_META.get(route_key, _PUBLIC_ROUTE_META["/"])
    canonical = f"{base}{request.url.path}"
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "page_title": title,
            "page_desc": desc,
            "canonical_url": canonical,
            "og_image": f"{base}/favicon.svg",
            "initial_path": request.url.path,
        },
    )


@app.get("/", response_class=HTMLResponse)
def serve_home(request: Request):
    return _render_shell(request, "/")


@app.get("/admin", response_class=HTMLResponse)
def serve_admin(request: Request):
    return _render_shell(request, "/")


@app.get("/app", response_class=HTMLResponse)
@app.get("/app/{path:path}", response_class=HTMLResponse)
def serve_workspace(request: Request, path: str = ""):
    return _render_shell(request, "/")


@app.get("/feed", response_class=HTMLResponse)
@app.get("/directory", response_class=HTMLResponse)
@app.get("/market", response_class=HTMLResponse)
@app.get("/groups", response_class=HTMLResponse)
@app.get("/groups/{item_id}", response_class=HTMLResponse)
@app.get("/media", response_class=HTMLResponse)
@app.get("/media/{item_id}", response_class=HTMLResponse)
@app.get("/academy", response_class=HTMLResponse)
@app.get("/academy/{item_id}", response_class=HTMLResponse)
@app.get("/events", response_class=HTMLResponse)
@app.get("/events/{item_id}", response_class=HTMLResponse)
@app.get("/ai", response_class=HTMLResponse)
@app.get("/search", response_class=HTMLResponse)
@app.get("/join", response_class=HTMLResponse)
@app.get("/join/{slug}", response_class=HTMLResponse)
@app.get("/company/{item_id}", response_class=HTMLResponse)
def serve_public_spa_routes(request: Request, item_id: str = "", slug: str = ""):
    first_seg = "/" + request.url.path.strip("/").split("/")[0]
    return _render_shell(request, first_seg if first_seg in _PUBLIC_ROUTE_META else "/")
