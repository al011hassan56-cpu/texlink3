"""TEXLINK Real Production Infrastructure Tests (PG adapter, Object Storage, Email, Health, Resend Verification)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from app.config import settings
from app.database import init_db
from app.main import app
from app.pg_adapter import PgConnection, _HybridRow, normalize_pg_dsn, split_sql_script, translate_sqlite_to_pg
from app.services import email_service, storage
from scripts.export_sqlite_to_postgres import export_sqlite


class TestTexlinkProductionInfra(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_up = settings.UPLOAD_DIR
        cls._tmp = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp.name, "test_prod_infra.db")
        settings.UPLOAD_DIR = Path(cls._tmp.name) / "uploads"
        init_db()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        settings.DB_PATH = cls._orig_db
        settings.UPLOAD_DIR = cls._orig_up
        cls._tmp.cleanup()

    def test_01_pg_sql_translator_and_hybrid_row(self):
        # ? placeholders translated except inside string literals
        self.assertEqual(
            translate_sqlite_to_pg("SELECT * FROM users WHERE email = ? AND note = 'why?'"),
            "SELECT * FROM users WHERE email = %s AND note = 'why?'",
        )
        # datetime helpers
        self.assertIn("CURRENT_TIMESTAMP", translate_sqlite_to_pg("SELECT datetime('now')"))
        self.assertIn("INTERVAL '7 days'", translate_sqlite_to_pg("SELECT * FROM u WHERE created_at >= datetime('now', '-7 days')"))
        # INSERT OR IGNORE
        ig = translate_sqlite_to_pg("INSERT OR IGNORE INTO user_blocks (blocker_user_id, blocked_user_id) VALUES (?, ?)")
        self.assertTrue(ig.startswith("INSERT INTO user_blocks"))
        self.assertIn("ON CONFLICT DO NOTHING", ig)
        # PRAGMA table_info
        pi = translate_sqlite_to_pg("PRAGMA table_info(service_requests)")
        self.assertIn("information_schema.columns", pi)
        self.assertIn("table_name = 'service_requests'", pi)
        # PRAGMA foreign_keys ignored safely
        self.assertEqual(translate_sqlite_to_pg("PRAGMA foreign_keys = ON;"), "SELECT 1")
        # DDL AUTOINCREMENT & MAX(0, ...)
        self.assertIn("BIGSERIAL PRIMARY KEY", translate_sqlite_to_pg("id INTEGER PRIMARY KEY AUTOINCREMENT"))
        self.assertIn("GREATEST(0,", translate_sqlite_to_pg("UPDATE t SET c = MAX(0, c - 1)"))

        row = _HybridRow(["id", "name"], (7, "TEXLINK"))
        self.assertEqual(row["id"], 7)
        self.assertEqual(row[1], "TEXLINK")
        self.assertEqual(list(row.keys()), ["id", "name"])

    def test_02_storage_adapter_local_and_env_detection_and_sigv4(self):
        key = "unit_test_sample.txt"
        backend = storage.put_object(key, b"hello texlink", "text/plain")
        self.assertEqual(backend, "local_filesystem")
        self.assertEqual(storage.get_object_bytes(key), b"hello texlink")
        storage.delete_object(key)
        self.assertIsNone(storage.get_object_bytes(key))

        with patch.dict(os.environ, {"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "svc-key"}, clear=False):
            self.assertEqual(storage.get_storage_status(), {"provider": "supabase_storage", "persistent": True, "bucket": "texlink-private"})

        cfg = {
            "endpoint": "https://account.r2.cloudflarestorage.com",
            "bucket": "texlink-private",
            "ak": "testak",
            "sk": "testsk",
            "region": "auto",
        }
        url, hdrs = storage._s3_signed_headers(cfg, "PUT", "abc/file.png", b"img", "image/png")
        self.assertEqual(url, "https://account.r2.cloudflarestorage.com/texlink-private/abc/file.png")
        self.assertIn("AWS4-HMAC-SHA256 Credential=testak/", hdrs["Authorization"])
        self.assertIn("x-amz-content-sha256", hdrs)

    def test_03_email_service_honest_unconfigured_and_provider_detection(self):
        with patch.dict(os.environ, {"RESEND_API_KEY": "", "SMTP_HOST": "", "EMAIL_FROM": ""}, clear=False):
            self.assertEqual(email_service.get_email_status(), {"provider": "unconfigured", "configured": False})
            res = email_service.send_email("test@example.com", "Hi", "<p>Hi</p>", "Hi")
            self.assertFalse(res["sent"])
            self.assertEqual(res["provider"], "unconfigured")

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test", "EMAIL_FROM": "noreply@texlink.eg"}, clear=False):
            self.assertEqual(email_service.get_email_status(), {"provider": "resend", "configured": True})

    def test_04_health_endpoint_real_status_without_secrets(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("database", body)
        self.assertIn("connected", body["database"])
        self.assertIn("storage", body)
        self.assertIn("email", body)
        self.assertIn("debug_tokens_enabled", body)
        # Never leak DSN, keys, or filesystem paths
        raw = r.text.lower()
        self.assertNotIn("postgres://", raw)
        self.assertNotIn("postgresql://", raw)
        self.assertNotIn("secret_key=", raw)
        self.assertNotIn("resend_api_key", raw)

    def test_05_resend_verification_endpoint_honest(self):
        # Unauthenticated blocked
        self.assertEqual(self.client.post("/api/auth/resend-verification").status_code, 401)
        su = self.client.post(
            "/api/auth/signup",
            json={"full_name": "مستخدم بريد", "email": "mailcheck@texlink.eg", "password": "Strong#Password2026"},
        )
        self.assertEqual(su.status_code, 201, su.text)
        tok = su.json()["access_token"]
        self.assertFalse(su.json()["email_verification_sent"])
        with patch.dict(os.environ, {"RESEND_API_KEY": "", "SMTP_HOST": "", "EMAIL_FROM": ""}, clear=False):
            rv = self.client.post("/api/auth/resend-verification", headers={"Authorization": f"Bearer {tok}"})
            self.assertEqual(rv.status_code, 200)
            self.assertFalse(rv.json()["sent"])
            self.assertEqual(rv.json()["provider"], "unconfigured")

    def test_06_pg_adapter_neon_dsn_splitter_triggers_and_savepoint(self):
        # Neon DSN normalization adds sslmode=require
        self.assertEqual(
            normalize_pg_dsn("postgres://u:p@ep-cool-pooler.us-east-2.aws.neon.tech/neondb"),
            "postgresql://u:p@ep-cool-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require",
        )
        # Preserve explicit sslmode
        self.assertIn(
            "sslmode=verify-full",
            normalize_pg_dsn("postgresql://u:p@ep-cool.neon.tech/neondb?sslmode=verify-full"),
        )
        # Quote- and trigger-aware SQL script splitter
        script = """
        CREATE TABLE t (id INT, note TEXT);
        CREATE TRIGGER trg_t_no_del BEFORE DELETE ON t
        BEGIN
            SELECT RAISE(ABORT, 'immutable; really');
        END;
        INSERT INTO t VALUES (1, 'a;b');
        """
        stmts = split_sql_script(script)
        self.assertEqual(len(stmts), 3)
        self.assertIn("RAISE(ABORT, 'immutable; really')", stmts[1])
        # Trigger translation -> PL/pgSQL
        pg_trg = translate_sqlite_to_pg(stmts[1])
        self.assertIn("RETURNS trigger AS $$", pg_trg)
        self.assertIn("RAISE EXCEPTION 'immutable; really'", pg_trg)
        self.assertIn("EXECUTE FUNCTION fn_trg_t_no_del()", pg_trg)
        # PRAGMA table_info with quotes + DEFAULT (datetime('now'))
        self.assertIn(
            "table_name = 'users'",
            translate_sqlite_to_pg('PRAGMA table_info("users")'),
        )
        self.assertIn(
            "DEFAULT (TO_CHAR(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))",
            translate_sqlite_to_pg("created_at TEXT NOT NULL DEFAULT (datetime('now'))"),
        )
        # SAVEPOINT-safe INSERT on table without `id` column MUST NOT call conn.rollback()
        raw_conn = MagicMock()
        cur = MagicMock()
        raw_conn.cursor.return_value = cur

        def fake_execute(sql, params=None):
            if "RETURNING id" in sql:
                raise Exception('column "id" does not exist')
            return None

        cur.execute.side_effect = fake_execute
        cur.rowcount = 1
        pg_conn = PgConnection(raw_conn)
        res = pg_conn.execute("INSERT INTO schema_migrations (version, name) VALUES (?, ?)", ("012", "test"))
        self.assertEqual(res.rowcount, 1)
        raw_conn.rollback.assert_not_called()
        executed_sqls = [c.args[0] for c in cur.execute.call_args_list]
        self.assertTrue(any("SAVEPOINT _texlink_ret_id" in s for s in executed_sqls))
        self.assertTrue(any("ROLLBACK TO SAVEPOINT _texlink_ret_id" in s for s in executed_sqls))

    def test_07_export_script_is_neon_safe_and_complete(self):
        out_dir = os.path.join(self._tmp.name, "pg_exp")
        res = export_sqlite(settings.DB_PATH, out_dir, include_data=True)
        self.assertGreater(res["tables"], 50)
        self.assertGreater(res["foreign_keys"], 10)
        self.assertEqual(res["triggers"], 6)
        schema_sql = Path(res["schema_file"]).read_text(encoding="utf-8")
        data_sql = Path(res["data_file"]).read_text(encoding="utf-8")
        constraints_sql = Path(res["constraints_file"]).read_text(encoding="utf-8")
        triggers_sql = Path(res["triggers_file"]).read_text(encoding="utf-8")
        verify_sql = Path(res["verify_file"]).read_text(encoding="utf-8")
        self.assertNotIn("SET session_replication_role", data_sql)
        self.assertNotIn("SET session_replication_role", schema_sql)
        self.assertNotIn("FOREIGN KEY", schema_sql)
        self.assertIn("uq_users_email_lower", schema_sql)
        self.assertIn("ADD CONSTRAINT", constraints_sql)
        self.assertIn("RETURNS trigger AS $$", triggers_sql)
        self.assertIn("trg_demo_ledger_no_delete", triggers_sql)
        self.assertIn("trg_master_audit_no_update", triggers_sql)
        self.assertIn("ON CONFLICT DO NOTHING", data_sql)
        self.assertIn("expected_rows", verify_sql)

    def test_08_r2_presigned_url_and_document_signed_url_rbac(self):
        cfg = {
            "endpoint": "https://acct.r2.cloudflarestorage.com",
            "bucket": "texlink-private",
            "ak": "ak123",
            "sk": "sk456",
            "region": "auto",
        }
        with patch.dict(os.environ, {
            "SUPABASE_URL": "",
            "SUPABASE_SERVICE_ROLE_KEY": "",
            "S3_ENDPOINT_URL": cfg["endpoint"],
            "S3_BUCKET": cfg["bucket"],
            "S3_ACCESS_KEY_ID": cfg["ak"],
            "S3_SECRET_ACCESS_KEY": cfg["sk"],
            "S3_REGION": "auto",
        }, clear=False):
            st = storage.get_storage_status()
            self.assertEqual(st["provider"], "cloudflare_r2")
            self.assertTrue(st["persistent"])
            self.assertEqual(st["bucket"], "texlink-private")
            signed = storage.build_s3_presigned_get_url(cfg, "orders/ref.png", expires_in=120)
            self.assertTrue(signed.startswith("https://acct.r2.cloudflarestorage.com/texlink-private/orders/ref.png?"))
            self.assertIn("X-Amz-Algorithm=AWS4-HMAC-SHA256", signed)
            self.assertIn("X-Amz-Expires=120", signed)
            self.assertIn("X-Amz-Signature=", signed)

        # Signed URL endpoint enforces auth/RBAC on private docs
        su = self.client.post(
            "/api/auth/signup",
            json={"full_name": "مالك الملف", "email": "docowner@texlink.eg", "password": "Strong#Password2026"},
        )
        owner_tok = su.json()["access_token"]
        up = self.client.post(
            "/api/documents/upload",
            headers={"Authorization": f"Bearer {owner_tok}"},
            data={"entity_type": "general", "visibility": "private"},
            files={"file": ("note.txt", b"secret texlink doc", "text/plain")},
        )
        self.assertEqual(up.status_code, 201, up.text)
        doc_id = up.json()["id"]
        # Clear cookies to test anonymous access honestly
        self.client.cookies.clear()
        self.assertEqual(self.client.get(f"/api/documents/{doc_id}/signed-url").status_code, 401)
        ok_resp = self.client.get(f"/api/documents/{doc_id}/signed-url", headers={"Authorization": f"Bearer {owner_tok}"})
        self.assertEqual(ok_resp.status_code, 200)
        self.assertIn("/download", ok_resp.json()["url"])

    def test_09_resend_retry_and_invitation_email_escaping(self):
        fake_503 = MagicMock(status_code=503)
        fake_200 = MagicMock(status_code=200)
        fake_200.json.return_value = {"id": "re_msg_123"}
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key", "EMAIL_FROM": "TEXLINK <noreply@texlink.eg>"}, clear=False):
            with patch("app.services.email_service.httpx.post", side_effect=[fake_503, fake_200]) as mock_post:
                res = email_service.send_invitation_email(
                    "guest@example.com",
                    "<script>alert(1)</script>",
                    "مصنع النيل",
                    "https://texlink3.vercel.app/#join",
                )
                self.assertTrue(res["sent"])
                self.assertEqual(res["provider"], "resend")
                self.assertEqual(res["message_id"], "re_msg_123")
                self.assertEqual(mock_post.call_count, 2)
                sent_html = mock_post.call_args.kwargs["json"]["html"]
                self.assertNotIn("<script>", sent_html)
                self.assertIn("&lt;script&gt;", sent_html)

    def test_10_csp_csrf_and_cookie_first_frontend(self):
        home = self.client.get("/")
        csp = home.headers.get("content-security-policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(home.headers.get("x-frame-options"), "DENY")

        # Cookie-authenticated cross-origin POST must be blocked by CSRF guard
        self.client.cookies.clear()
        su = self.client.post(
            "/api/auth/signup",
            json={"full_name": "مختبر CSRF", "email": "csrf@texlink.eg", "password": "Strong#Password2026"},
        )
        self.assertEqual(su.status_code, 201)
        evil = self.client.post(
            "/api/auth/logout",
            headers={"Origin": "https://evil.example.com"},
        )
        self.assertEqual(evil.status_code, 403)
        # Bearer API client bypasses cookie CSRF guard cleanly
        bearer_ok = self.client.post(
            "/api/auth/logout",
            headers={"Authorization": f"Bearer {su.json()['access_token']}", "Origin": "https://external-api.example.com"},
        )
        self.assertEqual(bearer_ok.status_code, 200)

        # Client api.js no longer persists JWT in localStorage
        api_js = Path("static/js/api.js").read_text(encoding="utf-8")
        self.assertNotIn("localStorage.setItem('texlink_token'", api_js)
        self.assertIn("localStorage.removeItem('texlink_token')", api_js)

    def test_11_ilike_translation_verify_pg_guards_email_dedupe_and_audiences(self):
        # LIKE -> ILIKE outside string literals only
        self.assertEqual(
            translate_sqlite_to_pg("SELECT * FROM organizations WHERE name LIKE ? AND note = 'I LIKE cotton'"),
            "SELECT * FROM organizations WHERE name ILIKE %s AND note = 'I LIKE cotton'",
        )

        # verify_pg_migration safety guards (never uses DATABASE_URL, refuses prod match, redacts DSN)
        from scripts.verify_pg_migration import assert_safe_test_dsn, redact_secrets
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@ep-prod.neon.tech/neondb"}, clear=False):
            with self.assertRaises(ValueError):
                assert_safe_test_dsn("")
            with self.assertRaises(RuntimeError):
                assert_safe_test_dsn("postgresql://u2:p2@ep-prod.neon.tech/neondb")
            # Different remote host/branch requires explicit confirm_remote=True
            assert_safe_test_dsn("postgresql://u:p@ep-test-branch.neon.tech/neondb", confirm_remote=True)
        self.assertNotIn("secretpw", redact_secrets("failed on postgresql://admin:secretpw@host/db"))

        # Email deduplication prevents duplicate sends within TTL window
        email_service._RECENT_SENT.clear()
        fake_200 = MagicMock(status_code=200)
        fake_200.json.return_value = {"id": "re_dedupe_1"}
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key", "EMAIL_FROM": "TEXLINK <noreply@texlink.eg>"}, clear=False):
            with patch("app.services.email_service.httpx.post", return_value=fake_200) as mp:
                r1 = email_service.send_order_status_update_email("buyer@example.com", "ORD-1", "confirmed")
                r2 = email_service.send_order_status_update_email("buyer@example.com", "ORD-1", "confirmed")
                self.assertTrue(r1["sent"])
                self.assertTrue(r2.get("deduplicated"))
                self.assertEqual(mp.call_count, 1)

        # Production ephemeral storage guard blocks silent /tmp writes for private/admin_only files
        with patch.dict(os.environ, {"SUPABASE_URL": "", "S3_ENDPOINT_URL": "", "VERCEL": "1", "TEXLINK_ALLOW_EPHEMERAL_UPLOADS": "false"}, clear=False):
            with self.assertRaises(RuntimeError):
                storage.put_object("priv_check.png", b"data", "image/png", allow_ephemeral=False)

        # /api/v4/growth/audiences exposes strictly public metadata (no PII / internal fields)
        aud = self.client.get("/api/v4/growth/audiences")
        self.assertEqual(aud.status_code, 200)
        raw_aud = aud.text.lower()
        for forbidden in ("password", "email", "phone", "token", "secret", "whatsapp"):
            self.assertNotIn(forbidden, raw_aud)
