"""TEXLINK — PostgreSQL Migration Engineering, CHECK Parser, Lock & Verifier Tests."""

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.database import init_db
from app.migrations import run_migrations
from app.pg_adapter import PG_INIT_ADVISORY_LOCK_KEY, pg_advisory_lock, translate_sqlite_to_pg
from scripts.export_sqlite_to_postgres import (
    export_sqlite,
    extract_check_constraints,
    make_deterministic_check_name,
)
from scripts.verify_pg_migration import assert_safe_test_dsn, redact_secrets, verify_package_checksums


class TestPgMigrationEngineering(unittest.TestCase):
    def test_01_check_parser_nested_parens_quotes_commas_and_comments(self):
        ddl = """
        CREATE TABLE tricky (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT NOT NULL DEFAULT 'a' CHECK(status IN ('a,b', 'it''s', 'c(d)')), -- inline comment CHECK(fake = 1)
            score INTEGER CHECK((score >= 0 AND score <= 100) OR (score = -1)),
            /* block comment CHECK(ignored = 1) */
            note TEXT DEFAULT 'plain',
            CHECK(id > 0 AND status != 'x,y')
        );
        """
        checks = extract_check_constraints("tricky", ddl)
        self.assertEqual(len(checks), 3)
        self.assertEqual(checks[0]["scope"], "column")
        self.assertIn("'a,b', 'it''s', 'c(d)'", checks[0]["pg_expression"])
        self.assertEqual(checks[1]["column_or_scope"], "score")
        self.assertIn("(score >= 0 AND score <= 100) OR (score = -1)", checks[1]["pg_expression"])
        self.assertEqual(checks[2]["scope"], "table")
        self.assertIn("id > 0 AND status != 'x,y'", checks[2]["pg_expression"])

    def test_02_check_name_limit_and_determinism(self):
        long_tbl = "a_very_long_table_name_that_exceeds_normal_limits_in_postgres_catalog"
        n1 = make_deterministic_check_name(long_tbl, "very_long_column", "x IN ('a','b')", 1)
        n2 = make_deterministic_check_name(long_tbl, "very_long_column", "x IN ('a','b')", 1)
        n3 = make_deterministic_check_name(long_tbl, "very_long_column", "x IN ('a','c')", 1)
        self.assertEqual(n1, n2)
        self.assertNotEqual(n1, n3)
        self.assertLessEqual(len(n1), 63)
        self.assertLessEqual(len(n3), 63)

    def test_03_unsupported_check_stops_with_error(self):
        bad_ddl = "CREATE TABLE bad (ts TEXT CHECK(ts < datetime('now')));"
        with self.assertRaises(RuntimeError):
            extract_check_constraints("bad", bad_ddl)

    def test_04_timestamp_normalization_and_ordering(self):
        t_now = translate_sqlite_to_pg("SELECT datetime('now')")
        self.assertIn("TO_CHAR(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')", t_now)
        t_off = translate_sqlite_to_pg("SELECT * FROM u WHERE created_at >= datetime('now', '-7 days')")
        self.assertIn("INTERVAL '7 days'", t_off)
        self.assertIn("'YYYY-MM-DD HH24:MI:SS'", t_off)
        t_def = translate_sqlite_to_pg("created_at TEXT NOT NULL DEFAULT (datetime('now'))")
        self.assertIn("DEFAULT (TO_CHAR(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))", t_def)
        # Fixed-width UTC strings preserve exact chronological sorting
        self.assertLess("2026-12-26 23:59:59", "2026-12-27 00:00:00")

    def test_05_pg_advisory_lock_acquire_and_release_on_error(self):
        conn = MagicMock()
        with pg_advisory_lock(conn):
            conn.execute.assert_called_with("SELECT pg_advisory_lock(?)", (PG_INIT_ADVISORY_LOCK_KEY,))
        conn.execute.assert_called_with("SELECT pg_advisory_unlock(?)", (PG_INIT_ADVISORY_LOCK_KEY,))

        conn2 = MagicMock()
        with self.assertRaises(ValueError):
            with pg_advisory_lock(conn2):
                raise ValueError("boom")
        calls = [c.args for c in conn2.execute.call_args_list]
        self.assertEqual(calls[0], ("SELECT pg_advisory_lock(?)", (PG_INIT_ADVISORY_LOCK_KEY,)))
        self.assertEqual(calls[1], ("SELECT pg_advisory_unlock(?)", (PG_INIT_ADVISORY_LOCK_KEY,)))

    def test_06_full_export_manifest_checksums_and_rerun_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "mig_eng.db")
            out_dir = os.path.join(tmp, "pkg")
            init_db(db_path)

            # Verify idempotent rerun applies nothing extra
            c = sqlite3.connect(db_path)
            c.row_factory = sqlite3.Row
            self.assertEqual(run_migrations(c), [])
            c.close()

            res = export_sqlite(db_path, out_dir, include_data=True)
            self.assertEqual(res["check_constraints"], 194)
            self.assertEqual(res["triggers"], 6)
            self.assertEqual(res["tables"], 116)
            self.assertGreater(res["sequences"], 50)

            manifest = json.loads(Path(res["manifest_file"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["tables_count"], 116)
            self.assertEqual(manifest["check_constraints_count"], 194)
            self.assertEqual(manifest["triggers_count"], 6)
            self.assertEqual(manifest["migrations_count"], 13)
            self.assertEqual(len(manifest["row_counts_per_table"]), 116)

            ok, errs = verify_package_checksums(Path(out_dir))
            self.assertTrue(ok, errs)

            # Empty table setval logic must use setval(..., 1, false)
            data_sql = Path(res["data_file"]).read_text(encoding="utf-8")
            self.assertIn("setval(pg_get_serial_sequence(", data_sql)
            self.assertIn(", 1, false)", data_sql)
            self.assertIn("ON CONFLICT DO NOTHING;", data_sql)

    def test_07_verify_script_safety_guards(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@ep-prod.neon.tech/neondb"}, clear=False):
            with self.assertRaises(ValueError):
                assert_safe_test_dsn("")
            with self.assertRaises(RuntimeError):
                assert_safe_test_dsn("postgresql://x:y@ep-prod.neon.tech/neondb", confirm_remote=True)
            with self.assertRaises(RuntimeError):
                # Remote requires --confirm-remote
                assert_safe_test_dsn("postgresql://x:y@ep-test.neon.tech/neondb", confirm_remote=False)
            assert_safe_test_dsn("postgresql://x:y@ep-test.neon.tech/neondb", confirm_remote=True)
            assert_safe_test_dsn("postgresql://x:y@localhost:5432/texlink_test", confirm_remote=False)
        self.assertNotIn("mysecret", redact_secrets("error postgresql://user:mysecret@host/db"))
