from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.config import settings
from app.database import init_db
from app.routers import (
    admin,
    admin_ext,
    affiliate,
    auth,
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
)

BASE_DIR = Path(__file__).resolve().parent.parent

app = FastAPI(
    title="TEXLINK 3.0 — Industrial & Commercial Business Institution",
    version="3.0.0",
    description="مؤسسة تشغيل تجاري وصناعي متكاملة لقطاع الملابس والنسيج",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    if settings.AUTO_SEED:
        from scripts.seed_demo import seed_if_empty
        seed_if_empty()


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
