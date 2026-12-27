"""TEXLINK Enterprise Admin Control Center — Comprehensive RBAC, CRUD & Security Tests."""

import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from app.config import settings
from app.database import get_db, init_db
from app.main import app
from app.security import hash_password


class TestEnterpriseAdminControlCenter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._tmp = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp.name, "test_ent_admin.db")
        init_db()
        cls.client = TestClient(app)

        # Create Super Admin directly in test DB (no hardcoded prod creds)
        with get_db() as db:
            cur = db.execute(
                """
                INSERT INTO users (full_name, email, phone, password_hash, platform_role, account_type, is_verified, is_active)
                VALUES ('Super Admin', 'sa@texlink.test', '01000000001', ?, 'admin', 'super_admin', 1, 1)
                """,
                (hash_password("SuperAdmin#2026!"),),
            )
            cls.sa_id = cur.lastrowid

        sa_login = cls.client.post("/api/auth/login", json={"email": "sa@texlink.test", "password": "SuperAdmin#2026!"})
        assert sa_login.status_code == 200, sa_login.text
        cls.sa_tok = sa_login.json()["access_token"]
        cls.client.cookies.clear()

        # Regular user with factory org
        u_su = cls.client.post(
            "/api/auth/signup",
            json={
                "full_name": "صاحب مصنع",
                "email": "factory@texlink.test",
                "password": "UserPass#2026!",
                "org_name": "مصنع النيل للملابس",
                "org_type": "factory",
                "governorate": "القليوبية",
            },
        )
        assert u_su.status_code == 201, u_su.text
        cls.user_id = u_su.json()["user_id"]
        cls.org_id = u_su.json()["active_org_id"]
        cls.user_tok = u_su.json()["access_token"]
        cls.client.cookies.clear()

    @classmethod
    def tearDownClass(cls):
        settings.DB_PATH = cls._orig_db
        cls._tmp.cleanup()

    def _h(self, tok: str) -> dict:
        return {"Authorization": f"Bearer {tok}"}

    def test_01_unauthorized_and_signup_escalation_blocked(self):
        # Anonymous rejected (401)
        self.assertEqual(self.client.get("/api/admin/enterprise/overview").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/enterprise/admins").status_code, 401)

        # Regular user rejected (403)
        self.assertEqual(self.client.get("/api/admin/enterprise/overview", headers=self._h(self.user_tok)).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/enterprise/users", headers=self._h(self.user_tok)).status_code, 403)
        self.assertEqual(self.client.post("/api/admin/enterprise/admins", headers=self._h(self.user_tok), json={
            "full_name": "Bad", "email": "bad@texlink.test", "password": "LongPassword#1", "role_code": "super_admin",
        }).status_code, 403)

        # Public signup cannot self-assign admin roles
        for bad_role in ("super_admin", "admin", "content_manager", "analyst"):
            r = self.client.post("/api/auth/signup", json={
                "full_name": "Hacker", "email": f"h_{bad_role}@texlink.test",
                "password": "LongPassword#1", "account_type": bad_role,
            })
            self.assertEqual(r.status_code, 422, f"Expected 422 for {bad_role}, got {r.status_code}")

    def test_02_super_admin_overview_and_rbac_creation(self):
        me = self.client.get("/api/admin/enterprise/me", headers=self._h(self.sa_tok))
        self.assertEqual(me.status_code, 200)
        self.assertTrue(me.json()["is_super_admin"])

        ov = self.client.get("/api/admin/enterprise/overview", headers=self._h(self.sa_tok))
        self.assertEqual(ov.status_code, 200)
        k = ov.json()["kpis"]
        self.assertGreaterEqual(k["total_users"], 2)
        self.assertGreaterEqual(k["factories"], 1)
        self.assertIn("periods", ov.json())
        self.assertIn("health", ov.json())

        # Create specialized managers
        roles = [
            ("content_manager", "cm@texlink.test"),
            ("verification_manager", "vm@texlink.test"),
            ("marketplace_manager", "mm@texlink.test"),
            ("analyst", "an@texlink.test"),
        ]
        for role, email in roles:
            cr = self.client.post("/api/admin/enterprise/admins", headers=self._h(self.sa_tok), json={
                "full_name": role, "email": email, "password": "ManagerPass#2026!", "role_code": role,
            })
            self.assertEqual(cr.status_code, 201, cr.text)

        # Duplicate rejected
        dup = self.client.post("/api/admin/enterprise/admins", headers=self._h(self.sa_tok), json={
            "full_name": "Dup", "email": "cm@texlink.test", "password": "ManagerPass#2026!", "role_code": "content_manager",
        })
        self.assertEqual(dup.status_code, 409)

        # Login each role and verify strict RBAC boundaries
        tokens = {}
        for role, email in roles:
            lr = self.client.post("/api/auth/login", json={"email": email, "password": "ManagerPass#2026!"})
            self.assertEqual(lr.status_code, 200)
            tokens[role] = lr.json()["access_token"]
            self.client.cookies.clear()

        # content_manager: allowed content, blocked users/orgs/admins/settings
        self.assertEqual(self.client.get("/api/admin/enterprise/content?tab=posts", headers=self._h(tokens["content_manager"])).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/enterprise/users", headers=self._h(tokens["content_manager"])).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/enterprise/admins", headers=self._h(tokens["content_manager"])).status_code, 403)
        self.assertEqual(self.client.put("/api/admin/enterprise/settings", headers=self._h(tokens["content_manager"]), json={"updates": {"platform_name": "HACK"}}).status_code, 403)

        # verification_manager: can verify factory, blocked content moderation & admins
        self.assertEqual(self.client.put(f"/api/admin/enterprise/orgs/{self.org_id}", headers=self._h(tokens["verification_manager"]), json={"verification_status": "verified"}).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/enterprise/content", headers=self._h(tokens["verification_manager"])).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/enterprise/admins", headers=self._h(tokens["verification_manager"])).status_code, 403)

        # analyst: read-only + CSV export allowed; ALL mutations blocked
        self.assertEqual(self.client.get("/api/admin/enterprise/analytics", headers=self._h(tokens["analyst"])).status_code, 200)
        csv_r = self.client.get("/api/admin/enterprise/analytics/export?report=users", headers=self._h(tokens["analyst"]))
        self.assertEqual(csv_r.status_code, 200)
        self.assertIn("text/csv", csv_r.headers.get("content-type", ""))
        self.assertEqual(self.client.put(f"/api/admin/enterprise/users/{self.user_id}", headers=self._h(tokens["analyst"]), json={"is_active": False}).status_code, 403)
        self.assertEqual(self.client.put(f"/api/admin/enterprise/orgs/{self.org_id}", headers=self._h(tokens["analyst"]), json={"is_active": False}).status_code, 403)

        # Super Admin cannot demote/suspend self
        self.assertEqual(self.client.put(f"/api/admin/enterprise/admins/{self.sa_id}", headers=self._h(self.sa_tok), json={"is_active": False}).status_code, 400)
        self.assertEqual(self.client.put(f"/api/admin/enterprise/admins/{self.sa_id}", headers=self._h(self.sa_tok), json={"role_code": "analyst"}).status_code, 400)

    def test_03_users_orgs_settings_audit_and_session_revocation(self):
        # Settings: block secret keys, save non-secret keys
        bad_set = self.client.put("/api/admin/enterprise/settings", headers=self._h(self.sa_tok), json={"updates": {"resend_api_key": "nope"}})
        self.assertEqual(bad_set.status_code, 400)
        ok_set = self.client.put("/api/admin/enterprise/settings", headers=self._h(self.sa_tok), json={"updates": {"platform_name": "TEXLINK Enterprise"}})
        self.assertEqual(ok_set.status_code, 200)
        st = self.client.get("/api/admin/enterprise/settings", headers=self._h(self.sa_tok)).json()["items"]
        self.assertTrue(any(x["key"] == "platform_name" and x["value"] == "TEXLINK Enterprise" for x in st))

        # Orgs detail includes factory_profile
        od = self.client.get(f"/api/admin/enterprise/orgs/{self.org_id}", headers=self._h(self.sa_tok))
        self.assertEqual(od.status_code, 200)
        self.assertIsNotNone(od.json()["factory_profile"])

        # Suspend regular user -> old JWT immediately rejected
        susp = self.client.put(f"/api/admin/enterprise/users/{self.user_id}", headers=self._h(self.sa_tok), json={"is_active": False, "reason": "policy test"})
        self.assertEqual(susp.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=self._h(self.user_tok)).status_code, 401)
        # Restore user
        self.assertEqual(self.client.put(f"/api/admin/enterprise/users/{self.user_id}", headers=self._h(self.sa_tok), json={"is_active": True}).status_code, 200)

        # Audit logs recorded actions
        al = self.client.get("/api/admin/enterprise/audit-logs", headers=self._h(self.sa_tok))
        self.assertEqual(al.status_code, 200)
        actions = {x["action"] for x in al.json()["items"]}
        self.assertIn("ENT_ADMIN_CREATED", actions)
        self.assertIn("ENT_SETTINGS_UPDATED", actions)
        self.assertIn("ENT_USER_UPDATED", actions)

        # Notifications center responds with live alerts
        nt = self.client.get("/api/admin/enterprise/notifications", headers=self._h(self.sa_tok))
        self.assertEqual(nt.status_code, 200)
        self.assertGreater(nt.json()["total"], 0)

        # Revoke all sessions invalidates current token immediately
        tmp_login = self.client.post("/api/auth/login", json={"email": "sa@texlink.test", "password": "SuperAdmin#2026!"})
        tok_before = tmp_login.json()["access_token"]
        self.client.cookies.clear()
        rev = self.client.post("/api/admin/enterprise/sessions/revoke-all", headers=self._h(tok_before))
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=self._h(tok_before)).status_code, 401)
