"""COMMAND 05 — Order Financing Engine State Machine & Security Tests."""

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


class TestFinancingCommand05(unittest.TestCase):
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

    def test_01_full_9_stage_financing_transitions_and_guards(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")
        sup_tok = self._login("supplier@texlink.eg")
        fin_tok = self._login("carrier@texlink.eg")
        other_tok = self._login("factory@texlink.eg")

        # Create real commercial order first
        prods = self.client.get("/api/marketplace/products").json()
        p = prods[0]
        order = self.client.post(
            "/api/marketplace/orders",
            json={
                "seller_org_id": p["org_id"],
                "title": "أمر شراء مؤهل للتمويل",
                "items": [{"catalog_item_id": p["id"], "item_name": p["name"], "quantity": 400, "unit_price": 250}],
            },
            headers=self._h(buyer_tok),
        ).json()
        order_id = order["id"]

        # Create DRAFT financing request directly FROM order (server computes total_order_cost = 100,000)
        rfr = self.client.post(
            f"/api/financing/requests/from-order/{order_id}",
            json={
                "additional_expenses": 10000,
                "expected_revenue": 145000,
                "requested_amount": 80000,
                "submit_immediately": False,
                "disclaimer_accepted": True,
                "idempotency_key": "c05-from-order-1",
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rfr.status_code, 201, rfr.text)
        fr_id = rfr.json()["id"]
        self.assertEqual(rfr.json()["status"], "draft")
        self.assertEqual(rfr.json()["total_order_cost"], 100000.0)
        self.assertTrue(rfr.json()["buyer_verified"])
        self.assertTrue(rfr.json()["supplier_verified"])

        # Illegal skip: draft -> approved rejected (400)
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "approved"}, headers=self._h(admin_tok)).status_code,
            400,
        )

        # 1. draft -> submitted (requester allowed)
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "submitted"}, headers=self._h(buyer_tok)).status_code,
            200,
        )
        # Non-admin cannot move submitted -> under_review
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "under_review"}, headers=self._h(buyer_tok)).status_code,
            403,
        )

        # 2. submitted -> under_review
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "under_review"}, headers=self._h(admin_tok)).status_code,
            200,
        )

        # Illegal skip: under_review -> funded rejected (400)
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "funded"}, headers=self._h(admin_tok)).status_code,
            400,
        )

        # 3. under_review -> approved
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "approved"}, headers=self._h(admin_tok)).status_code,
            200,
        )

        # Register financier (unverified initially)
        fin_prof = self.client.put(
            "/api/financing/financiers/me",
            json={"display_name": "شريك تمويل تجريبي", "financier_type": "fund", "ticket_min": 50000, "ticket_max": 200000},
            headers=self._h(fin_tok),
        ).json()
        fin_id = fin_prof["id"]

        # Unrelated financier browsing opportunity cannot view private history/transactions
        self.assertEqual(
            self.client.get(f"/api/financing/requests/{fr_id}/history", headers=self._h(fin_tok)).status_code,
            403,
        )
        # Unrelated org blocked entirely
        self.assertEqual(
            self.client.get(f"/api/financing/requests/{fr_id}", headers=self._h(other_tok)).status_code,
            403,
        )

        # Financier expresses interest
        ri = self.client.post(
            f"/api/financing/requests/{fr_id}/interest",
            json={"proposed_amount": 80000, "proposed_terms": "مشاركة أرباح 50/50"},
            headers=self._h(fin_tok),
        )
        self.assertEqual(ri.status_code, 201, ri.text)
        int_id = ri.json()["id"]

        # Accepting unverified financier MUST fail (400)
        self.assertEqual(
            self.client.post(f"/api/financing/interests/{int_id}/accept", headers=self._h(admin_tok)).status_code,
            400,
        )

        # Admin verifies financier -> accepts interest -> funded (4)
        self.assertEqual(
            self.client.put(f"/api/financing/financiers/{fin_id}/verify?status=verified", headers=self._h(admin_tok)).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/api/financing/interests/{int_id}/accept", headers=self._h(admin_tok)).status_code,
            200,
        )

        # Duplicate funding blocked (409)!
        self.assertEqual(
            self.client.post(f"/api/financing/interests/{int_id}/accept", headers=self._h(admin_tok)).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                f"/api/financing/requests/{fr_id}/transactions",
                json={"tx_type": "funding_recorded", "amount": 80000, "reference_note": "محاولة مكررة"},
                headers=self._h(admin_tok),
            ).status_code,
            409,
        )

        # 5. funded -> in_execution
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "in_execution"}, headers=self._h(admin_tok)).status_code,
            200,
        )
        # 6. in_execution -> delivered
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "delivered"}, headers=self._h(admin_tok)).status_code,
            200,
        )
        # Cannot manually jump delivered -> settled without /settlement record!
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "settled"}, headers=self._h(admin_tok)).status_code,
            400,
        )

        # Record collection transaction
        self.assertEqual(
            self.client.post(
                f"/api/financing/requests/{fr_id}/transactions",
                json={"tx_type": "collection_recorded", "amount": 145000, "reference_note": "تحصيل كامل من المشتري"},
                headers=self._h(admin_tok),
            ).status_code,
            201,
        )

        # 7. Settlement -> settled (gross_profit = 145000 - 110000 = 35000)
        stl = self.client.post(
            f"/api/financing/requests/{fr_id}/settlement",
            json={"collected_amount": 145000, "platform_fee_rate": 0.05, "financier_profit_share_pct": 50},
            headers=self._h(admin_tok),
        )
        self.assertEqual(stl.status_code, 201, stl.text)
        self.assertEqual(stl.json()["gross_profit"], 35000.0)

        # Duplicate settlement blocked (409)!
        self.assertEqual(
            self.client.post(
                f"/api/financing/requests/{fr_id}/settlement",
                json={"collected_amount": 145000},
                headers=self._h(admin_tok),
            ).status_code,
            409,
        )

        # 8. settled -> closed
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "closed"}, headers=self._h(admin_tok)).status_code,
            200,
        )

        # History now accessible to assigned financier, buyer, supplier, admin
        for tok in (admin_tok, buyer_tok, sup_tok, fin_tok):
            rh = self.client.get(f"/api/financing/requests/{fr_id}/history", headers=self._h(tok))
            self.assertEqual(rh.status_code, 200, rh.text)
            self.assertGreaterEqual(len(rh.json()["transactions"]), 2)
            self.assertGreaterEqual(len(rh.json()["audit_events"]), 5)

        # All 4 role dashboards separate projected vs actual!
        for tok, expected_role in ((admin_tok, "admin"), (buyer_tok, "buyer"), (sup_tok, "supplier"), (fin_tok, "financier")):
            rd = self.client.get("/api/financing/dashboard", headers=self._h(tok))
            self.assertEqual(rd.status_code, 200, rd.text)
            self.assertEqual(rd.json()["role_view"], expected_role)
            self.assertIn("projected", rd.json())
            self.assertIn("actual", rd.json())

        # Non-admin blocked from admin dashboard view
        self.assertEqual(
            self.client.get("/api/financing/dashboard?role_view=admin", headers=self._h(buyer_tok)).status_code,
            403,
        )

    def test_02_rejection_path(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        rfr = self.client.post(
            "/api/financing/requests",
            json={
                "buyer_name": "مشتري",
                "supplier_name": "مورد",
                "product_details": "طلب تمويل للمراجعة والرفض",
                "quantity": 100,
                "total_order_cost": 20000,
                "requested_amount": 15000,
                "submit_immediately": True,
                "disclaimer_accepted": True,
            },
            headers=self._h(buyer_tok),
        )
        fr_id = rfr.json()["id"]
        # submitted -> rejected allowed for admin
        rr = self.client.put(
            f"/api/financing/requests/{fr_id}/status",
            json={"status": "rejected", "admin_notes": "نقص مستندات"},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rr.status_code, 200)
        # rejected is terminal: cannot move to approved
        self.assertEqual(
            self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "approved"}, headers=self._h(admin_tok)).status_code,
            400,
        )
