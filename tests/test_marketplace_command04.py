"""COMMAND 04 — Full Business Network & Marketplace End-to-End Tests."""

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


class TestMarketplaceCommand04(unittest.TestCase):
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

    def test_01_company_registration_verification_and_service_listing(self):
        admin_tok = self._login("admin@texlink.eg")
        brand_tok = self._login("brand@texlink.eg")

        rc = self.client.post(
            "/api/orgs",
            json={
                "name": "مصنع الأمل الجديد",
                "org_type": "factory",
                "governorate": "الإسكندرية",
                "specialties": "جينز وبناطيل كارجو",
                "description": "مصنع متخصص في التصدير",
            },
            headers=self._h(brand_tok),
        )
        self.assertEqual(rc.status_code, 201, rc.text)
        org_id = rc.json()["id"]

        # Verify company as admin
        rv = self.client.put(
            f"/api/admin/organizations/{org_id}/verify",
            json={"verification_status": "verified"},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rv.status_code, 200, rv.text)

        # Add service
        rs = self.client.post(
            "/api/network/services",
            json={"service_name": "غسيل وتجهيز جينز", "service_type": "dyeing", "governorate": "الإسكندرية", "turnaround_days": 4},
            headers=self._h(brand_tok),
        )
        self.assertEqual(rs.status_code, 201, rs.text)

        # Profile reflects verification & service
        prof = self.client.get(f"/api/network/companies/{org_id}").json()
        self.assertEqual(prof["company"]["verification_status"], "verified")
        self.assertGreaterEqual(len(prof["services"]), 1)

    def test_02_cart_moq_validation_checkout_and_full_9_stage_workflow(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")
        sup_tok = self._login("supplier@texlink.eg")

        prods = self.client.get("/api/marketplace/products").json()
        p = prods[0]

        # Product details endpoint
        det = self.client.get(f"/api/marketplace/products/{p['id']}")
        self.assertEqual(det.status_code, 200, det.text)
        self.assertEqual(det.json()["sku"], p["sku"])

        # Add below MOQ -> warning shown and checkout blocked!
        r_low = self.client.post(
            "/api/marketplace/cart/items",
            json={"catalog_item_id": p["id"], "quantity": 1},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(r_low.status_code, 201)
        self.assertFalse(r_low.json()["meets_moq"])

        chk_fail = self.client.post(
            "/api/marketplace/cart/checkout",
            json={"delivery_governorate": "القاهرة"},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(chk_fail.status_code, 400)

        # Update to valid MOQ -> checkout creates real persisted order & empties cart
        r_ok = self.client.post(
            "/api/marketplace/cart/items",
            json={"catalog_item_id": p["id"], "quantity": float(p["moq"])},
            headers=self._h(buyer_tok),
        )
        self.assertTrue(r_ok.json()["meets_moq"])

        chk_ok = self.client.post(
            "/api/marketplace/cart/checkout",
            json={"delivery_governorate": "الجيزة", "idempotency_key": "cart-c04-1"},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(chk_ok.status_code, 201, chk_ok.text)
        order_id = chk_ok.json()["orders"][0]["id"]

        # Cart is now empty
        self.assertEqual(self.client.get("/api/marketplace/cart", headers=self._h(buyer_tok)).json()["count"], 0)

        # Full 9-stage commercial order workflow
        for st in ("under_review", "quotation", "approved", "processing", "shipped"):
            rs = self.client.put(
                f"/api/marketplace/orders/{order_id}/stage",
                json={"commercial_stage": st, "note": f"stage {st}"},
                headers=self._h(sup_tok),
            )
            self.assertEqual(rs.status_code, 200, rs.text)

        # Record Delivery
        rd = self.client.post(
            f"/api/marketplace/orders/{order_id}/deliver",
            json={"received_by_name": "محمد علي", "delivery_record_notes": "استلام مطابق للمواصفات"},
            headers=self._h(sup_tok),
        )
        self.assertEqual(rd.status_code, 200, rd.text)
        self.assertEqual(rd.json()["commercial_stage"], "delivered")

        # Record Collection -> Collected -> Completed
        order_total = chk_ok.json()["orders"][0]["total_amount"]
        rc = self.client.post(
            f"/api/marketplace/orders/{order_id}/collect",
            json={"collected_amount": order_total, "mark_completed": True},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rc.status_code, 200, rc.text)
        self.assertEqual(rc.json()["commercial_stage"], "completed")
        self.assertEqual(rc.json()["payment_status"], "collected")

    def test_03_cancellation_and_rejection_with_mandatory_reasons(self):
        buyer_tok = self._login("buyer@texlink.eg")
        sup_tok = self._login("supplier@texlink.eg")
        fac_tok = self._login("factory@texlink.eg")
        prods = self.client.get("/api/marketplace/products").json()
        p = prods[0]

        # Order 1: Cancel workflow
        o1 = self.client.post(
            "/api/marketplace/orders",
            json={
                "seller_org_id": p["org_id"],
                "title": "طلب للإلغاء",
                "items": [{"catalog_item_id": p["id"], "item_name": p["name"], "quantity": 50, "unit_price": 200}],
            },
            headers=self._h(buyer_tok),
        ).json()["id"]

        # Unrelated org cannot cancel
        self.assertEqual(
            self.client.post(f"/api/marketplace/orders/{o1}/cancel", json={"reason": "اختبار صلاحية"}, headers=self._h(fac_tok)).status_code,
            403,
        )
        # Missing/short reason rejected
        self.assertEqual(
            self.client.post(f"/api/marketplace/orders/{o1}/cancel", json={"reason": "no"}, headers=self._h(buyer_tok)).status_code,
            422,
        )
        # Valid cancel
        rc = self.client.post(
            f"/api/marketplace/orders/{o1}/cancel",
            json={"reason": "تم تأجيل خطة الإنتاج للشهر القادم"},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rc.status_code, 200, rc.text)
        self.assertEqual(rc.json()["commercial_stage"], "cancelled")

        # Order 2: Reject workflow
        o2 = self.client.post(
            "/api/marketplace/orders",
            json={
                "seller_org_id": p["org_id"],
                "title": "طلب للرفض",
                "items": [{"catalog_item_id": p["id"], "item_name": p["name"], "quantity": 50, "unit_price": 200}],
            },
            headers=self._h(buyer_tok),
        ).json()["id"]

        # Buyer cannot reject supplier's order
        self.assertEqual(
            self.client.post(f"/api/marketplace/orders/{o2}/reject", json={"reason": "سبب غير مصرح"}, headers=self._h(buyer_tok)).status_code,
            403,
        )
        # Supplier rejects with documented reason
        rr = self.client.post(
            f"/api/marketplace/orders/{o2}/reject",
            json={"reason": "نفاد الكمية المطلوبة من هذا اللون حالياً"},
            headers=self._h(sup_tok),
        )
        self.assertEqual(rr.status_code, 200, rr.text)
        self.assertEqual(rr.json()["commercial_stage"], "rejected")
        self.assertEqual(
            self.client.get(f"/api/orders/{o2}", headers=self._h(buyer_tok)).json()["order"]["reject_reason"],
            "نفاد الكمية المطلوبة من هذا اللون حالياً",
        )

    def test_04_product_archive_soft_delete(self):
        sup_tok = self._login("supplier@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        new_p = self.client.post(
            "/api/orgs/catalog",
            json={"sku": "TMP-ARCH-1", "name": "خامة مؤقتة للأرشفة", "category": "أقمشة صيفية", "moq": 10, "reference_price": 150},
            headers=self._h(sup_tok),
        )
        self.assertEqual(new_p.status_code, 201, new_p.text)
        pid = new_p.json()["id"]

        # Buyer cannot archive supplier's product
        self.assertEqual(self.client.delete(f"/api/marketplace/products/{pid}", headers=self._h(buyer_tok)).status_code, 403)

        # Supplier archives cleanly
        self.assertEqual(self.client.delete(f"/api/marketplace/products/{pid}", headers=self._h(sup_tok)).status_code, 200)
        # Archived product disappears from public marketplace
        self.assertEqual(self.client.get(f"/api/marketplace/products/{pid}").status_code, 404)
