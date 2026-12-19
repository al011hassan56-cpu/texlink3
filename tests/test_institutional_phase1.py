import os
import tempfile
import unittest
from fastapi.testclient import TestClient

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["TEXLINK_DB_PATH"] = _tmp.name
os.environ["TEXLINK_AUTO_SEED"] = "true"
os.environ["TEXLINK_DEMO_PASSWORD"] = "TestOnlyPass!2026"

from app.main import app  # noqa: E402


class TestInstitutionalPhase1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        if os.path.exists(_tmp.name):
            os.unlink(_tmp.name)

    def test_public_services_catalog_and_overview(self):
        ov = self.client.get("/api/public/overview")
        self.assertEqual(ov.status_code, 200)
        self.assertEqual(ov.json()["business_units"], 5)

        cat = self.client.get("/api/public/services-catalog")
        self.assertEqual(cat.status_code, 200)
        unit_ids = {u["id"] for u in cat.json()}
        self.assertEqual(
            unit_ids,
            {
                "procurement_sourcing",
                "manufacturing_ops",
                "wholesale_distribution",
                "private_label",
                "business_development",
            },
        )

    def test_submit_service_request_guest_and_authenticated(self):
        # Guest submission
        r1 = self.client.post(
            "/api/public/service-requests",
            json={
                "business_unit": "private_label",
                "contact_name": "يوسف الشريف",
                "contact_email": "youssef@brand.eg",
                "contact_phone": "01012345678",
                "company_name": "أوربان وير",
                "governorate": "القاهرة",
                "title": "تنفيذ كولكشن شتوي 800 قطعة",
                "specifications": "هوديز أوفر سايز ميلتون 340 جم + طباعة DTF + تغليف خاص",
                "quantity": 800,
                "unit": "قطعة",
                "target_budget": 280000,
                "expected_timeline": "21 يوم",
            },
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        self.assertTrue(r1.json()["request_number"].startswith("SRV-"))
        self.assertEqual(r1.json()["status"], "submitted")

        # Authenticated client submission
        rl = self.client.post("/api/auth/login", json={"email": "brand@texlink.eg", "password": "TestOnlyPass!2026"})
        tok = rl.json()["access_token"]
        r2 = self.client.post(
            "/api/public/service-requests",
            json={
                "business_unit": "manufacturing_ops",
                "contact_name": "براند كايرو ستوديو",
                "contact_email": "brand@texlink.eg",
                "title": "تشغيل خط إنتاج سويت شيرت 500 قطعة",
                "specifications": "فرينش تيري 290 جم",
                "quantity": 500,
                "unit": "قطعة",
            },
            headers={"Authorization": f"Bearer {tok}"},
        )
        self.assertEqual(r2.status_code, 201, r2.text)


if __name__ == "__main__":
    unittest.main()
