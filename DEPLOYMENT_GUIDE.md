# TEXLINK 3.0 — DEPLOYMENT GUIDE

**Date:** 2026-12-19  
**Stack:** FastAPI + Uvicorn + SQLite 3 (Pilot) / PostgreSQL 15+ (Recommended Production Scale)

---

## 1. Required Environment Variables

Copy `.env.example` to `.env` (never commit `.env` to Git):

```env
TEXLINK_ENV=production
TEXLINK_DB_PATH=/var/lib/texlink/texlink.db
TEXLINK_SECRET_KEY=<64-char-random-hex>
TEXLINK_TOKEN_EXPIRE_MINUTES=720
TEXLINK_PLATFORM_FEE_RATE=0.025
TEXLINK_DEFAULT_AFFILIATE_RATE=0.03
TEXLINK_CURRENCY=EGP
TEXLINK_HOST=127.0.0.1
TEXLINK_PORT=8000
TEXLINK_ALLOWED_ORIGINS=https://texlink.example.com
TEXLINK_AUTO_SEED=false
TEXLINK_DEBUG_RETURN_TOKENS=false
TEXLINK_RATE_LIMIT_ENABLED=true
TEXLINK_UPLOAD_DIR=/var/lib/texlink/uploads
TEXLINK_BACKUP_DIR=/var/lib/texlink/backups
TEXLINK_MAX_UPLOAD_BYTES=10485760
```

Generate a production secret key:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

---

## 2. Database Migration Procedure

1. **Always back up first:**
   ```bash
   cp /var/lib/texlink/texlink.db /var/lib/texlink/backups/texlink_$(date +%Y%m%d_%H%M%S).db
   ```
   *(Or trigger `POST /api/admin/backup` as `super_admin`.)*
2. **Apply idempotent migrations (`001`–`006`):**
   ```bash
   python -c "from app.database import init_db; init_db()"
   ```
   Migrations execute automatically on startup via FastAPI `lifespan` and are tracked in `schema_migrations`.
3. **Verify integrity:**
   ```bash
   python -c "import sqlite3; c=sqlite3.connect('texlink.db'); print('migs:', c.execute('SELECT version FROM schema_migrations ORDER BY version').fetchall()); print('fk_errs:', c.execute('PRAGMA foreign_key_check').fetchall())"
   ```

---

## 3. Running the Server

### Development / Closed Pilot
```bash
pip install -r requirements.txt
python run.py
```

### Production (Single-Node Behind Nginx/Caddy HTTPS)
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1
```
*(Note: Keep **1 worker** while using SQLite to avoid multi-process write-lock contention. Migrate to PostgreSQL before scaling to multiple workers/containers.)*

### Reverse Proxy Checklist (Nginx / Caddy)
- Enforce **HTTPS / TLS 1.2+** and redirect HTTP → HTTPS.
- Set `client_max_body_size 12M;` matching `TEXLINK_MAX_UPLOAD_BYTES`.
- Forward `X-Forwarded-For`, `X-Forwarded-Proto`, and `X-Request-ID`.
- Block direct access to `*.db`, `.env`, `backups/`, and `uploads/`.

---

## 4. Backup, Recovery & Rollback Plan

### Daily Backup Schedule (Cron / Task Scheduler)
- Call `POST /api/admin/backup` (authenticated as `super_admin`) OR run `sqlite3 texlink.db ".backup '/backups/texlink_daily.db'"`.
- Copy encrypted backups **off-site** (S3 / Cloudflare R2 / encrypted drive). Retain minimum 30 daily + 12 monthly snapshots.

### Rollback Procedure
1. Stop application process.
2. Restore previous code commit (`git checkout <previous-tag>`).
3. Restore matching database snapshot from `/backups/` (verify `PRAGMA integrity_check;` and `PRAGMA foreign_key_check;`).
4. Restart application and verify `GET /api/health` returns `200 OK`.

---

## 5. Logging & Monitoring
- Structured application errors log with `request_id` (`X-Request-ID` header returned to clients).
- Monitor `GET /api/health` every 30s with uptime alerts.
- Review `GET /api/admin/audit-logs` and `GET /api/admin/bi/report` regularly.
- Recommended additions before high traffic: **Sentry** error tracking, **Prometheus** metrics, and centralized log aggregation.
