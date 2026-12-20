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
    network,
    notifications,
    orders,
    organizations,
    procurement,
    public,
    texlink2,
)

BASE_DIR = Path(__file__).resolve().parent.parent
logger = logging.getLogger("texlink")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.AUTO_SEED and settings.ENV.lower() != "production":
        from scripts.seed_demo import seed_if_empty
        seed_if_empty()
    yield


app = FastAPI(
    title="TEXLINK 3.0 — Industrial & Commercial Business Institution",
    version="3.0.0",
    description="مؤسسة تشغيل تجاري وصناعي متكاملة لقطاع الملابس والنسيج",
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


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "TEXLINK 3.0", "env": settings.ENV}


@app.get("/", response_class=HTMLResponse)
def serve_home(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.get("/app", response_class=HTMLResponse)
@app.get("/app/{path:path}", response_class=HTMLResponse)
def serve_workspace(request: Request, path: str = ""):
    return templates.TemplateResponse(request, "index.html")
