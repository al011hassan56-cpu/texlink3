# TEXLINK — Neon Test Branch Execution Runbook

**Package:** `exports/pg_migration_20261227_090338/`
**Strict Rule:** NEVER run this against the production database or `DATABASE_URL`. Use a brand-new, empty **Neon Test Branch** only.

## Step 1 — Create an Isolated Empty Neon Test Branch
1. In Neon Console, create a **new empty database / branch** dedicated to testing (not a clone containing production customer data, and not the production branch).
2. Copy its **Direct (Unpooled)** connection string (`postgresql://...` with `sslmode=require`).

## Step 2 — Run the Automated Verification Runner (PowerShell)
Do NOT paste the connection string into chat or commit it to Git:

```powershell
$env:TEST_DATABASE_URL = "postgresql://<TEST_BRANCH_DIRECT_URL>"
python scripts/verify_pg_migration.py --dir exports/pg_migration_20261227_090338 --confirm-remote
```

## What the Runner Executes Automatically (Stop-on-First-Error)
1. Verifies `checksums.sha256` matches every exported file.
2. Verifies `TEST_DATABASE_URL` does not match `DATABASE_URL` / `PROD_DATABASE_URL` and confirms `--confirm-remote`.
3. Verifies the target `public` schema has **0 tables**.
4. Executes in exact order:
   - `postgres_schema.sql` (`116` tables, `85` unique indexes, `101` explicit indexes)
   - `postgres_data.sql` (`325` rows, `109` sequences via `setval`)
   - `postgres_constraints.sql` (`243` Foreign Keys + `194` `CHECK` constraints)
   - `postgres_triggers.sql` (`6` PL/pgSQL immutability triggers)
5. Runs `postgres_verify_counts.sql` and checks `116/116` tables and `325/325` rows.
6. Verifies Migration `013` seed (`5` roles, `17` `ent.*` permissions), `uq_users_email_lower`, `109` sequences `>= MAX(id)`.
7. Runs **rolled-back** behavioral tests: UTC timestamp format, Arabic/English `ILIKE`, `CHECK` rejection, FK rejection, case-variant duplicate email rejection, and immutability trigger rejections (`demo_ledger`, `master_audit_logs`).
8. Confirms `0` leftover test rows and saves a redacted log file inside `exports/pg_migration_20261227_090338/pg_test_branch_log_*.txt`.

## Step 3 — Application Smoke Test Against Test Branch (Optional Manual)
After Step 2 passes completely, run FastAPI against `TEST_DATABASE_URL` locally (never pointing at production):
- Verify login, Enterprise Admin 7-role RBAC, creating a manufacturing request, `ILIKE` search in Arabic & English, and concurrent startup (`init_db()` advisory lock).
- Share ONLY the redacted log output (never the DSN) for final production-cutover review.
