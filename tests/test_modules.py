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


class TestCoreModules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        if os.path.exists(_tmp.name):
            os.unlink(_tmp.name)

    def _login(self, email: str) -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": "TestOnlyPass!2026"})
        self.assertEqual(r.status_code, 200)
        return r.json()["access_token"]

    def test_manufacturing_full_cycle(self):
        brand_token = self._login("brand@texlink.eg")
        fac_token = self._login("factory@texlink.eg")

        # Update factory capacity
        rfp = self.client.put(
            "/api/manufacturing/factory-profile",
            json={
                "production_lines": 8,
                "total_machines": 110,
                "daily_capacity_units": 3000,
                "available_capacity_pct": 70,
                "min_order_qty": 250,
                "specialties": "هوديز، سويت شيرت، بناطيل",
            },
            headers={"Authorization": f"Bearer {fac_token}"},
        )
        self.assertEqual(rfp.status_code, 200)

        # Brand creates manufacturing request
        rm = self.client.post(
            "/api/manufacturing/requests",
            json={
                "title": "تصنيع 400 جاكيت فليس",
                "garment_type": "جاكيت",
                "fabric_spec": "بولار فليس 280 جم",
                "quantity": 400,
                "sample_required": True,
            },
            headers={"Authorization": f"Bearer {brand_token}"},
        )
        self.assertEqual(rm.status_code, 201)
        mfg_id = rm.json()["id"]

        # Factory assigns itself & submits sample
        fac_me = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {fac_token}"}).json()
        fac_org_id = fac_me["active_org_id"]
        self.assertEqual(
            self.client.post(
                f"/api/manufacturing/requests/{mfg_id}/assign/{fac_org_id}",
                headers={"Authorization": f"Bearer {fac_token}"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/manufacturing/requests/{mfg_id}/samples",
                json={"factory_notes": "عينة أولى"},
                headers={"Authorization": f"Bearer {fac_token}"},
            ).status_code,
            200,
        )
        # Brand approves sample
        self.assertEqual(
            self.client.post(
                f"/api/manufacturing/requests/{mfg_id}/samples/review",
                json={"decision": "approved", "client_feedback": "ممتازة"},
                headers={"Authorization": f"Bearer {brand_token}"},
            ).status_code,
            200,
        )
        # Factory logs progress & QC
        self.assertEqual(
            self.client.post(
                f"/api/manufacturing/requests/{mfg_id}/progress",
                json={"stage": "sewing", "progress_pct": 65, "units_completed": 260},
                headers={"Authorization": f"Bearer {fac_token}"},
            ).status_code,
            200,
        )
        rqc = self.client.post(
            f"/api/manufacturing/requests/{mfg_id}/qc",
            json={"sample_size": 40, "defects_found": 0, "result": "passed", "report_notes": "اجتاز الفحص"},
            headers={"Authorization": f"Bearer {fac_token}"},
        )
        self.assertEqual(rqc.status_code, 200)

    def test_demand_pool_aggregation(self):
        buyer_token = self._login("buyer@texlink.eg")
        brand_token = self._login("brand@texlink.eg")

        pools = self.client.get("/api/demand-pools", headers={"Authorization": f"Bearer {buyer_token}"}).json()
        pool_id = pools[0]["id"]
        rj = self.client.post(
            f"/api/demand-pools/{pool_id}/join",
            json={"committed_quantity": 650, "notes": "تأكيد الكمية المتبقية"},
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        self.assertEqual(rj.status_code, 200)
        self.assertEqual(rj.json()["current_quantity"], 1000.0)
        self.assertEqual(rj.json()["status"], "target_reached")

        rl = self.client.post(f"/api/demand-pools/{pool_id}/lock", headers={"Authorization": f"Bearer {brand_token}"})
        self.assertEqual(rl.status_code, 200)

    def test_public_contact_and_role_dashboards(self):
        rc = self.client.post(
            "/api/public/contact",
            json={
                "name": "سعيد محمود",
                "email": "saeed@factory.eg",
                "subject": "استفسار شراكة",
                "message": "نرغب في الانضمام كمصنع تصدير",
            },
        )
        self.assertEqual(rc.status_code, 201)

        for email, expected_view in [
            ("buyer@texlink.eg", "buyer"),
            ("supplier@texlink.eg", "supplier"),
            ("factory@texlink.eg", "factory"),
            ("brand@texlink.eg", "brand"),
            ("carrier@texlink.eg", "carrier"),
            ("admin@texlink.eg", "admin"),
        ]:
            tok = self._login(email)
            rd = self.client.get("/api/dashboard/summary", headers={"Authorization": f"Bearer {tok}"})
            self.assertEqual(rd.status_code, 200)
            self.assertEqual(rd.json()["role_view"], expected_view)


if __name__ == "__main__":
    unittest.main()
