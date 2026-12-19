import io
import os
import shutil
import tempfile
import unittest
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
_tmp_uploads = tempfile.mkdtemp(prefix="texlink_uploads_")
_tmp_backups = tempfile.mkdtemp(prefix="texlink_backups_")

os.environ["TEXLINK_DB_PATH"] = _tmp_db.name
os.environ["TEXLINK_UPLOAD_DIR"] = _tmp_uploads
os.environ["TEXLINK_BACKUP_DIR"] = _tmp_backups
os.environ["TEXLINK_AUTO_SEED"] = "true"
os.environ["TEXLINK_DEMO_PASSWORD"] = "TestOnlyPass!2026"

from app.main import app  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import init_db  # noqa: E402
from pathlib import Path


class TestMasterIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_up = settings.UPLOAD_DIR
        cls._orig_bk = settings.BACKUP_DIR
        settings.DB_PATH = _tmp_db.name
        settings.UPLOAD_DIR = Path(_tmp_uploads)
        settings.BACKUP_DIR = Path(_tmp_backups)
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
        settings.BACKUP_DIR = cls._orig_bk
        for p in (_tmp_db.name,):
            if os.path.exists(p):
                os.unlink(p)
        for d in (_tmp_uploads, _tmp_backups):
            shutil.rmtree(d, ignore_errors=True)

    def _login(self, email: str, password: str = "TestOnlyPass!2026") -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_01_signup_privilege_escalation_blocked(self):
        r = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Attacker",
                "email": "attacker@test.eg",
                "password": "Password@123",
                "account_type": "super_admin",
            },
        )
        self.assertEqual(r.status_code, 422)

    def test_02_business_network_and_collaboration(self):
        buyer_tok = self._login("buyer@texlink.eg")
        fac_tok = self._login("factory@texlink.eg")

        r = self.client.get("/api/network/companies?org_type=factory")
        self.assertEqual(r.status_code, 200)
        factories = r.json()
        self.assertGreaterEqual(len(factories), 1)
        fac_id = factories[0]["id"]

        rp = self.client.get(f"/api/network/companies/{fac_id}")
        self.assertEqual(rp.status_code, 200)
        self.assertIsNotNone(rp.json()["factory_profile"])

        # Send collaboration inquiry
        ri = self.client.post(
            f"/api/network/companies/{fac_id}/inquire",
            json={
                "sender_name": "مشتري تجريبي",
                "sender_email": "buyer@texlink.eg",
                "subject": "طلب تصنيع كولكشن",
                "inquiry_type": "cooperation",
                "message": "نرغب في تصنيع 1000 قطعة هودي خلال شهر",
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(ri.status_code, 201, ri.text)
        inq_id = ri.json()["id"]

        # Factory receives and accepts inquiry
        rl = self.client.get("/api/network/inquiries?direction=incoming", headers=self._h(fac_tok))
        self.assertEqual(rl.status_code, 200)
        self.assertTrue(any(x["id"] == inq_id for x in rl.json()))

        ra = self.client.put(
            f"/api/network/inquiries/{inq_id}",
            json={"status": "accepted", "reply_notes": "مرحباً بالتعاون"},
            headers=self._h(fac_tok),
        )
        self.assertEqual(ra.status_code, 200)

    def test_03_document_upload_security_and_rls(self):
        buyer_tok = self._login("buyer@texlink.eg")
        fac_tok = self._login("factory@texlink.eg")

        # Blocked extension
        rb = self.client.post(
            "/api/documents/upload",
            files={"file": ("evil.html", b"<script>alert(1)</script>", "text/html")},
            data={"entity_type": "general", "visibility": "private"},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rb.status_code, 400)

        # Valid private PDF upload
        ru = self.client.post(
            "/api/documents/upload",
            files={"file": ("spec.pdf", b"%PDF-1.4 sample content", "application/pdf")},
            data={"entity_type": "general", "visibility": "private"},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(ru.status_code, 201, ru.text)
        doc_id = ru.json()["id"]

        # Other org cannot download private doc
        rf = self.client.get(f"/api/documents/{doc_id}/download", headers=self._h(fac_tok))
        self.assertEqual(rf.status_code, 403)

        # Owner can download
        ro = self.client.get(f"/api/documents/{doc_id}/download", headers=self._h(buyer_tok))
        self.assertEqual(ro.status_code, 200)
        self.assertEqual(ro.content, b"%PDF-1.4 sample content")

    def test_04_marketplace_order_idempotency_and_affiliate_commission_policy(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")
        service_tok = self._login("service@texlink.eg")

        # Register affiliate
        raf = self.client.post(
            "/api/affiliate/register",
            json={"display_name": "مسوق النسيج", "channels": "واتساب", "payout_method_note": "بنك"},
            headers=self._h(service_tok),
        )
        self.assertEqual(raf.status_code, 201, raf.text)
        ref_code = raf.json()["referral_code"]

        # Track click
        rt = self.client.post(f"/api/affiliate/track/{ref_code}")
        self.assertEqual(rt.status_code, 200)

        # Fetch products
        prods = self.client.get("/api/marketplace/products").json()
        self.assertGreaterEqual(len(prods), 1)
        p = prods[0]

        order_payload = {
            "seller_org_id": p["org_id"],
            "title": "طلب شراء ميلتون بالعمولة",
            "category": p["category"],
            "delivery_governorate": "القاهرة",
            "affiliate_code": ref_code,
            "idempotency_key": "idem-ord-001",
            "items": [{
                "catalog_item_id": p["id"],
                "item_name": p["name"],
                "sku": p["sku"],
                "unit": p["unit"],
                "quantity": 100,
                "unit_price": 200.0,
            }],
        }
        ro1 = self.client.post("/api/marketplace/orders", json=order_payload, headers=self._h(buyer_tok))
        self.assertEqual(ro1.status_code, 201, ro1.text)
        order_id = ro1.json()["id"]
        self.assertEqual(ro1.json()["total_amount"], 20000.0)
        self.assertEqual(ro1.json()["affiliate_commission_amount"], 600.0)  # 3%

        # Duplicate prevented by idempotency_key
        ro2 = self.client.post("/api/marketplace/orders", json=order_payload, headers=self._h(buyer_tok))
        self.assertEqual(ro2.json().get("duplicate_prevented"), True)
        self.assertEqual(ro2.json()["id"], order_id)

        # Move commercial stage
        rs = self.client.put(
            f"/api/marketplace/orders/{order_id}/stage",
            json={"commercial_stage": "processing", "note": "بدء التجهيز"},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rs.status_code, 200)

        # STRICT POLICY: Admin cannot approve commission BEFORE full collection!
        aff_ov = self.client.get("/api/affiliate/admin/overview", headers=self._h(admin_tok)).json()
        comm = next(c for c in aff_ov["commissions"] if c["order_id"] == order_id)
        self.assertEqual(comm["status"], "pending_collection")
        rb = self.client.put(
            f"/api/affiliate/admin/commissions/{comm['id']}",
            json={"status": "approved"},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rb.status_code, 400)

        # Record full collection -> unlocks commission to eligible
        rc = self.client.post(
            f"/api/marketplace/orders/{order_id}/collect",
            json={"collected_amount": 20000.0, "mark_completed": True},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rc.status_code, 200, rc.text)
        self.assertEqual(rc.json()["payment_status"], "collected")

        # Now admin approves commission & affiliate requests payout
        ra = self.client.put(
            f"/api/affiliate/admin/commissions/{comm['id']}",
            json={"status": "approved"},
            headers=self._h(admin_tok),
        )
        self.assertEqual(ra.status_code, 200, ra.text)

        # Over-balance payout blocked
        rp_bad = self.client.post(
            "/api/affiliate/payouts",
            json={"amount": 9999.0, "method_note": "بنك"},
            headers=self._h(service_tok),
        )
        self.assertEqual(rp_bad.status_code, 400)

        rp_ok = self.client.post(
            "/api/affiliate/payouts",
            json={"amount": 600.0, "method_note": "تحويل بنكي", "idempotency_key": "pay-001"},
            headers=self._h(service_tok),
        )
        self.assertEqual(rp_ok.status_code, 201, rp_ok.text)

    def test_05_order_financing_lifecycle_and_settlement(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")
        carrier_tok = self._login("carrier@texlink.eg")

        # Register carrier user as financier
        rf = self.client.put(
            "/api/financing/financiers/me",
            json={"display_name": "شريك تمويل النيل", "financier_type": "company", "ticket_min": 50000, "ticket_max": 500000},
            headers=self._h(carrier_tok),
        )
        self.assertEqual(rf.status_code, 200, rf.text)
        fin_id = rf.json()["id"]

        rv = self.client.put(f"/api/financing/financiers/{fin_id}/verify?status=verified", headers=self._h(admin_tok))
        self.assertEqual(rv.status_code, 200)

        # Buyer creates financing request
        rfr = self.client.post(
            "/api/financing/requests",
            json={
                "buyer_name": "متاجر النور",
                "supplier_name": "مصنع الدلتا",
                "product_details": "تصنيع 500 هودي قطن ميلتون",
                "quantity": 500,
                "unit": "قطعة",
                "total_order_cost": 100000,
                "additional_expenses": 10000,
                "expected_revenue": 150000,
                "requested_amount": 80000,
                "submit_immediately": True,
                "disclaimer_accepted": True,
                "idempotency_key": "fnq-idem-01",
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rfr.status_code, 201, rfr.text)
        fr_id = rfr.json()["id"]
        # Profit margin = (150000 - 110000) / 110000 * 100 = 36.36%
        self.assertAlmostEqual(rfr.json()["expected_profit_margin_pct"], 36.36, places=2)

        # Financier sees opportunity & expresses interest
        ropp = self.client.get("/api/financing/opportunities", headers=self._h(carrier_tok))
        self.assertEqual(ropp.status_code, 200)
        self.assertTrue(any(o["id"] == fr_id for o in ropp.json()["opportunities"]))

        ri = self.client.post(
            f"/api/financing/requests/{fr_id}/interest",
            json={"proposed_amount": 80000, "proposed_terms": "مشاركة ربح 50/50"},
            headers=self._h(carrier_tok),
        )
        self.assertEqual(ri.status_code, 201, ri.text)
        int_id = ri.json()["id"]

        # Admin moves request through strict review -> approval before accepting financier
        self.assertEqual(self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "under_review"}, headers=self._h(admin_tok)).status_code, 200)
        self.assertEqual(self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "approved"}, headers=self._h(admin_tok)).status_code, 200)

        # Admin accepts interest -> status funded
        ra = self.client.post(f"/api/financing/interests/{int_id}/accept", headers=self._h(admin_tok))
        self.assertEqual(ra.status_code, 200, ra.text)

        # Admin moves funded -> in_execution -> delivered before settlement
        self.assertEqual(self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "in_execution"}, headers=self._h(admin_tok)).status_code, 200)
        self.assertEqual(self.client.put(f"/api/financing/requests/{fr_id}/status", json={"status": "delivered"}, headers=self._h(admin_tok)).status_code, 200)

        # Admin records settlement
        rst = self.client.post(
            f"/api/financing/requests/{fr_id}/settlement",
            json={"collected_amount": 150000, "platform_fee_rate": 0.05, "financier_profit_share_pct": 50},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rst.status_code, 201, rst.text)
        # gross_profit = 150000 - 110000 = 40000; fee = 2000; distributable = 38000; financier = 19000
        self.assertEqual(rst.json()["gross_profit"], 40000.0)
        self.assertEqual(rst.json()["platform_fee_amount"], 2000.0)
        self.assertEqual(rst.json()["financier_share_amount"], 19000.0)

    def test_06_digital_calculators_and_patterns_access_control(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        # Costing calculator: direct=260, extra=3000/300=10 -> unit_cost=270, margin=25% -> price=360
        rc = self.client.post(
            "/api/digital/calculators/costing",
            json={
                "fabric_cost_per_unit": 145,
                "accessories_cost_per_unit": 25,
                "labor_cost_per_unit": 55,
                "overhead_cost_per_unit": 20,
                "packaging_cost_per_unit": 15,
                "extra_expenses_total": 3000,
                "quantity": 300,
                "desired_margin_pct": 25,
                "save_log": True,
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rc.status_code, 200, rc.text)
        self.assertEqual(rc.json()["outputs"]["unit_cost"], 270.0)
        self.assertEqual(rc.json()["outputs"]["suggested_selling_price"], 360.0)
        self.assertIsNotNone(rc.json()["saved_log_id"])

        # Fabric calculator: 0.5 * 100 = 50, waste 10% = 5, required = 55, cost = 55 * 200 = 11000
        rf = self.client.post(
            "/api/digital/calculators/fabric",
            json={
                "product_type": "هودي",
                "consumption_per_piece": 0.5,
                "unit_type": "kg",
                "pieces_count": 100,
                "waste_pct": 10,
                "unit_price": 200,
                "save_log": True,
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rf.status_code, 200)
        self.assertEqual(rf.json()["outputs"]["required_quantity"], 55.0)
        self.assertEqual(rf.json()["outputs"]["material_cost_total"], 11000.0)

        # Paid Digital Pattern with real uploaded DXF/PDF file
        rp = self.client.post(
            "/api/digital/products",
            json={"title": "باترون هودي أساسي", "description": "باترون فعلي جاهز للقص", "price": 250.0},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rp.status_code, 201)
        pat_id = rp.json()["id"]

        up = self.client.post(
            "/api/documents/upload",
            files={"file": ("hoodie.pdf", b"%PDF-1.4 pattern", "application/pdf")},
            data={"entity_type": "pattern_file", "entity_id": str(pat_id), "visibility": "private"},
            headers=self._h(admin_tok),
        )
        doc_id = up.json()["id"]
        att = self.client.post(
            f"/api/digital/products/{pat_id}/files",
            json={"document_id": doc_id, "file_label": "ملف الباترون الأساسي", "file_format": "PDF"},
            headers=self._h(admin_tok),
        )
        self.assertEqual(att.status_code, 201)

        # Buyer blocked BEFORE access grant
        self.assertEqual(self.client.get(f"/api/documents/{doc_id}/download", headers=self._h(buyer_tok)).status_code, 403)

        # Request access & admin grants
        req_acc = self.client.post(f"/api/digital/products/{pat_id}/request-access", json={}, headers=self._h(buyer_tok))
        self.assertEqual(req_acc.status_code, 201)
        pur_id = req_acc.json()["id"]
        self.assertEqual(
            self.client.put(f"/api/digital/purchases/{pur_id}/grant?access_status=granted", headers=self._h(admin_tok)).status_code,
            200,
        )
        # Buyer can now download real file
        dl = self.client.get(f"/api/documents/{doc_id}/download", headers=self._h(buyer_tok))
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, b"%PDF-1.4 pattern")

    def test_07_community_and_moderation(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        rpost = self.client.post(
            "/api/community/posts",
            json={"category": "question", "title": "أفضل نسبة ليكرا للريب؟", "content": "ما هي النسبة المثالية للهوديز القطنية 340 جرام؟"},
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rpost.status_code, 201)
        pid = rpost.json()["id"]

        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/comments", json={"content": "5% ليكرا مناسبة جداً"}, headers=self._h(admin_tok)).status_code, 201)
        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/react", json={"reaction_type": "helpful"}, headers=self._h(admin_tok)).json()["reactions_count"], 1)

        rrep = self.client.post(f"/api/community/posts/{pid}/report", json={"reason": "اختبار إبلاغ"}, headers=self._h(admin_tok))
        self.assertEqual(rrep.status_code, 201)
        rep_id = rrep.json()["id"]

        rmod = self.client.put(
            f"/api/community/admin/reports/{rep_id}",
            json={"status": "action_taken", "hide_post": True, "resolution_notes": "تم الإخفاء"},
            headers=self._h(admin_tok),
        )
        self.assertEqual(rmod.status_code, 200)

        # Hidden post not returned to public list
        pub_posts = self.client.get("/api/community/posts").json()
        self.assertFalse(any(p["id"] == pid for p in pub_posts))

    def test_08_admin_overview_and_backup(self):
        admin_tok = self._login("admin@texlink.eg")
        ov = self.client.get("/api/admin/overview", headers=self._h(admin_tok))
        self.assertEqual(ov.status_code, 200, ov.text)
        fm = ov.json()["financial_metrics"]
        for key in ("gmv", "revenue_actual", "commission_paid", "profit_estimated"):
            self.assertIn(key, fm)

        bk = self.client.post("/api/admin/backup", headers=self._h(admin_tok))
        self.assertEqual(bk.status_code, 200, bk.text)
        self.assertGreater(bk.json()["size_bytes"], 0)
        self.assertTrue(os.path.isfile(os.path.join(_tmp_backups, bk.json()["backup_file"])))
