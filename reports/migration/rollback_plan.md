# TEXLINK — Database Migration Rollback Plan

## Principles
- Original `texlink.db` and timestamped backups under `backups/` remain **immutable and untouched**.
- Every SQL file in `exports/pg_migration_20261227_090338/` runs inside an atomic `BEGIN; ... COMMIT;` transaction.

## Scenario A — Failure During Neon Test Branch Import
1. Because each SQL file is transactional, any error automatically rolls back that file.
2. Delete/reset the **Neon Test Branch** cleanly in Neon Console — production is completely unaffected.
3. Review the saved `pg_test_branch_log_*.txt`, fix the root cause, re-export to a **new** timestamped package, and re-run the test branch verification.

## Scenario B — Failure During Production Cutover (Before Reopening Traffic)
1. Stop before pointing Vercel `DATABASE_URL` at the incomplete database (or revert Vercel deployment to the previous deployment ID).
2. Keep `texlink.db` and the final pre-cutover backup intact (`SHA-256` verified).
3. Do NOT run `DROP TABLE` against a database containing real customer data; always capture a fresh `pg_dump` first.

## Scenario C — Issue Discovered After Switching Vercel to Neon
1. Capture a full `pg_dump` of the Neon production database immediately so no post-cutover writes are lost.
2. Revert to the previous healthy Vercel deployment or restore the Neon branch via **Neon Point-in-Time Restore (PITR)** to the exact timestamp before cutover.
3. Re-verify `GET /api/health` and core auth/order flows before reopening full traffic.
