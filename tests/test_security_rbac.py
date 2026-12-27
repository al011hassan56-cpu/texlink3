import os
import tempfile
import unittest
from fastapi.testclient import TestClient

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["TEXLINK_DB_PATH"] = _tmp.name
os.environ["TEXLINK_AUTO_SEED"] = "true"
os.environ["TEXLINK_DEMO_PASSWORD"] = "TestOnlyPass!2026"

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


class TestSecurityAndRBAC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_debug_tokens = settings.DEBUG_RETURN_AUTH_TOKENS
        settings.DEBUG_RETURN_AUTH_TOKENS = True
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        settings.DEBUG_RETURN_AUTH_TOKENS = cls._orig_debug_tokens
        cls.client.__exit__(None, None, None)
        if os.path.exists(_tmp.name):
            os.unlink(_tmp.name)

    def _login(self, email: str) -> str:
        self.client.cookies.clear()
        r = self.client.post("/api/auth/login", json={"email": email, "password": "TestOnlyPass!2026"})
        self.assertEqual(r.status_code, 200)
        self.client.cookies.clear()
        return r.json()["access_token"]

    def test_unauthenticated_blocked(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/orders").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/analytics").status_code, 401)
        self.assertEqual(self.client.post("/api/procurement/purchase-requests", json={}).status_code, 401)

    def test_privilege_escalation_blocked(self):
        buyer_token = self._login("buyer@texlink.eg")
        r = self.client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {buyer_token}"})
        self.assertEqual(r.status_code, 403)

        r2 = self.client.put(
            "/api/admin/organizations/1/verify",
            json={"verification_status": "verified"},
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        self.assertEqual(r2.status_code, 403)

    def test_cross_org_rls_isolation(self):
        buyer_token = self._login("buyer@texlink.eg")
        sup_token = self._login("supplier@texlink.eg")
        fac_token = self._login("factory@texlink.eg")

        rfqs = self.client.get("/api/procurement/rfqs?scope=mine", headers={"Authorization": f"Bearer {buyer_token}"}).json()
        rfq_id = rfqs[0]["id"]
        rcmp = self.client.get(f"/api/procurement/rfqs/{rfq_id}/compare", headers={"Authorization": f"Bearer {sup_token}"})
        self.assertEqual(rcmp.status_code, 403)

        r_upd = self.client.put(
            "/api/orgs/1",
            json={"name": "Hacked Org"},
            headers={"Authorization": f"Bearer {fac_token}"},
        )
        self.assertEqual(r_upd.status_code, 403)

    def test_sql_injection_safety(self):
        r = self.client.get("/api/public/directory?q=' OR 1=1 --")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), [])

    def test_password_reset_flow(self):
        r1 = self.client.post("/api/auth/password-reset/request", json={"email": "brand@texlink.eg"})
        self.assertEqual(r1.status_code, 200)
        token = r1.json()["reset_token"]
        r2 = self.client.post(
            "/api/auth/password-reset/confirm",
            json={"token": token, "new_password": "NewBrandPassword123!"},
        )
        self.assertEqual(r2.status_code, 200)
        r_login = self.client.post("/api/auth/login", json={"email": "brand@texlink.eg", "password": "NewBrandPassword123!"})
        self.assertEqual(r_login.status_code, 200)


if __name__ == "__main__":
    unittest.main()
