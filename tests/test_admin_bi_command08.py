"""COMMAND 08 — Admin Dashboard & Business Intelligence Tests."""

import os
import sqlite3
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


class TestAdminBICommand08(unittest.TestCase):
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

    def test_01_bi_endpoints_require_admin(self):
        buyer_tok = self._login("buyer@texlink.eg")
        self.assertEqual(self.client.get("/api/admin/bi/report", headers=self._h(buyer_tok)).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/bi/transactions", headers=self._h(buyer_tok)).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/bi/export?report_type=orders", headers=self._h(buyer_tok)).status_code, 403)

    def test_02_financial_definitions_date_filter_and_csv_export(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        prods = self.client.get("/api/marketplace/products").json()
        p = prods[0]

        # Create order worth 10,000 EGP (platform fee 2.5% = 250 EGP), NOT yet collected!
        ord1 = self.client.post(
            "/api/marketplace/orders",
            json={
                "seller_org_id": p["org_id"],
                "title": "=HYPERLINK(\"http://evil\")",  # CSV formula injection test!
                "estimated_cost": 8000,
                "items": [{"item_name": p["name"], "quantity": 100, "unit_price": 100}],
            },
            headers=self._h(buyer_tok),
        ).json()
        oid = ord1["id"]

        # Create financing request (requested 50,000 EGP, NOT yet funded!)
        self.client.post(
            "/api/financing/requests",
            json={
                "buyer_name": "مشتري",
                "supplier_name": "مورد",
                "product_details": "طلب تمويل لاختبار الفصل المالي",
                "quantity": 100,
                "total_order_cost": 60000,
                "expected_revenue": 80000,
                "requested_amount": 50000,
                "submit_immediately": True,
                "disclaimer_accepted": True,
            },
            headers=self._h(buyer_tok),
        )

        # Before collection & funding:
        r1 = self.client.get("/api/admin/bi/report", headers=self._h(admin_tok))
        self.assertEqual(r1.status_code, 200, r1.text)
        m1 = r1.json()["metrics"]
        # GMV != Revenue
        self.assertEqual(m1["gmv"], 10000.0)
        self.assertEqual(m1["booked_platform_fees"], 250.0)
        self.assertEqual(m1["actual_platform_revenue"], 0.0)
        # Requested funding != Funded capital
        self.assertEqual(m1["requested_funding_amount"], 50000.0)
        self.assertEqual(m1["funded_capital"], 0.0)
        # Projected profit != Recorded profit
        self.assertGreater(m1["projected_profit"], 0.0)
        self.assertNotEqual(m1["projected_profit"], m1["recorded_profit"])

        # Now collect order -> actual_platform_revenue becomes 250.0!
        self.client.post(
            f"/api/marketplace/orders/{oid}/collect",
            json={"collected_amount": 10000, "mark_completed": True},
            headers=self._h(admin_tok),
        )
        m2 = self.client.get("/api/admin/bi/report", headers=self._h(admin_tok)).json()["metrics"]
        self.assertEqual(m2["actual_platform_revenue"], 250.0)
        self.assertEqual(m2["completed_orders"], 1)

        # Date filter in far future returns 0 orders
        m_future = self.client.get("/api/admin/bi/report?date_from=2099-01-01", headers=self._h(admin_tok)).json()["metrics"]
        self.assertEqual(m_future["total_orders"], 0)
        self.assertEqual(m_future["gmv"], 0.0)

        # CSV export includes UTF-8 BOM and neutralizes formula injection!
        exp = self.client.get("/api/admin/bi/export?report_type=orders", headers=self._h(admin_tok))
        self.assertEqual(exp.status_code, 200)
        self.assertIn("text/csv", exp.headers.get("content-type", ""))
        csv_text = exp.content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", csv_text)

        # Detailed transactions search
        txs = self.client.get(f"/api/admin/bi/transactions?q={ord1['order_number']}", headers=self._h(admin_tok))
        self.assertEqual(txs.status_code, 200)
        self.assertEqual(txs.json()["total"], 1)
