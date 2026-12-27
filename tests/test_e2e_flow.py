import os
import tempfile
import unittest
from fastapi.testclient import TestClient

# Use isolated temp DB for tests
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["TEXLINK_DB_PATH"] = _tmp.name
os.environ["TEXLINK_AUTO_SEED"] = "true"
os.environ["TEXLINK_DEMO_PASSWORD"] = "TestOnlyPass!2026"

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


class TestEndToEndCommercialFlow(unittest.TestCase):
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

    def _auth_header(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_full_b2b_commercial_lifecycle(self):
        # 1. New user signs up and registers a Buyer organization
        r = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "طارق المنسي",
                "email": "tarek.buyer@example.com",
                "phone": "01099887766",
                "password": "StrongPassword123!",
                "org_name": "شركة المنسي للتجارة",
                "org_type": "buyer",
                "governorate": "القاهرة",
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        buyer_token = r.json()["access_token"]
        buyer_org_id = r.json()["active_org_id"]
        ver_token = r.json()["verification_token"]

        # Verify email
        rv = self.client.post(f"/api/auth/verify-email?token={ver_token}")
        self.assertEqual(rv.status_code, 200)

        # 2. Admin logs in and verifies the new Buyer organization
        ra = self.client.post("/api/auth/login", json={"email": "admin@texlink.eg", "password": "TestOnlyPass!2026"})
        self.assertEqual(ra.status_code, 200)
        admin_token = ra.json()["access_token"]

        r_ver_org = self.client.put(
            f"/api/admin/organizations/{buyer_org_id}/verify",
            json={"verification_status": "verified"},
            headers=self._auth_header(admin_token),
        )
        self.assertEqual(r_ver_org.status_code, 200)

        # 3. Buyer creates a Purchase Request & publishes as RFQ
        r_pr = self.client.post(
            "/api/procurement/purchase-requests",
            json={
                "title": "توريد 1000 كجم ميلتون قطن 340 جم",
                "category": "أقمشة شتوية",
                "specifications": "ميلتون قطن 80/20 عرض 180 سم أسود",
                "quantity": 1000,
                "unit": "كجم",
                "target_unit_price": 260,
                "governorate": "القاهرة",
                "publish_as_rfq": True,
                "deadline_date": "2026-12-31",
            },
            headers=self._auth_header(buyer_token),
        )
        self.assertEqual(r_pr.status_code, 201, r_pr.text)
        rfq_id = r_pr.json()["rfq_id"]
        self.assertIsNotNone(rfq_id)

        # 4. Two suppliers submit quotations
        rs1 = self.client.post("/api/auth/login", json={"email": "supplier@texlink.eg", "password": "TestOnlyPass!2026"})
        sup1_token = rs1.json()["access_token"]

        rq1 = self.client.post(
            f"/api/procurement/rfqs/{rfq_id}/quotations",
            json={"unit_price": 255.0, "moq": 500, "lead_time_days": 6, "payment_terms": "50% مقدم و50% عند التسليم"},
            headers=self._auth_header(sup1_token),
        )
        self.assertEqual(rq1.status_code, 201, rq1.text)
        quote1_id = rq1.json()["id"]

        # Second supplier signs up & quotes higher price
        rs2 = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "مورد المحلة",
                "email": "sup2@example.com",
                "password": "StrongPassword123!",
                "org_name": "شركة المحلة للأقمشة",
                "org_type": "supplier",
                "governorate": "الغربية",
            },
        )
        sup2_token = rs2.json()["access_token"]
        rq2 = self.client.post(
            f"/api/procurement/rfqs/{rfq_id}/quotations",
            json={"unit_price": 270.0, "moq": 300, "lead_time_days": 4, "payment_terms": "نقدي عند الاستلام"},
            headers=self._auth_header(sup2_token),
        )
        self.assertEqual(rq2.status_code, 201, rq2.text)

        # 5. Buyer compares quotations
        rcmp = self.client.get(f"/api/procurement/rfqs/{rfq_id}/compare", headers=self._auth_header(buyer_token))
        self.assertEqual(rcmp.status_code, 200)
        comp = rcmp.json()["comparison"]
        self.assertEqual(len(comp), 2)
        self.assertTrue(comp[0]["is_lowest_price"])
        self.assertEqual(comp[0]["id"], quote1_id)

        # 6. Buyer awards winning quote -> creates Order + Financial Record
        raw = self.client.post(f"/api/procurement/rfqs/{rfq_id}/award/{quote1_id}", headers=self._auth_header(buyer_token))
        self.assertEqual(raw.status_code, 200, raw.text)
        order_id = raw.json()["order_id"]

        # 7. Order is moved to in_production and assigned to Carrier
        r_upd = self.client.post(
            f"/api/orders/{order_id}/status",
            json={"status": "in_production", "note": "جاري تجهيز الأثواب بالمخزن"},
            headers=self._auth_header(sup1_token),
        )
        self.assertEqual(r_upd.status_code, 200)

        carriers = self.client.get("/api/public/directory?org_type=carrier").json()
        carrier_org_id = carriers[0]["id"]

        r_ship = self.client.post(
            f"/api/orders/{order_id}/shipment",
            json={"carrier_org_id": carrier_org_id, "driver_name": "أحمد سالم", "driver_phone": "01001234567"},
            headers=self._auth_header(sup1_token),
        )
        self.assertEqual(r_ship.status_code, 200, r_ship.text)

        # 8. Carrier marks shipment delivered
        rcar = self.client.post("/api/auth/login", json={"email": "carrier@texlink.eg", "password": "TestOnlyPass!2026"})
        car_token = rcar.json()["access_token"]
        r_deliv = self.client.put(
            f"/api/orders/{order_id}/shipment",
            json={"status": "delivered", "delivery_notes": "تم التسليم لمخزن المشتري"},
            headers=self._auth_header(car_token),
        )
        self.assertEqual(r_deliv.status_code, 200)

        # 9. Buyer confirms delivery & submits 5-star review
        r_conf = self.client.post(f"/api/orders/{order_id}/confirm-delivery", headers=self._auth_header(buyer_token))
        self.assertEqual(r_conf.status_code, 200)
        self.assertEqual(r_conf.json()["status"], "completed")

        r_rev = self.client.post(
            f"/api/orders/{order_id}/reviews",
            json={"rating": 5, "quality_rating": 5, "timeliness_rating": 5, "comment": "خامة ممتازة والتزام تام بالمواعيد"},
            headers=self._auth_header(buyer_token),
        )
        self.assertEqual(r_rev.status_code, 201)

        # 10. Verify Order Timeline, Finance Record & Admin Analytics
        r_det = self.client.get(f"/api/orders/{order_id}", headers=self._auth_header(buyer_token))
        self.assertEqual(r_det.status_code, 200)
        self.assertEqual(r_det.json()["order"]["status"], "completed")
        self.assertGreaterEqual(len(r_det.json()["events"]), 4)
        self.assertEqual(r_det.json()["financial_record"]["gross_amount"], 255000.0)
        self.assertEqual(r_det.json()["financial_record"]["platform_fee_amount"], 6375.0)

        r_an = self.client.get("/api/admin/analytics", headers=self._auth_header(admin_token))
        self.assertEqual(r_an.status_code, 200)
        self.assertGreaterEqual(r_an.json()["gmv"], 255000.0)
        self.assertGreaterEqual(r_an.json()["orders_completed"], 1)


if __name__ == "__main__":
    unittest.main()
