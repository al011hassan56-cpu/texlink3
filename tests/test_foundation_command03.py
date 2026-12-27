"""COMMAND 03 — Database Integrity, Migrations & Backend Foundation Tests."""

import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
_tmp_uploads = tempfile.mkdtemp(prefix="texlink_c03_up_")

os.environ["TEXLINK_DB_PATH"] = _tmp_db.name
os.environ["TEXLINK_UPLOAD_DIR"] = _tmp_uploads
os.environ["TEXLINK_AUTO_SEED"] = "true"
os.environ["TEXLINK_DEMO_PASSWORD"] = "TestOnlyPass!2026"

from app.config import settings  # noqa: E402
from app.database import init_db  # noqa: E402
from app.main import app, _RATE_BUCKETS  # noqa: E402

REQUIRED_TABLES = [
    "users", "roles", "permissions", "role_permissions",
    "organizations", "organization_members",
    "catalog_items", "categories", "services_directory",
    "orders", "order_items", "quotations",
    "financing_requests", "financiers", "settlements",
    "digital_products", "pattern_files",
    "affiliate_accounts", "referrals", "commissions",
    "community_posts", "community_comments",
    "notifications", "documents", "audit_logs",
    "schema_migrations",
]


class TestFoundationCommand03(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_up = settings.UPLOAD_DIR
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        cls._orig_dt = settings.DEBUG_RETURN_AUTH_TOKENS
        settings.DB_PATH = _tmp_db.name
        settings.UPLOAD_DIR = Path(_tmp_uploads)
        settings.DEBUG_RETURN_AUTH_TOKENS = True
        settings.RATE_LIMIT_ENABLED = False
        init_db(_tmp_db.name)
        from scripts.seed_demo import seed_if_empty
        seed_if_empty()
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        settings.DB_PATH = cls._orig_db
        settings.UPLOAD_DIR = cls._orig_up
        settings.RATE_LIMIT_ENABLED = cls._orig_rl
        settings.DEBUG_RETURN_AUTH_TOKENS = cls._orig_dt
        if os.path.exists(_tmp_db.name):
            os.unlink(_tmp_db.name)
        shutil.rmtree(_tmp_uploads, ignore_errors=True)

    def _login(self, email: str) -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": "TestOnlyPass!2026"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_01_migrations_integrity_and_required_entities(self):
        # Running init_db twice must be completely idempotent
        init_db(_tmp_db.name)
        conn = sqlite3.connect(_tmp_db.name)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            for t in REQUIRED_TABLES:
                self.assertIn(t, tables, f"Missing required table: {t}")

            migs = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            self.assertTrue({"001", "002", "003"}.issubset(migs))

            fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
            self.assertEqual(fk_violations, [], f"Foreign key integrity violations: {fk_violations}")

            idx_names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
            self.assertIn("idx_catalog_org_sku", idx_names)
            self.assertIn("idx_orders_stage_pay", idx_names)
            self.assertIn("idx_audit_entity", idx_names)
        finally:
            conn.close()

    def test_02_expired_tokens_rejected(self):
        # Signup & force expire email_verification token
        rs = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Expiry User", "email": "expiry@test.eg", "password": "Password@123"},
        )
        self.assertEqual(rs.status_code, 201, rs.text)
        v_token = rs.json().get("verification_token")
        self.assertTrue(v_token)

        conn = sqlite3.connect(_tmp_db.name)
        conn.execute("UPDATE email_verifications SET expires_at = '2020-01-01 00:00:00' WHERE token = ?", (v_token,))
        conn.commit()
        conn.close()

        rv = self.client.post(f"/api/auth/verify-email?token={v_token}")
        self.assertEqual(rv.status_code, 400)

        # Password reset expired token rejected
        rr = self.client.post("/api/auth/password-reset/request", json={"email": "expiry@test.eg"})
        r_token = rr.json().get("reset_token")
        conn = sqlite3.connect(_tmp_db.name)
        conn.execute("UPDATE password_resets SET expires_at = '2020-01-01 00:00:00' WHERE token = ?", (r_token,))
        conn.commit()
        conn.close()

        rc = self.client.post("/api/auth/password-reset/confirm", json={"token": r_token, "new_password": "NewPassword@123"})
        self.assertEqual(rc.status_code, 400)

    def test_03_logout_revokes_bearer_jwt(self):
        tok = self._login("brand@texlink.eg")
        self.assertEqual(self.client.get("/api/auth/me", headers=self._h(tok)).status_code, 200)
        lo = self.client.post("/api/auth/logout", headers=self._h(tok))
        self.assertEqual(lo.status_code, 200)
        # Old bearer token must now be invalid!
        self.assertEqual(self.client.get("/api/auth/me", headers=self._h(tok)).status_code, 401)

    def test_04_prod_mode_hides_auth_tokens(self):
        old_val = settings.DEBUG_RETURN_AUTH_TOKENS
        settings.DEBUG_RETURN_AUTH_TOKENS = False
        try:
            rr = self.client.post("/api/auth/password-reset/request", json={"email": "buyer@texlink.eg"})
            self.assertEqual(rr.status_code, 200)
            self.assertNotIn("reset_token", rr.json())
        finally:
            settings.DEBUG_RETURN_AUTH_TOKENS = old_val

    def test_05_upload_magic_bytes_and_duplicate_sku(self):
        sup_tok = self._login("supplier@texlink.eg")
        # Spoofed PDF containing HTML
        bad_pdf = self.client.post(
            "/api/documents/upload",
            files={"file": ("fake.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")},
            data={"entity_type": "general", "visibility": "private"},
            headers=self._h(sup_tok),
        )
        self.assertEqual(bad_pdf.status_code, 400)

        # Duplicate SKU within same org returns 409
        dup = self.client.post(
            "/api/orgs/catalog",
            json={"sku": "TX-004", "name": "Duplicate SKU Test", "category": "أقمشة شتوية", "moq": 10, "reference_price": 100},
            headers=self._h(sup_tok),
        )
        self.assertEqual(dup.status_code, 409)

    def test_06_pagination_headers_and_order_stage_sync(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        # Security headers
        rh = self.client.get("/api/health")
        self.assertEqual(rh.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(rh.headers.get("X-Frame-Options"), "DENY")
        self.assertTrue(rh.headers.get("X-Request-ID"))

        # Pagination envelope
        rp = self.client.get("/api/network/companies?paginated=true&limit=2&offset=0")
        self.assertEqual(rp.status_code, 200)
        body = rp.json()
        self.assertEqual(set(body.keys()), {"items", "total", "limit", "offset"})
        self.assertEqual(len(body["items"]), 2)
        self.assertGreaterEqual(body["total"], 6)

        rp_prod = self.client.get("/api/marketplace/products?paginated=true&limit=2&offset=0")
        self.assertEqual(rp_prod.json()["limit"], 2)
        self.assertGreaterEqual(rp_prod.json()["total"], 4)

        rp_users = self.client.get("/api/admin/users?paginated=true&limit=3&offset=0", headers=self._h(admin_tok))
        self.assertEqual(rp_users.status_code, 200)
        self.assertEqual(len(rp_users.json()["items"]), 3)

        rp_audit = self.client.get("/api/admin/audit-logs?paginated=true&limit=2&offset=0", headers=self._h(admin_tok))
        self.assertEqual(rp_audit.status_code, 200)
        self.assertIn("total", rp_audit.json())

        # Legacy order status update syncs commercial_stage
        prods = self.client.get("/api/marketplace/products").json()
        ro = self.client.post(
            "/api/marketplace/orders",
            json={
                "seller_org_id": prods[0]["org_id"],
                "title": "Sync Test Order",
                "items": [{"item_name": "Item", "quantity": 10, "unit_price": 100}],
            },
            headers=self._h(buyer_tok),
        )
        oid = ro.json()["id"]
        rs = self.client.post(f"/api/orders/{oid}/status", json={"status": "in_production"}, headers=self._h(buyer_tok))
        self.assertEqual(rs.status_code, 200, rs.text)
        det = self.client.get(f"/api/orders/{oid}", headers=self._h(buyer_tok)).json()["order"]
        self.assertEqual(det["status"], "in_production")
        self.assertEqual(det["commercial_stage"], "processing")

    def test_07_validation_error_format(self):
        r = self.client.post("/api/auth/signup", json={"email": "bad"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("errors", r.json())
        self.assertIn("request_id", r.json())

    def test_08_rate_limit_enforced(self):
        _RATE_BUCKETS.clear()
        settings.RATE_LIMIT_ENABLED = True
        try:
            statuses = [
                self.client.post("/api/auth/login", json={"email": "nobody@texlink.eg", "password": "wrong"}).status_code
                for _ in range(16)
            ]
            self.assertIn(429, statuses)
        finally:
            settings.RATE_LIMIT_ENABLED = False
            _RATE_BUCKETS.clear()
