# TEXLINK — Production Infrastructure & Environment Checklist

This checklist converts `https://texlink3.vercel.app/` from ephemeral serverless SQLite/filesystem storage to **real permanent production infrastructure** using the adapters already built into the repository.

---

## 1. Required Vercel Environment Variables

Set these under **Vercel → Project → Settings → Environment Variables (Production)** — never commit secrets to Git:

| Variable | Value / Source | Purpose |
| --- | --- | --- |
| `TEXLINK_ENV` | `production` | Enables strict production security & Secure cookies |
| `TEXLINK_ALLOWED_ORIGINS` | `https://texlink3.vercel.app` | Locks CORS strictly to production domain |
| `TEXLINK_AUTO_SEED` | `false` | Blocks demo/seed accounts in production |
| `TEXLINK_DEBUG_RETURN_TOKENS` | `false` | Never returns verification/reset tokens in API responses |
| `TEXLINK_SECRET_KEY` | Strong 64-char random hex | Persistent JWT signing key across cold starts |
| `TEXLINK_PUBLIC_URL` | `https://texlink3.vercel.app` | Canonical links in verification/reset emails |
| `DATABASE_URL` | Pooled PostgreSQL URI (`postgresql://...`) | Switches `app/database.py` from SQLite to PostgreSQL (`psycopg3` pool) |

---

## 2. Permanent Database (Choose ONE: Neon or Supabase)

- **Recommended: Supabase** if you also want **private Object Storage** in one free-tier project, **or Neon** (serverless pooled PostgreSQL) + **Cloudflare R2** (zero egress fees).
- **Backup & Export (read-only on `texlink.db`):**
  ```powershell
  Copy-Item texlink.db "backups\texlink_pre_pg_$(Get-Date -Format 'yyyyMMdd_HHmmss').db"
  python scripts/export_sqlite_to_postgres.py --db texlink.db --out exports/pg_migration
  ```
- **Apply Schema & Data (review & sanitize demo rows first!):**
  ```powershell
  psql "$env:DATABASE_URL" -f exports/pg_migration/postgres_schema.sql
  psql "$env:DATABASE_URL" -f exports/pg_migration/postgres_data.sql
  ```
- **Verify:** After setting `DATABASE_URL` in Vercel and redeploying, `GET https://texlink3.vercel.app/api/health` MUST show:
  - `"database": {"engine": "postgresql", "connected": true, "persistent": true}`
  - `"db_ephemeral": false`
- **Rollback:** Keep the timestamped `.db` backup untouched and revert the Vercel deployment or remove `DATABASE_URL` only if needed for emergency rollback (never drop tables without a fresh `pg_dump`).

---

## 3. Permanent Private Object Storage (Choose ONE)

### Option A — Supabase Storage (Private Bucket)
1. Create a **private** bucket named `texlink-private` (Public toggle **OFF**).
2. Add in Vercel:
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY` *(server-side only — never expose to browser!)*
   - `SUPABASE_STORAGE_BUCKET=texlink-private`

### Option B — Cloudflare R2 / AWS S3
1. Create a **private** bucket.
2. Add in Vercel:
   - `S3_ENDPOINT_URL`
   - `S3_BUCKET`
   - `S3_ACCESS_KEY_ID`
   - `S3_SECRET_ACCESS_KEY`
   - `S3_REGION=auto`

---

## 4. Transactional Email (Choose ONE)

### Option A — Resend (Recommended)
1. Verify your sender domain and add DNS records (**SPF**, **DKIM**, **DMARC**).
2. Add in Vercel:
   - `RESEND_API_KEY`
   - `EMAIL_FROM=TEXLINK <noreply@yourdomain.com>`
   - `TEXLINK_ADMIN_ALERT_EMAIL=your-admin@yourdomain.com`

### Option B — SMTP (Brevo / Postmark / Mailgun / Gmail App Password)
- `SMTP_HOST`, `SMTP_PORT` (`587`), `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM`, `TEXLINK_ADMIN_ALERT_EMAIL`

---

## 5. Post-Configuration Acceptance Checks

1. Call `GET https://texlink3.vercel.app/api/health` — confirm:
   - `status: "ok"`
   - `env: "production"`
   - `database.engine: "postgresql"`, `database.connected: true`, `db_ephemeral: false`
   - `storage.persistent: true`
   - `email.configured: true`
   - `debug_tokens_enabled: false`
2. Run a real **cold-start persistence test**: create a test order with an image attachment → wait for/trigger redeploy → verify both the order and the `admin_only` image download remain intact and return `401/403` to unauthorized users.
3. Run a real **email verification + password reset test** and confirm inbox delivery.
4. Run the full test suite against a staging PostgreSQL database before announcing public launch.
