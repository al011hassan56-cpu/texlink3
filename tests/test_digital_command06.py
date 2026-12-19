"""COMMAND 06 — Digital Products, Calculators Accuracy & File Access Control Tests."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
_tmp_uploads = tempfile.mkdtemp(prefix="texlink_c06_up_")

os.environ["TEXLINK_DB_PATH"] = _tmp_db.name
os.environ["TEXLINK_UPLOAD_DIR"] = _tmp_uploads
os.environ["TEXLINK_AUTO_SEED"] = "true"
os.environ["TEXLINK_DEMO_PASSWORD"] = "TestOnlyPass!2026"
os.environ["TEXLINK_RATE_LIMIT_ENABLED"] = "false"

from app.config import settings  # noqa: E402
from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


class TestDigitalCommand06(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_up = settings.UPLOAD_DIR
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        settings.DB_PATH = _tmp_db.name
        settings.UPLOAD_DIR = Path(_tmp_uploads)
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
        if os.path.exists(_tmp_db.name):
            os.unlink(_tmp_db.name)
        shutil.rmtree(_tmp_uploads, ignore_errors=True)

    def _login(self, email: str) -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": "TestOnlyPass!2026"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_01_garment_costing_with_expected_selling_price_and_breakdown(self):
        # direct_unit = 100 + 20 + 40 + 15 + 5 = 180
        # extra = 2000 / 100 = 20 -> unit_cost = 200, total_production_cost = 20000
        # expected_selling_price = 250 -> rev = 25000, gross_profit = 5000, gross_margin = 20%
        r = self.client.post(
            "/api/digital/calculators/costing",
            json={
                "fabric_cost_per_unit": 100,
                "accessories_cost_per_unit": 20,
                "labor_cost_per_unit": 40,
                "overhead_cost_per_unit": 15,
                "packaging_cost_per_unit": 5,
                "extra_expenses_total": 2000,
                "quantity": 100,
                "expected_selling_price": 250,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        o = r.json()["outputs"]
        self.assertEqual(o["unit_cost"], 200.0)
        self.assertEqual(o["total_production_cost"], 20000.0)
        self.assertEqual(o["expected_total_revenue"], 25000.0)
        self.assertEqual(o["gross_profit"], 5000.0)
        self.assertEqual(o["gross_margin_pct"], 20.0)
        self.assertEqual(len(o["cost_breakdown"]), 6)
        share_sum = sum(b["share_pct"] for b in o["cost_breakdown"])
        self.assertAlmostEqual(share_sum, 100.0, places=1)

    def test_02_garment_costing_loss_and_validation(self):
        # Selling below cost (150 vs 200) must clearly show negative gross profit & margin
        r = self.client.post(
            "/api/digital/calculators/costing",
            json={"fabric_cost_per_unit": 200, "quantity": 10, "expected_selling_price": 150},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["outputs"]["gross_profit"], -500.0)
        self.assertAlmostEqual(r.json()["outputs"]["gross_margin_pct"], -33.33, places=2)

        # Negative cost or zero quantity rejected (422)
        self.assertEqual(self.client.post("/api/digital/calculators/costing", json={"fabric_cost_per_unit": -5, "quantity": 10}).status_code, 422)
        self.assertEqual(self.client.post("/api/digital/calculators/costing", json={"fabric_cost_per_unit": 50, "quantity": 0}).status_code, 422)

    def test_03_fabric_consumption_accuracy_and_log_isolation(self):
        buyer_tok = self._login("buyer@texlink.eg")
        other_tok = self._login("factory@texlink.eg")

        # 1.25 m/piece * 200 pieces = 250 net; 12.5% waste = 31.25; total = 281.25; * 80 = 22500
        r = self.client.post(
            "/api/digital/calculators/fabric",
            json={
                "product_type": "بنطلون كارجو",
                "consumption_per_piece": 1.25,
                "unit_type": "meter",
                "pieces_count": 200,
                "waste_pct": 12.5,
                "unit_price": 80,
                "save_log": True,
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(r.status_code, 200, r.text)
        o = r.json()["outputs"]
        self.assertEqual(o["net_consumption"], 250.0)
        self.assertEqual(o["estimated_waste"], 31.25)
        self.assertEqual(o["total_required_fabric"], 281.25)
        self.assertEqual(o["total_fabric_cost"], 22500.0)
        self.assertEqual(o["cost_per_piece"], 112.5)
        log_id = r.json()["saved_log_id"]

        # Another user cannot delete buyer's saved log
        self.assertEqual(self.client.delete(f"/api/digital/calculators/logs/{log_id}", headers=self._h(other_tok)).status_code, 404)
        # Owner deletes own log cleanly
        self.assertEqual(self.client.delete(f"/api/digital/calculators/logs/{log_id}", headers=self._h(buyer_tok)).status_code, 200)

        # Invalid waste % > 50 or zero pieces rejected
        self.assertEqual(
            self.client.post("/api/digital/calculators/fabric", json={"consumption_per_piece": 1, "pieces_count": 10, "waste_pct": 80, "unit_price": 100}).status_code,
            422,
        )

    def test_04_patterns_library_crud_categories_and_download_access_control(self):
        admin_tok = self._login("admin@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        # Empty library reports honest 0 counts
        cats_empty = self.client.get("/api/digital/categories").json()
        self.assertTrue(all(c["products_count"] == 0 for c in cats_empty))

        # Non-admin blocked from creating pattern
        self.assertEqual(
            self.client.post("/api/digital/products", json={"title": "Unauth", "description": "Should fail"}, headers=self._h(buyer_tok)).status_code,
            403,
        )

        # Admin creates paid pattern
        rp = self.client.post(
            "/api/digital/products",
            json={
                "title": "باترون سويت شيرت أساسي",
                "category": "هوديز وسويت شيرت",
                "description": "باترون فعلي بـ 5 مقاسات مع جدول قياسات",
                "usage_rights": "ترخيص استخدام تجاري لمنشأة واحدة",
                "price": 300.0,
            },
            headers=self._h(admin_tok),
        )
        self.assertEqual(rp.status_code, 201)
        pat_id = rp.json()["id"]

        # Real category count updates accurately
        cats_after = self.client.get("/api/digital/categories").json()
        hoodie_cat = next(c for c in cats_after if c["name_ar"] == "هوديز وسويت شيرت")
        self.assertEqual(hoodie_cat["products_count"], 1)

        # Attach preview file (public) + real pattern file (private)
        prev_up = self.client.post(
            "/api/documents/upload",
            files={"file": ("preview.png", b"\x89PNG\r\n\x1a\npreview", "image/png")},
            data={"entity_type": "pattern_file", "entity_id": str(pat_id), "visibility": "public"},
            headers=self._h(admin_tok),
        ).json()
        self.client.post(
            f"/api/digital/products/{pat_id}/files",
            json={"document_id": prev_up["id"], "file_label": "صورة معاينة", "file_format": "PNG", "is_preview": True},
            headers=self._h(admin_tok),
        )

        priv_up = self.client.post(
            "/api/documents/upload",
            files={"file": ("sweatshirt.pdf", b"%PDF-1.4 real pattern", "application/pdf")},
            data={"entity_type": "pattern_file", "entity_id": str(pat_id), "visibility": "private"},
            headers=self._h(admin_tok),
        ).json()
        self.client.post(
            f"/api/digital/products/{pat_id}/files",
            json={"document_id": priv_up["id"], "file_label": "ملف الباترون", "file_format": "PDF", "is_preview": False},
            headers=self._h(admin_tok),
        )

        # Preview works for guest; private file blocked for guest (401) and ungranted buyer (403)
        self.client.cookies.clear()
        self.assertEqual(self.client.get(f"/api/documents/{prev_up['id']}/download").status_code, 200)
        self.assertEqual(self.client.get(f"/api/documents/{priv_up['id']}/download").status_code, 401)
        self.assertEqual(self.client.get(f"/api/documents/{priv_up['id']}/download", headers=self._h(buyer_tok)).status_code, 403)

        # Request access -> admin grant -> download succeeds -> downloads_count increments
        pur_id = self.client.post(f"/api/digital/products/{pat_id}/request-access", json={}, headers=self._h(buyer_tok)).json()["id"]
        self.client.put(f"/api/digital/purchases/{pur_id}/grant?access_status=granted", headers=self._h(admin_tok))
        self.assertEqual(self.client.get(f"/api/documents/{priv_up['id']}/download", headers=self._h(buyer_tok)).status_code, 200)
        det = self.client.get(f"/api/digital/products/{pat_id}", headers=self._h(buyer_tok)).json()
        self.assertEqual(det["product"]["downloads_count"], 1)

        # Revoke access -> download immediately blocked again (403)
        self.client.put(f"/api/digital/purchases/{pur_id}/grant?access_status=revoked", headers=self._h(admin_tok))
        self.assertEqual(self.client.get(f"/api/documents/{priv_up['id']}/download", headers=self._h(buyer_tok)).status_code, 403)

        # Admin updates & archives pattern
        self.assertEqual(self.client.put(f"/api/digital/products/{pat_id}", json={"price": 350.0}, headers=self._h(admin_tok)).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/digital/products/{pat_id}", headers=self._h(admin_tok)).status_code, 200)
        self.assertEqual(self.client.get(f"/api/digital/products/{pat_id}").status_code, 404)
