"""COMMAND 07A — Independent Affiliate Network Tests."""

import os
import tempfile
import unittest
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()

os.environ["TEXLINK_DB_PATH"] = _tmp_db.name
os.environ["TEXLINK_AUTO_SEED"] = "true"
os.environ["TEXLINK_DEMO_PASSWORD"] = "TestOnlyPass!2026"
os.environ["TEXLINK_RATE_LIMIT_ENABLED"] = "false"

from app.config import settings  # noqa: E402
from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


class TestAffiliateCommand07(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        settings.DB_PATH = _tmp_db.name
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
        settings.RATE_LIMIT_ENABLED = cls._orig_rl
        if os.path.exists(_tmp_db.name):
            os.unlink(_tmp_db.name)

    def _login(self, email: str) -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": "TestOnlyPass!2026"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_affiliate_campaigns_dedup_fraud_and_full_commission_workflow(self):
        admin_tok = self._login("admin@texlink.eg")
        aff_tok = self._login("service@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        # 1. Affiliate registers
        reg = self.client.post(
            "/api/affiliate/register",
            json={"display_name": "شريك تسويق المحلة", "channels": "واتساب + تيليجرام"},
            headers=self._h(aff_tok),
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        code = reg.json()["referral_code"]

        # 2. Admin creates product campaign
        prods = self.client.get("/api/marketplace/products").json()
        p = prods[0]
        cmp_r = self.client.post(
            "/api/affiliate/admin/campaigns",
            json={"name": "حملة شتاء 2026", "catalog_item_id": p["id"], "commission_rate": 0.05},
            headers=self._h(admin_tok),
        )
        self.assertEqual(cmp_r.status_code, 201, cmp_r.text)
        self.assertGreaterEqual(len(self.client.get("/api/affiliate/campaigns").json()), 1)

        # 3. Duplicate manual referral blocked (409)
        r1 = self.client.post(
            "/api/affiliate/referrals",
            json={"lead_name": "متجر النخبة", "lead_contact": "01099887766"},
            headers=self._h(aff_tok),
        )
        self.assertEqual(r1.status_code, 201)
        r2 = self.client.post(
            "/api/affiliate/referrals",
            json={"lead_name": "متجر النخبة مكرر", "lead_contact": "01099887766"},
            headers=self._h(aff_tok),
        )
        self.assertEqual(r2.status_code, 409)

        # 4. Self-referral fraud check (affiliate buys using own code -> 0 commission)
        self_ord = self.client.post(
            "/api/marketplace/orders",
            json={
                "seller_org_id": p["org_id"],
                "title": "Self referral attempt",
                "affiliate_code": code,
                "items": [{"item_name": p["name"], "quantity": 10, "unit_price": 100}],
            },
            headers=self._h(aff_tok),
        )
        self.assertEqual(self_ord.status_code, 201)
        self.assertEqual(self_ord.json()["affiliate_commission_amount"], 0.0)

        # 5. Valid Referred -> Order Created -> Delivered -> Collected -> Commission Approved -> Paid
        ord_r = self.client.post(
            "/api/marketplace/orders",
            json={
                "seller_org_id": p["org_id"],
                "title": "Referred valid order",
                "affiliate_code": code,
                "items": [{"item_name": p["name"], "quantity": 100, "unit_price": 300}],
            },
            headers=self._h(buyer_tok),
        )
        oid = ord_r.json()["id"]
        self.assertEqual(ord_r.json()["affiliate_commission_amount"], 900.0)

        comm = next(
            c for c in self.client.get("/api/affiliate/admin/overview", headers=self._h(admin_tok)).json()["commissions"]
            if c["order_id"] == oid
        )
        # Blocked before collection
        self.assertEqual(
            self.client.put(f"/api/affiliate/admin/commissions/{comm['id']}", json={"status": "approved"}, headers=self._h(admin_tok)).status_code,
            400,
        )
        # Deliver & Collect
        self.assertEqual(
            self.client.post(f"/api/marketplace/orders/{oid}/deliver", json={"received_by_name": "العميل"}, headers=self._h(admin_tok)).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/api/marketplace/orders/{oid}/collect", json={"collected_amount": 30000, "mark_completed": True}, headers=self._h(admin_tok)).status_code,
            200,
        )
        # Approve -> Paid
        self.assertEqual(
            self.client.put(f"/api/affiliate/admin/commissions/{comm['id']}", json={"status": "approved"}, headers=self._h(admin_tok)).status_code,
            200,
        )
        self.assertEqual(
            self.client.put(f"/api/affiliate/admin/commissions/{comm['id']}", json={"status": "paid"}, headers=self._h(admin_tok)).status_code,
            200,
        )
        me = self.client.get("/api/affiliate/me", headers=self._h(aff_tok)).json()
        self.assertEqual(me["totals"]["paid_total"], 900.0)
