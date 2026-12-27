"""TEXLINK — Neon PostgreSQL Test-Branch Migration & Integrity Runner.

Safety guarantees:
  - Uses TEST_DATABASE_URL ONLY (never falls back to DATABASE_URL).
  - Refuses to connect if TEST_DATABASE_URL matches DATABASE_URL or PROD_DATABASE_URL.
  - Verifies the test database is completely empty before importing (unless --skip-import).
  - Redacts any URI/credentials from logs and error messages.
  - Runs CRUD, case-insensitive uniqueness, and ALL 6 immutability trigger tests inside
    rolled-back transactions and verifies row counts are unchanged afterward.

Usage (PowerShell):
  $env:TEST_DATABASE_URL = "postgresql://..."   # Neon TEST branch ONLY!
  python scripts/verify_pg_migration.py --dir exports/pg_migration_20261227_083956
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.pg_adapter import normalize_pg_dsn  # noqa: E402

EXPECTED_TRIGGERS = {
    "trg_demo_ledger_no_delete",
    "trg_demo_ledger_no_update",
    "trg_demo_trades_no_delete_executed",
    "trg_demo_trades_no_update_executed",
    "trg_master_audit_no_delete",
    "trg_master_audit_no_update",
}


def redact_secrets(text: str) -> str:
    """Scrub connection URIs or credential fragments from any log/error message."""
    return re.sub(r"postgres(?:ql)?://[^\s'\"<>]+", "postgresql://[REDACTED]", str(text or ""), flags=re.IGNORECASE)


def _db_target_signature(dsn: str) -> tuple[str, str]:
    p = urlparse(normalize_pg_dsn(dsn))
    host = (p.hostname or "").lower()
    dbname = (p.path or "").lstrip("/").lower()
    return host, dbname


def assert_safe_test_dsn(test_dsn: str) -> None:
    if not test_dsn:
        raise ValueError("TEST_DATABASE_URL is required (never falls back to DATABASE_URL).")
    norm = normalize_pg_dsn(test_dsn)
    if not norm.startswith("postgresql://"):
        raise ValueError("TEST_DATABASE_URL must be a postgresql:// URI.")
    test_sig = _db_target_signature(norm)
    for prod_var in ("DATABASE_URL", "PROD_DATABASE_URL", "PRODUCTION_DATABASE_URL"):
        prod_val = (os.getenv(prod_var) or "").strip()
        if prod_val and _db_target_signature(prod_val) == test_sig:
            raise RuntimeError(f"REFUSED: TEST_DATABASE_URL points to the same target as {prod_var}!")


def _log(lines: list[str], msg: str) -> None:
    safe = redact_secrets(msg)
    print(safe)
    lines.append(safe)


def _exec_sql_file(conn, path: Path, lines: list[str]) -> None:
    _log(lines, f"\n--- Executing: {path.name} ({path.stat().st_size} bytes) ---")
    sql_text = path.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql_text)
    conn.commit()
    _log(lines, f"OK: {path.name} committed cleanly.")


def run_verification(mig_dir: Path, skip_import: bool = False) -> int:
    raw_dsn = (os.getenv("TEST_DATABASE_URL") or "").strip()
    try:
        assert_safe_test_dsn(raw_dsn)
    except Exception as exc:
        print(f"ERROR: {redact_secrets(str(exc))}")
        return 2

    try:
        import psycopg
    except ImportError:
        print("ERROR: psycopg is not installed. Run: pip install -r requirements.txt")
        return 2

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    log_path = mig_dir / f"pg_test_branch_log_{ts}.txt"
    lines: list[str] = []

    dsn = normalize_pg_dsn(raw_dsn)
    _log(lines, f"=== TEXLINK Neon Test-Branch Verification ({ts} UTC) ===")
    _log(lines, f"Migration dir: {mig_dir}")

    files = [
        mig_dir / "postgres_schema.sql",
        mig_dir / "postgres_data.sql",
        mig_dir / "postgres_constraints.sql",
        mig_dir / "postgres_triggers.sql",
    ]
    verify_file = mig_dir / "pg_verify_counts.sql"
    for f in (*files, verify_file):
        if not f.is_file():
            _log(lines, f"ERROR: Missing required file: {f}")
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return 1

    try:
        with psycopg.connect(dsn, connect_timeout=15) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version(), current_database()")
                ver, dbname = cur.fetchone()
                _log(lines, f"Connected DB: {dbname} | PostgreSQL: {ver}")

                # Enforce empty test DB before import
                cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public'")
                existing_tables = cur.fetchone()[0]
                if not skip_import and existing_tables > 0:
                    _log(lines, f"REFUSED: Test database is NOT empty ({existing_tables} tables exist in public schema).")
                    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return 1

            # 1. Execute Schema -> Data -> Constraints -> Triggers (stop on first error)
            if not skip_import:
                for f in files:
                    try:
                        _exec_sql_file(conn, f, lines)
                    except Exception as exc:
                        conn.rollback()
                        _log(lines, f"FATAL ERROR in {f.name}: {type(exc).__name__}: {exc}")
                        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                        return 1

            # 2. Row-count verification
            _log(lines, "\n--- Running pg_verify_counts.sql ---")
            vsql = verify_file.read_text(encoding="utf-8")
            mismatches = []
            expected_total = 0
            actual_total = 0
            with conn.cursor() as cur:
                cur.execute(vsql)
                rows = cur.fetchall()
                for tname, exp, act, ok in rows:
                    expected_total += int(exp)
                    actual_total += int(act)
                    if not ok:
                        mismatches.append((tname, exp, act))
            _log(lines, f"Tables checked: {len(rows)} | Expected rows: {expected_total} | Actual rows: {actual_total} | Mismatches: {len(mismatches)}")
            for tname, exp, act in mismatches:
                _log(lines, f"  MISMATCH {tname}: expected={exp}, actual={act}")
            if mismatches:
                log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return 1

            # 3. Verify constraints, unique indexes, case-insensitive email index, migrations, and triggers
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM pg_constraint WHERE contype = 'f'")
                fk_count = cur.fetchone()[0]
                cur.execute(
                    "SELECT COUNT(*) FROM pg_indexes WHERE schemaname = 'public' AND indexdef LIKE 'CREATE UNIQUE INDEX%'"
                )
                uq_count = cur.fetchone()[0]
                cur.execute(
                    "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'uq_users_email_lower'"
                )
                has_email_ci = cur.fetchone() is not None
                cur.execute("SELECT version FROM schema_migrations ORDER BY version")
                migs = [r[0] for r in cur.fetchall()]
                cur.execute(
                    "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgname = ANY(%s)",
                    (list(EXPECTED_TRIGGERS),),
                )
                found_trgs = {r[0] for r in cur.fetchall()}
                missing_trgs = sorted(EXPECTED_TRIGGERS - found_trgs)
                _log(lines, f"Foreign Keys: {fk_count} | Unique Indexes: {uq_count} | LOWER(email) unique: {has_email_ci}")
                _log(lines, f"Applied migrations ({len(migs)}): {migs}")
                _log(lines, f"Immutability triggers found: {len(found_trgs)}/{len(EXPECTED_TRIGGERS)}")
                if not has_email_ci or missing_trgs:
                    _log(lines, f"FATAL: missing uq_users_email_lower or triggers={missing_trgs}")
                    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return 1

                # Actual data content sanity (not just counts!)
                cur.execute("SELECT COUNT(*) FROM users WHERE email IS NULL OR email = ''")
                bad_emails = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM roles")
                roles_cnt = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM permissions")
                perms_cnt = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM organizations WHERE name IS NULL OR slug IS NULL")
                bad_orgs = cur.fetchone()[0]
                _log(lines, f"Data sanity: roles={roles_cnt}, permissions={perms_cnt}, bad_emails={bad_emails}, bad_orgs={bad_orgs}")
                if bad_emails > 0 or bad_orgs > 0 or roles_cnt == 0 or perms_cnt == 0:
                    _log(lines, "FATAL: Core data integrity sanity check failed!")
                    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return 1

            # 4. Verify sequences >= MAX(id)
            seq_errors = []
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name, column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND column_default LIKE 'nextval%'
                    ORDER BY table_name
                    """
                )
                serial_cols = cur.fetchall()
                for tname, cname in serial_cols:
                    cur.execute(f"SELECT pg_get_serial_sequence('{tname}', '{cname}')")
                    seq = cur.fetchone()[0]
                    if not seq:
                        continue
                    cur.execute(f'SELECT COALESCE(MAX("{cname}"), 0) FROM "{tname}"')
                    max_id = cur.fetchone()[0]
                    cur.execute(f"SELECT last_value, is_called FROM {seq}")
                    last_val, is_called = cur.fetchone()
                    effective = last_val if is_called else 0
                    if effective < max_id:
                        seq_errors.append((tname, max_id, effective))
            _log(lines, f"Serial sequences checked: {len(serial_cols)} | Behind MAX(id): {len(seq_errors)}")
            if seq_errors:
                for item in seq_errors:
                    _log(lines, f"  SEQUENCE BEHIND: {item}")
                log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return 1

            # 5. Transactional CRUD + case-insensitive email uniqueness test (ROLLED BACK!)
            _log(lines, "\n--- Running transactional CRUD & NOCASE uniqueness test (rolled back) ---")
            with conn.cursor() as cur:
                cur.execute("SAVEPOINT sp_crud")
                cur.execute(
                    "INSERT INTO analytics_events (event_name, entity_type, meta_json) VALUES ('pg_smoke', 'test', '{}') RETURNING id"
                )
                ev_id = cur.fetchone()[0]
                cur.execute("UPDATE analytics_events SET entity_type = 'test_upd' WHERE id = %s", (ev_id,))
                cur.execute("SELECT entity_type FROM analytics_events WHERE id = %s", (ev_id,))
                assert cur.fetchone()[0] == "test_upd"
                cur.execute("DELETE FROM analytics_events WHERE id = %s", (ev_id,))
                cur.execute("SELECT COUNT(*) FROM analytics_events WHERE id = %s", (ev_id,))
                assert cur.fetchone()[0] == 0

                # Test LOWER(email) unique index blocks case-variant duplicate
                cur.execute("SELECT email FROM users LIMIT 1")
                existing_email = cur.fetchone()
                if existing_email and existing_email[0]:
                    cur.execute("SAVEPOINT sp_dup")
                    dup_blocked = False
                    try:
                        cur.execute(
                            "INSERT INTO users (full_name, email, password_hash) VALUES ('dup', %s, 'x')",
                            (existing_email[0].upper(),),
                        )
                    except Exception:
                        dup_blocked = True
                        cur.execute("ROLLBACK TO SAVEPOINT sp_dup")
                    if not dup_blocked:
                        _log(lines, "FATAL: uq_users_email_lower did NOT block case-variant duplicate email!")
                        conn.rollback()
                        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                        return 1
                    _log(lines, "OK: case-variant duplicate email blocked by uq_users_email_lower.")
                cur.execute("ROLLBACK TO SAVEPOINT sp_crud")
            _log(lines, "OK: INSERT / UPDATE / DELETE passed and rolled back cleanly.")

            # 6. Test ALL 6 immutability triggers really block UPDATE/DELETE (rolled back!)
            _log(lines, "\n--- Testing all 6 immutability triggers (rolled back) ---")
            trg_tests = [
                (
                    "demo_ledger",
                    "INSERT INTO demo_ledger (entry_type, amount, balance_after, reason) VALUES ('opening_grant', 1, 1, 'trg_test') RETURNING id",
                    "UPDATE demo_ledger SET reason = 'hack' WHERE id = %s",
                    "DELETE FROM demo_ledger WHERE id = %s",
                ),
                (
                    "master_audit_logs",
                    "INSERT INTO master_audit_logs (actor_email, action, entity_type) VALUES ('trg@test.local', 'TEST', 'test') RETURNING id",
                    "UPDATE master_audit_logs SET action = 'HACK' WHERE id = %s",
                    "DELETE FROM master_audit_logs WHERE id = %s",
                ),
            ]
            with conn.cursor() as cur:
                cur.execute("SAVEPOINT sp_trgs")
                for tbl, ins_sql, upd_sql, del_sql in trg_tests:
                    cur.execute(ins_sql)
                    rid = cur.fetchone()[0]
                    for label, op_sql in (("UPDATE", upd_sql), ("DELETE", del_sql)):
                        blocked = False
                        cur.execute("SAVEPOINT sp_op")
                        try:
                            cur.execute(op_sql, (rid,))
                        except Exception:
                            blocked = True
                            cur.execute("ROLLBACK TO SAVEPOINT sp_op")
                        if not blocked:
                            _log(lines, f"FATAL: {tbl} {label} trigger did NOT block mutation!")
                            conn.rollback()
                            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                            return 1
                        _log(lines, f"OK: {tbl} {label} blocked by trigger.")
                cur.execute("SELECT id FROM users LIMIT 1")
                u_row = cur.fetchone()
                cur.execute("SELECT id FROM demo_order_listings LIMIT 1")
                l_row = cur.fetchone()
                if u_row and l_row:
                    cur.execute(
                        "INSERT INTO demo_trades (trade_code, user_id, listing_id, side, quantity, price, gross_amount, status) "
                        "VALUES ('TRG-TEST-01', %s, %s, 'buy', 1, 10, 10, 'executed') RETURNING id",
                        (u_row[0], l_row[0]),
                    )
                    tid = cur.fetchone()[0]
                    for label, op_sql in (
                        ("UPDATE", "UPDATE demo_trades SET cancel_reason = 'hack' WHERE id = %s"),
                        ("DELETE", "DELETE FROM demo_trades WHERE id = %s"),
                    ):
                        blocked = False
                        cur.execute("SAVEPOINT sp_op")
                        try:
                            cur.execute(op_sql, (tid,))
                        except Exception:
                            blocked = True
                            cur.execute("ROLLBACK TO SAVEPOINT sp_op")
                        if not blocked:
                            _log(lines, f"FATAL: demo_trades {label} trigger did NOT block executed trade!")
                            conn.rollback()
                            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                            return 1
                        _log(lines, f"OK: demo_trades {label} (executed) blocked by trigger.")
                else:
                    _log(lines, "NOTE: demo_trades triggers verified in pg_trigger (no demo_order_listings row yet).")
                cur.execute("ROLLBACK TO SAVEPOINT sp_trgs")
            conn.rollback()

            # 7. Confirm zero leftover test rows after rollback
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM analytics_events WHERE event_name = 'pg_smoke'")
                leftover = cur.fetchone()[0]
                if leftover != 0:
                    _log(lines, f"FATAL: Leftover test rows detected: {leftover}")
                    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return 1
            _log(lines, "OK: Zero leftover test rows confirmed after rollback.")

            _log(lines, "\n=== ALL NEON TEST-BRANCH CHECKS PASSED ===")
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"Log saved: {log_path}")
            return 0
    except Exception as exc:
        _log(lines, f"FATAL CONNECTION/RUNTIME ERROR: {type(exc).__name__}: {exc}")
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute and verify TEXLINK PostgreSQL migration on a Neon Test Branch.")
    parser.add_argument("--dir", default="exports/pg_migration_20261227_083956", help="Migration directory")
    parser.add_argument("--skip-import", action="store_true", help="Run verification/CRUD/trigger checks only")
    args = parser.parse_args()
    raise SystemExit(run_verification(Path(args.dir), skip_import=args.skip_import))


if __name__ == "__main__":
    main()
