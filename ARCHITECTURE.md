# TEXLINK 2.0 — ARCHITECTURE

**Stack Decision:** Kept the verified, working **FastAPI + Pydantic v2 + SQLite 3 (WAL) + Vanilla JS RTL SPA** stack rather than performing a destructive rewrite to Next.js/Supabase without database credentials or approval. All new APIs live under `/api/v2/*` cleanly separated from existing routes.

## Modules
- **Core (`app/main.py`, `app/config.py`, `app/security.py`, `app/database.py`, `app/migrations.py`)**
- **Routers (`22` routers):** `auth`, `public`, `institutional`, `organizations`, `documents`, `network`, `marketplace`, `commerce_ext`, `procurement`, `manufacturing`, `demand_pool`, `orders`, `financing`, `digital`, `affiliate`, `community`, `finance`, `notifications`, `admin`, `admin_ext`, `admin_bi`, **`texlink2`** (`/api/v2/*`).
- **Services:** `audit.py`, `matching.py`, `common.py`, **`whatsapp_adapter.py`**.
- **Frontend:** `templates/index.html` (`Cairo` font + `Lucide` icons + `?v=3.2`), `static/css/texlink.css`, `static/js/{api,components,public,modules_core,modules_growth,modules_ecosystem,workspace}.js`.

## Future Target Stack (When Approved + Credentials Provided)
- **Database:** PostgreSQL (e.g., Neon Free / Supabase) via SQLAlchemy 2 + Alembic (`NUMERIC(14,2)`, `TIMESTAMPTZ`).
- **Storage:** S3 / Cloudflare R2 / Supabase Storage with signed URLs.
- **Auth / Email / Messaging:** SMTP provider + Redis rate limiter + Meta WhatsApp Business API credentials.
