# TEXLINK — Known Migration Limitations & Honest Disclosures

1. **Real PostgreSQL execution NOT YET RUN:**
   - Docker Desktop daemon was unavailable locally and no `TEST_DATABASE_URL` / `psql` / `neonctl` was available in this environment.
   - All SQL files, the `CHECK` parser, `pg_advisory_lock`, triggers, and manifest checks were validated statically and via unit tests, **not** yet on a live PostgreSQL 15/16/Neon server.

2. **CHECK constraint definition mismatch comparison:**
   - `postgres_constraints.sql` queries `pg_get_constraintdef()` and skips creation if `existing_def IS NOT NULL`.
   - Because PostgreSQL rewrites expressions canonically (e.g., `IN ('a','b')` becomes `ANY (ARRAY['a'::text, 'b'::text])`), strict string equality against raw SQLite expressions causes false positives on reruns. Review schema drift manually if modifying constraints later.

3. **Timestamps stored as `TEXT` (`YYYY-MM-DD HH24:MI:SS` UTC):**
   - Preserves 100% compatibility with existing SQLite-style string comparisons and sorting without rewriting 30 routers.
   - A future major version may migrate timestamp columns to native PostgreSQL `TIMESTAMPTZ`.

4. **Boolean flags stored as `BIGINT` (`0` / `1`):**
   - Preserves compatibility with existing queries (`WHERE is_active = 1`).
   - Future schema hardening may migrate flags to native PostgreSQL `BOOLEAN`.

5. **`init_db()` concurrency on Vercel serverless:**
   - Protected by session-level `pg_advisory_lock(4280194013)` inside `try...finally`.
   - Under Neon **transaction-mode pooler** (`PgBouncer`), session-level advisory locks can behave differently across pooled backend sessions; **recommended:** run schema migrations via **Direct (unpooled)** connection before switching traffic, and verify advisory-lock behavior on Neon Test Branch.

6. **`demo_trades` trigger live row test:**
   - `verify_pg_migration.py` verifies `demo_ledger` and `master_audit_logs` triggers with live rolled-back rows, and verifies all 6 trigger definitions exist in `pg_trigger`. Executing a live row test for `demo_trades` requires an existing `demo_order_listings` row (currently 0 rows in `texlink.db`).

7. **Production External Services Pending:**
   - Neon PostgreSQL, Cloudflare R2 (`texlink-private`), and Resend are not yet connected on Vercel Production.
