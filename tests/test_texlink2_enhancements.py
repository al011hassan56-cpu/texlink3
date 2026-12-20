"""TEXLINK 2.0 Enhancements Tests (/api/v2/*)."""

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


class TestTexlink2Enhancements(unittest.TestCase):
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

    def test_01_arabic_synonym_search_saved_recent_compare_related_featured(self):
        buyer_tok = self._login("buyer@texlink.eg")

        # Arabic synonym search: searching "هودي" finds milton/hoodie-related descriptions
        rs = self.client.get("/api/v2/marketplace/search?q=فليس")
        self.assertEqual(rs.status_code, 200, rs.text)
        self.assertIn("ميلتون", rs.json()["expanded_terms"])
        self.assertGreaterEqual(len(rs.json()["items"]), 1)

        prods = self.client.get("/api/marketplace/products").json()
        p1, p2 = prods[0], prods[1]

        # Save product & business + recently viewed
        self.assertEqual(self.client.post(f"/api/v2/marketplace/saved-products/{p1['id']}", headers=self._h(buyer_tok)).status_code, 200)
        self.assertEqual(len(self.client.get("/api/v2/marketplace/saved-products", headers=self._h(buyer_tok)).json()), 1)
        self.assertEqual(self.client.post(f"/api/v2/marketplace/saved-businesses/{p1['org_id']}", headers=self._h(buyer_tok)).status_code, 200)
        self.assertEqual(len(self.client.get("/api/v2/marketplace/saved-businesses", headers=self._h(buyer_tok)).json()), 1)
        self.assertEqual(self.client.post(f"/api/v2/marketplace/recently-viewed/{p1['id']}", headers=self._h(buyer_tok)).status_code, 200)
        self.assertEqual(len(self.client.get("/api/v2/marketplace/recently-viewed", headers=self._h(buyer_tok)).json()), 1)

        # Product & supplier comparison + related + featured
        cmp_p = self.client.get(f"/api/v2/marketplace/compare-products?ids={p1['id']},{p2['id']}")
        self.assertEqual(len(cmp_p.json()["items"]), 2)
        cmp_s = self.client.get(f"/api/v2/marketplace/compare-suppliers?ids={p1['org_id']}")
        self.assertEqual(len(cmp_s.json()["suppliers"]), 1)
        self.assertEqual(self.client.get(f"/api/v2/marketplace/products/{p1['id']}/related").status_code, 200)
        feat = self.client.get("/api/v2/marketplace/featured").json()
        self.assertGreaterEqual(len(feat["featured_suppliers"]), 1)
        self.assertGreaterEqual(len(feat["featured_factories"]), 1)

    def test_02_wholesale_price_tiers_and_quotation_negotiation(self):
        buyer_tok = self._login("buyer@texlink.eg")
        sup_tok = self._login("supplier@texlink.eg")

        prods = self.client.get("/api/marketplace/products").json()
        p = next(x for x in prods if x["sku"] == "TX-004")

        # Add wholesale tiers
        self.assertEqual(
            self.client.post(f"/api/v2/wholesale/products/{p['id']}/tiers", json={"min_qty": 100, "max_qty": 499, "unit_price": 250}, headers=self._h(sup_tok)).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(f"/api/v2/wholesale/products/{p['id']}/tiers", json={"min_qty": 500, "unit_price": 230}, headers=self._h(sup_tok)).status_code,
            201,
        )
        self.assertEqual(self.client.get(f"/api/v2/wholesale/products/{p['id']}/price-for-qty?qty=250").json()["unit_price"], 250.0)
        self.assertEqual(self.client.get(f"/api/v2/wholesale/products/{p['id']}/price-for-qty?qty=600").json()["unit_price"], 230.0)

        # Negotiation on RFQ quotation
        rfqs = self.client.get("/api/procurement/rfqs", headers=self._h(buyer_tok)).json()
        rfq_id = rfqs[0]["id"]
        q = self.client.post(
            f"/api/procurement/rfqs/{rfq_id}/quotations",
            json={"unit_price": 265, "moq": 50, "lead_time_days": 7},
            headers=self._h(sup_tok),
        ).json()
        qid = q["id"]

        neg = self.client.post(
            f"/api/v2/wholesale/quotations/{qid}/negotiate",
            json={"proposed_unit_price": 248, "proposed_lead_time_days": 6, "message": "خصم للكمية"},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(neg.status_code, 201)
        nid = neg.json()["id"]

        # Sender cannot accept own counter-offer
        self.assertEqual(
            self.client.put(f"/api/v2/wholesale/negotiations/{nid}/respond", json={"status": "accepted"}, headers=self._h(buyer_tok)).status_code,
            400,
        )
        # Supplier accepts -> quotation unit_price updated to 248!
        self.assertEqual(
            self.client.put(f"/api/v2/wholesale/negotiations/{nid}/respond", json={"status": "accepted"}, headers=self._h(sup_tok)).status_code,
            200,
        )
        det = self.client.get(f"/api/procurement/rfqs/{rfq_id}", headers=self._h(buyer_tok)).json()
        self.assertEqual(next(x for x in det["quotations"] if x["id"] == qid)["unit_price"], 248.0)

    def test_03_verification_messaging_whatsapp_and_monetization(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")
        fac_tok = self._login("factory@texlink.eg")

        # 1. Verification request workflow
        vr = self.client.post("/api/v2/verification/requests", json={"document_ids": [], "notes": "سجل تجاري"}, headers=self._h(buyer_tok))
        self.assertEqual(vr.status_code, 201)
        vid = vr.json()["id"]
        self.assertEqual(self.client.get("/api/v2/verification/admin/requests", headers=self._h(buyer_tok)).status_code, 403)
        self.assertEqual(
            self.client.put(f"/api/v2/verification/admin/requests/{vid}/review", json={"decision": "approved", "review_notes": "معتمد"}, headers=self._h(admin_tok)).status_code,
            200,
        )

        # 2. Order messaging RLS & unread count
        prods = self.client.get("/api/marketplace/products").json()
        ord_r = self.client.post(
            "/api/marketplace/orders",
            json={"seller_org_id": prods[0]["org_id"], "title": "MSG Test", "items": [{"item_name": "Test Item", "quantity": 10, "unit_price": 100}]},
            headers=self._h(buyer_tok),
        ).json()
        oid = ord_r["id"]
        sup_tok = self._login("supplier@texlink.eg")

        self.assertEqual(self.client.post(f"/api/v2/communication/orders/{oid}/messages", json={"message": "موعد الشحن؟"}, headers=self._h(buyer_tok)).status_code, 201)
        # Unrelated factory blocked (403)
        self.assertEqual(self.client.get(f"/api/v2/communication/orders/{oid}/messages", headers=self._h(fac_tok)).status_code, 403)
        self.assertGreaterEqual(self.client.get("/api/v2/communication/unread-count", headers=self._h(sup_tok)).json()["unread_messages"], 1)
        msgs = self.client.get(f"/api/v2/communication/orders/{oid}/messages", headers=self._h(sup_tok)).json()
        self.assertEqual(len(msgs), 1)
        self.assertEqual(self.client.get("/api/v2/communication/unread-count", headers=self._h(sup_tok)).json()["unread_messages"], 0)

        # Preferences & honest WhatsApp status (inactive!)
        self.assertEqual(self.client.put("/api/v2/communication/preferences", json={"email_enabled": True, "whatsapp_enabled": False}, headers=self._h(buyer_tok)).status_code, 200)
        wa = self.client.get("/api/v2/communication/whatsapp/status").json()
        self.assertFalse(wa["enabled"])
        self.assertFalse(wa["configured"])

        # 3. Monetization foundation (billing disabled by default!)
        plans = self.client.get("/api/v2/monetization/plans").json()
        self.assertFalse(plans["billing_active"])
        self.assertEqual(len(plans["plans"]), 3)
        buyer_org = self.client.get("/api/auth/me", headers=self._h(buyer_tok)).json()["active_org_id"]
        self.assertEqual(
            self.client.put(f"/api/v2/monetization/admin/subscriptions/{buyer_org}", json={"plan_code": "business", "status": "trial"}, headers=self._h(admin_tok)).status_code,
            200,
        )
        sub = self.client.get("/api/v2/monetization/subscription/mine", headers=self._h(buyer_tok)).json()
        self.assertEqual(sub["subscription"]["plan_code"], "business")
        self.assertFalse(sub["billing_active"])

    def test_04_manufacturing_cmt_fob_specs_persisted(self):
        buyer_tok = self._login("buyer@texlink.eg")
        res = self.client.post(
            "/api/manufacturing/requests",
            json={
                "title": "تشغيل هوديز CMT",
                "garment_type": "هودي",
                "fabric_spec": "ميلتون قطن 360 GSM من العميل",
                "quantity": 250,
                "service_mode": "CMT",
                "colors_spec": "أسود، رمادي",
                "sizes_spec": "M, L, XL",
                "target_delivery_date": "2027-02-01",
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(res.status_code, 201, res.text)
        req_id = res.json()["id"]
        det = self.client.get(f"/api/manufacturing/requests/{req_id}/details", headers=self._h(buyer_tok))
        self.assertEqual(det.status_code, 200)
        mr = det.json()["request"]
        self.assertEqual(mr["service_mode"], "CMT")
        self.assertEqual(mr["colors_spec"], "أسود، رمادي")
        self.assertEqual(mr["sizes_spec"], "M, L, XL")
        self.assertEqual(mr["target_delivery_date"], "2027-02-01")

    def test_05_quotation_expiry_enforced_on_award(self):
        buyer_tok = self._login("buyer@texlink.eg")
        sup_tok = self._login("supplier@texlink.eg")
        rfq_r = self.client.post(
            "/api/procurement/rfqs",
            json={
                "title": "Expiry Guard RFQ",
                "category": "fabrics",
                "specifications": "قطن 100% عالي الجودة",
                "quantity": 50,
                "deadline_date": "2027-03-01",
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rfq_r.status_code, 201, rfq_r.text)
        rfq_id = rfq_r.json()["id"]
        q_r = self.client.post(
            f"/api/procurement/rfqs/{rfq_id}/quotations",
            json={"unit_price": 120, "lead_time_days": 7, "expires_at": "2020-01-01"},
            headers=self._h(sup_tok),
        )
        self.assertEqual(q_r.status_code, 201, q_r.text)
        qid = q_r.json()["id"]
        award_r = self.client.post(f"/api/procurement/rfqs/{rfq_id}/award/{qid}", headers=self._h(buyer_tok))
        self.assertEqual(award_r.status_code, 400, award_r.text)
