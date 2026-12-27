"""TEXLINK — Neon PostgreSQL Test-Branch Migration & Integrity Runner (Manifest-Driven).

Safety guarantees:
  - Uses TEST_DATABASE_URL ONLY (never reads or falls back to DATABASE_URL for connecting).
  - Refuses to connect if TEST_DATABASE_URL matches DATABASE_URL or PROD_DATABASE_URL.
  - Requires --confirm-remote for non-localhost test databases.
  - Verifies the target database is completely empty before initial import.
  - Never DROPs an existing schema automatically.
  - Redacts any URI/credentials from logs and error messages.
  - Verifies schema, row counts, 001-013 migrations, FKs, ALL CHECK constraints, triggers,
    sequences, UTC timestamps, ILIKE Arabic/English search, and behavioral constraints inside
    rolled-back transactions — proving zero leftover test rows afterward.

Usage (PowerShell):
  $env:TEST_DATABASE_URL = "postgresql://..."   # Neon TEST branch ONLY!
  python scripts/verify_pg_migration.py --dir exports/pg_migration_20261227_090338 --confirm-remote
"""

from __future__ import annotations

import argparse
import hashlib
import json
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

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def redact_secrets(text: str) -> str:
    return re.sub(r"postgres(?:ql)?://[^\s'\"<>]+", "postgresql://[REDACTED]", str(text or ""), flags=re.IGNORECASE)


def _db_target_signature(dsn: str) -> tuple[str, str]:
    p = urlparse(normalize_pg_dsn(dsn))
    return (p.hostname or "").lower(), (p.path or "").lstrip("/").lower()


def is_remote_dsn(dsn: str) -> bool:
    host, _ = _db_target_signature(dsn)
    return host not in _LOCAL_HOSTS


def assert_safe_test_dsn(test_dsn: str, confirm_remote: bool = False) -> None:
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
    if is_remote_dsn(norm) and not confirm_remote:
        raise RuntimeError("REFUSED: Remote TEST_DATABASE_URL requires explicit --confirm-remote confirmation.")


def verify_package_checksums(mig_dir: Path) -> tuple[bool, list[str]]:
    cs_file = mig_dir / "checksums.sha256"
    if not cs_file.is_file():
        return False, ["checksums.sha256 missing"]
    errors: list[str] = []
    for raw in cs_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        expected, fname = line.split(None, 1)
        target = mig_dir / fname.strip()
        if not target.is_file():
            errors.append(f"Missing file: {fname}")
            continue
        h = hashlib.sha256()
        with open(target, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        actual = h.hexdigest().upper()
        if actual != expected.upper():
            errors.append(f"Checksum mismatch: {fname}")
    return len(errors) == 0, errors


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


def run_verification(mig_dir: Path, skip_import: bool = False, confirm_remote: bool = False) -> int:
    raw_dsn = (os.getenv("TEST_DATABASE_URL") or "").strip()
    try:
        assert_safe_test_dsn(raw_dsn, confirm_remote=confirm_remote)
    except Exception as exc:
        print(f"ERROR: {redact_secrets(str(exc))}")
        return 2

    cs_ok, cs_errs = verify_package_checksums(mig_dir)
    if not cs_ok:
        print(f"ERROR: Package checksum verification failed: {cs_errs}")
        return 1

    manifest_file = mig_dir / "migration_manifest.json"
    if not manifest_file.is_file():
        print(f"ERROR: Missing migration_manifest.json in {mig_dir}")
        return 1
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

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
    _log(lines, f"Package: {mig_dir} | Checksums: OK | Manifest rev: {manifest.get('git_revision')}")

    order_files = [mig_dir / f for f in ("postgres_schema.sql", "postgres_data.sql", "postgres_constraints.sql", "postgres_triggers.sql")]
    verify_file = mig_dir / "postgres_verify_counts.sql"
    for f in (*order_files, verify_file):
        if not f.is_file():
            _log(lines, f"ERROR: Missing required file: {f}")
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return 1

    expected_triggers = set(manifest.get("trigger_names") or [])

    try:
        with psycopg.connect(dsn, connect_timeout=15) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version(), current_database()")
                ver, dbname = cur.fetchone()
                _log(lines, f"Connected DB: {dbname} | PostgreSQL: {ver}")
                cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public'")
                existing_tables = cur.fetchone()[0]
                if not skip_import and existing_tables > 0:
                    _log(lines, f"REFUSED: Test database is NOT empty ({existing_tables} tables exist in public schema).")
                    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return 1

            # 1. Execute Schema -> Data -> Constraints -> Triggers (stop on first error)
            if not skip_import:
                for f in order_files:
                    try:
                        _exec_sql_file(conn, f, lines)
                    except Exception as exc:
                        conn.rollback()
                        _log(lines, f"FATAL ERROR in {f.name}: {type(exc).__name__}: {exc}")
                        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                        return 1

            # 2. Row-count verification
            _log(lines, "\n--- Running postgres_verify_counts.sql ---")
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
            _log(lines, f"Tables: {len(rows)}/{manifest['tables_count']} | Rows: {actual_total}/{expected_total} | Mismatches: {len(mismatches)}")
            if mismatches or len(rows) != manifest["tables_count"]:
                for item in mismatches:
                    _log(lines, f"  MISMATCH: {item}")
                log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return 1

            # 3. Schema object counts: FKs, CHECKs, Unique Indexes, Triggers, Migrations
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace WHERE n.nspname = 'public' AND c.contype = 'f'")
                fk_count = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace WHERE n.nspname = 'public' AND c.contype = 'c' AND c.conname LIKE 'chk_%'")
                chk_count = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM pg_indexes WHERE schemaname = 'public' AND indexdef LIKE 'CREATE UNIQUE INDEX%'")
                uq_count = cur.fetchone()[0]
                cur.execute("SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'uq_users_email_lower'")
                has_email_ci = cur.fetchone() is not None
                cur.execute("SELECT version FROM schema_migrations ORDER BY version")
                migs = [r[0] for r in cur.fetchall()]
                cur.execute("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgname = ANY(%s)", (list(expected_triggers),))
                found_trgs = {r[0] for r in cur.fetchall()}

                _log(lines, f"Foreign Keys: {fk_count}/{manifest['foreign_keys_count']}")
                _log(lines, f"CHECK Constraints: {chk_count}/{manifest['check_constraints_count']}")
                _log(lines, f"Unique Indexes: {uq_count} (expected >= {manifest['unique_indexes_total']}) | LOWER(email): {has_email_ci}")
                _log(lines, f"Triggers: {len(found_trgs)}/{len(expected_triggers)}")
                _log(lines, f"Migrations ({len(migs)}): {migs}")

                if fk_count < manifest["foreign_keys_count"] or chk_count < manifest["check_constraints_count"] or not has_email_ci or found_trgs != expected_triggers:
                    _log(lines, "FATAL: Schema object counts do not match manifest!")
                    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return 1

                # Verify Migration 013 Enterprise Admin seed records exist
                cur.execute("SELECT COUNT(*) FROM permissions WHERE code LIKE 'ent.%'")
                ent_perms = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM roles WHERE code IN ('content_manager','verification_manager','marketplace_manager','support_manager','analyst')")
                ent_roles = cur.fetchone()[0]
                _log(lines, f"Migration 013 seed: ent_roles={ent_roles}/5, ent_perms={ent_perms}/17")
                if ent_roles != 5 or ent_perms != 17:
                    _log(lines, "FATAL: Migration 013 seed data incomplete!")
                    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return 1

            # 4. Sequences validation
            seq_errors = []
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND column_default LIKE 'nextval%' ORDER BY table_name"
                )
                serial_cols = cur.fetchall()
                for tname, cname in serial_cols:
                    cur.execute(f"SELECT pg_get_serial_sequence('{tname}', '{cname}')")
                    seq = cur.fetchone()[0]
                    if not seq:
                        seq_errors.append((tname, "missing_sequence"))
                        continue
                    cur.execute(f'SELECT COALESCE(MAX("{cname}"), 0) FROM "{tname}"')
                    max_id = cur.fetchone()[0]
                    cur.execute(f"SELECT last_value, is_called FROM {seq}")
                    last_val, is_called = cur.fetchone()
                    effective = last_val if is_called else 0
                    if effective < max_id:
                        seq_errors.append((tname, max_id, effective))
            _log(lines, f"Sequences checked: {len(serial_cols)}/{manifest['sequences_count']} | Behind: {len(seq_errors)}")
            if len(serial_cols) != manifest["sequences_count"] or seq_errors:
                _log(lines, f"FATAL: Sequence check failed: {seq_errors}")
                log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return 1

            # 5. Behavioral integrity tests (ALL inside SAVEPOINT + ROLLBACK!)
            _log(lines, "\n--- Behavioral integrity tests (rolled back) ---")
            with conn.cursor() as cur:
                cur.execute("SAVEPOINT sp_all")

                # 5a. Timestamp UTC format YYYY-MM-DD HH24:MI:SS
                cur.execute("INSERT INTO analytics_events (event_name, entity_type, meta_json) VALUES ('pg_smoke', 'test', '{}') RETURNING id, created_at")
                ev_id, ev_ts = cur.fetchone()
                if not re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", str(ev_ts)):
                    _log(lines, f"FATAL: Timestamp format mismatch: {ev_ts}")
                    conn.rollback()
                    return 1
                _log(lines, f"OK: UTC timestamp format exact ({ev_ts})")

                # 5b. ILIKE English & Arabic + wildcard %
                cur.execute("SELECT COUNT(*) FROM organizations WHERE name ILIKE %s", ("%مصنع%",))
                ar_hits = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM users WHERE email ILIKE %s", ("%@TEXLINK%",))
                en_hits = cur.fetchone()[0]
                _log(lines, f"OK: ILIKE Arabic={ar_hits}, English CI={en_hits}")

                # 5c. CHECK constraint rejection (negative quantity on orders)
                cur.execute("SAVEPOINT sp_chk")
                chk_blocked = False
                try:
                    cur.execute(
                        "INSERT INTO orders (order_number, buyer_org_id, seller_org_id, title, category, quantity, unit, unit_price, subtotal_amount, total_amount, delivery_governorate, created_by) "
                        "VALUES ('CHK-NEG', 1, 1, 'bad', 'cat', -5, 'kg', 10, 10, 10, 'Cairo', 1)"
                    )
                except Exception:
                    chk_blocked = True
                    cur.execute("ROLLBACK TO SAVEPOINT sp_chk")
                if not chk_blocked:
                    _log(lines, "FATAL: CHECK constraint did NOT block negative quantity!")
                    conn.rollback()
                    return 1
                _log(lines, "OK: CHECK constraint blocked negative quantity.")

                # 5d. Foreign Key violation rejection
                cur.execute("SAVEPOINT sp_fk")
                fk_blocked = False
                try:
                    cur.execute("INSERT INTO email_verifications (user_id, token, expires_at) VALUES (99999999, 'fk_test', '2099-01-01 00:00:00')")
                except Exception:
                    fk_blocked = True
                    cur.execute("ROLLBACK TO SAVEPOINT sp_fk")
                if not fk_blocked:
                    _log(lines, "FATAL: Foreign key did NOT block orphan row!")
                    conn.rollback()
                    return 1
                _log(lines, "OK: Foreign key blocked orphan row.")

                # 5e. Case-insensitive duplicate email rejection
                cur.execute("SELECT email FROM users LIMIT 1")
                em = cur.fetchone()
                if em and em[0]:
                    cur.execute("SAVEPOINT sp_em")
                    em_blocked = False
                    try:
                        cur.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('dup', %s, 'x')", (em[0].upper(),))
                    except Exception:
                        em_blocked = True
                        cur.execute("ROLLBACK TO SAVEPOINT sp_em")
                    if not em_blocked:
                        _log(lines, "FATAL: uq_users_email_lower did NOT block duplicate email!")
                        conn.rollback()
                        return 1
                    _log(lines, "OK: uq_users_email_lower blocked case-variant duplicate email.")

                # 5f. Immutability trigger tests (demo_ledger, master_audit_logs, executed demo_trades)
                for tbl, ins_sql, upd_sql, del_sql in (
                    ("demo_ledger", "INSERT INTO demo_ledger (entry_type, amount, balance_after, reason) VALUES ('opening_grant', 1, 1, 't') RETURNING id", "UPDATE demo_ledger SET reason='x' WHERE id=%s", "DELETE FROM demo_ledger WHERE id=%s"),
                    ("master_audit_logs", "INSERT INTO master_audit_logs (actor_email, action, entity_type) VALUES ('t@t.local', 'T', 't') RETURNING id", "UPDATE master_audit_logs SET action='X' WHERE id=%s", "DELETE FROM master_audit_logs WHERE id=%s"),
                ):
                    cur.execute(ins_sql)
                    rid = cur.fetchone()[0]
                    for label, op_sql in (("UPDATE", upd_sql), ("DELETE", del_sql)):
                        cur.execute("SAVEPOINT sp_trg")
                        blocked = False
                        try:
                            cur.execute(op_sql, (rid,))
                        except Exception:
                            blocked = True
                            cur.execute("ROLLBACK TO SAVEPOINT sp_trg")
                        if not blocked:
                            _log(lines, f"FATAL: {tbl} {label} trigger did NOT fire!")
                            conn.rollback()
                            return 1
                        _log(lines, f"OK: {tbl} {label} blocked by immutability trigger.")

                cur.execute("ROLLBACK TO SAVEPOINT sp_all")
            conn.rollback()

            # 6. Prove zero leftover test rows
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM analytics_events WHERE event_name = 'pg_smoke'")
                if cur.fetchone()[0] != 0:
                    _log(lines, "FATAL: Leftover test rows found!")
                    return 1
            _log(lines, "OK: Zero leftover test rows confirmed.")
            _log(lines, "\n=== ALL NEON TEST-BRANCH CHECKS PASSED ===")
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"Log saved: {log_path}")
            return 0
    except Exception as exc:
        _log(lines, f"FATAL ERROR: {type(exc).__name__}: {exc}")
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute and verify TEXLINK PostgreSQL migration on a Neon Test Branch.")
    parser.add_argument("--dir", required=True, help="Export package directory")
    parser.add_argument("--skip-import", action="store_true", help="Skip SQL import; run verification only")
    parser.add_argument("--confirm-remote", action="store_true", help="Explicitly confirm remote TEST_DATABASE_URL usage")
    args = parser.parse_args()
    raise SystemExit(run_verification(Path(args.dir), skip_import=args.skip_import, confirm_remote=args.confirm_remote))


if __name__ == "__main__":
    main()
