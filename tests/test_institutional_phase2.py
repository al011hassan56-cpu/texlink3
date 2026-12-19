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


class TestInstitutionalClientJourney(unittest.TestCase):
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
        self.client.cookies.clear()
        r = self.client.post("/api/auth/login", json={"email": email, "password": "TestOnlyPass!2026"})
        self.assertEqual(r.status_code, 200)
        self.client.cookies.clear()
        return r.json()["access_token"]

    def test_10_step_institutional_client_journey_and_rls(self):
        brand_token = self._login("brand@texlink.eg")
        buyer_token = self._login("buyer@texlink.eg")
        admin_token = self._login("admin@texlink.eg")

        # Step 1-2: Client submits Service Request
        r_sr = self.client.post(
            "/api/public/service-requests",
            json={
                "business_unit": "private_label",
                "contact_name": "كايرو ستوديو",
                "contact_email": "brand@texlink.eg",
                "company_name": "كايرو ستوديو",
                "governorate": "الجيزة",
                "title": "تنفيذ خط إنتاج براند خاص 1000 قطعة",
                "specifications": "تيشيرت سنجل جيرسي 180 جم + طباعة وتغليف براند",
                "quantity": 1000,
                "unit": "قطعة",
                "target_budget": 320000,
            },
            headers={"Authorization": f"Bearer {brand_token}"},
        )
        self.assertEqual(r_sr.status_code, 201, r_sr.text)
        sr_id = r_sr.json()["id"]

        # Step 3-4: Admin reviews and scopes request
        r_sc = self.client.put(
            f"/api/institutional/service-requests/{sr_id}/scope",
            json={"status": "scoped", "scope_summary": "تم تحديد المواصفات والمصنع المنفذ داخلياً"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(r_sc.status_code, 200)

        # Step 5: Admin sends Commercial Proposal
        r_pr = self.client.post(
            f"/api/institutional/service-requests/{sr_id}/proposals",
            json={
                "scope_of_work": "تصنيع وتوريد وتغليف 1000 قطعة",
                "deliverables": "عينة معتمدة + 1000 قطعة + تقرير QC",
                "total_amount": 300000,
                "estimated_cost": 225000,
                "lead_time_days": 20,
                "payment_terms": "50% عند التعاقد و50% عند التسليم",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(r_pr.status_code, 201, r_pr.text)
        prop_id = r_pr.json()["id"]

        # RLS check: unrelated client (buyer) cannot view or decide on brand's request/proposal
        self.assertEqual(
            self.client.get(
                f"/api/institutional/service-requests/{sr_id}",
                headers={"Authorization": f"Bearer {buyer_token}"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/institutional/proposals/{prop_id}/decide",
                json={"decision": "approved"},
                headers={"Authorization": f"Bearer {buyer_token}"},
            ).status_code,
            403,
        )

        # Step 6-7: Client approves proposal -> Contract + Execution Order + Financial Record
        r_dec = self.client.post(
            f"/api/institutional/proposals/{prop_id}/decide",
            json={"decision": "approved", "client_notes": "موافق على العرض"},
            headers={"Authorization": f"Bearer {brand_token}"},
        )
        self.assertEqual(r_dec.status_code, 200, r_dec.text)
        self.assertTrue(r_dec.json()["contract_number"].startswith("CNT-"))
        self.assertTrue(r_dec.json()["order_number"].startswith("EXE-"))

        # Step 8: Internal Task & Approval
        r_tsk = self.client.post(
            "/api/institutional/tasks",
            json={
                "service_request_id": sr_id,
                "order_id": r_dec.json()["order_id"],
                "title": "اعتماد عينة ما قبل التشغيل",
                "department": "private_label",
                "requires_approval": True,
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(r_tsk.status_code, 201)
        tsk_id = r_tsk.json()["id"]
        self.assertEqual(
            self.client.put(
                f"/api/institutional/tasks/{tsk_id}",
                json={"status": "done", "approval_status": "approved"},
                headers={"Authorization": f"Bearer {admin_token}"},
            ).status_code,
            200,
        )

        # Step 9-10: Close execution & verify Cost/Revenue/Margin
        r_cls = self.client.post(
            f"/api/institutional/service-requests/{sr_id}/complete",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(r_cls.status_code, 200)

        r_det = self.client.get(
            f"/api/institutional/service-requests/{sr_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(r_det.status_code, 200)
        self.assertEqual(r_det.json()["service_request"]["status"], "closed")
        self.assertEqual(r_det.json()["contracts"][0]["status"], "completed")
        fin = r_det.json()["financial_record"]
        self.assertEqual(fin["gross_amount"], 300000.0)
        self.assertEqual(fin["direct_cost"], 225000.0)
        self.assertEqual(fin["operational_margin"], 75000.0)
        self.assertEqual(fin["payment_status"], "fee_settled")


if __name__ == "__main__":
    unittest.main()
