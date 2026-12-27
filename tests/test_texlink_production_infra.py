"""TEXLINK Real Production Infrastructure Tests (PG adapter, Object Storage, Email, Health, Resend Verification)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.config import settings
from app.database import init_db
from app.main import app
from app.pg_adapter import _HybridRow, translate_sqlite_to_pg
from app.services import email_service, storage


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
            self.assertEqual(storage.get_storage_status(), {"provider": "supabase_storage", "persistent": True})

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
