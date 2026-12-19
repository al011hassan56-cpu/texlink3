"""COMMAND 07B — Independent Professional Community Tests."""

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


class TestCommunityCommand07(unittest.TestCase):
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

    def test_student_profiles_privacy_org_auth_and_antispam(self):
        admin_tok = self._login("admin@texlink.eg")
        fac_tok = self._login("factory@texlink.eg")
        buyer_tok = self._login("buyer@texlink.eg")

        fac_org_id = self.client.get("/api/auth/me", headers=self._h(fac_tok)).json()["active_org_id"]

        # 1. Student/graduate profile with PRIVATE visibility hidden from other users & guests
        rp_priv = self.client.put(
            "/api/community/profiles/me",
            json={
                "profile_type": "student",
                "university": "جامعة حلوان",
                "major": "ملابس جاهزة",
                "graduation_year": 2027,
                "skills": "Gerber, باترون, جودة",
                "looking_for": "training",
                "visibility": "private",
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(rp_priv.status_code, 200, rp_priv.text)

        self.client.cookies.clear()
        self.assertEqual(len(self.client.get("/api/community/profiles").json()), 0)
        self.assertEqual(len(self.client.get("/api/community/profiles", headers=self._h(fac_tok)).json()), 0)
        # Switch to public -> now visible
        self.client.put(
            "/api/community/profiles/me",
            json={"profile_type": "graduate", "university": "حلوان", "major": "نسيج", "looking_for": "job", "visibility": "public"},
            headers=self._h(buyer_tok),
        )
        self.client.cookies.clear()
        self.assertEqual(len(self.client.get("/api/community/profiles").json()), 1)

        # 2. Impersonating another factory in a recruitment post MUST fail (403)
        imp = self.client.post(
            "/api/community/posts",
            json={
                "category": "job",
                "title": "مطلوب فني قص بالمحلة",
                "content": "إعلان توظيف مزيف باسم مصنع آخر للاختبار",
                "linked_org_id": fac_org_id,
            },
            headers=self._h(buyer_tok),
        )
        self.assertEqual(imp.status_code, 403)

        # 3. Authorized factory recruitment post succeeds
        ok_post = self.client.post(
            "/api/community/posts",
            json={
                "category": "job",
                "title": "فرصة عمل: مهندس جودة",
                "content": "مصنع الدلتا يطلب مهندس جودة بخبرة سنتين في الملابس الجاهزة",
                "linked_org_id": fac_org_id,
            },
            headers=self._h(fac_tok),
        )
        self.assertEqual(ok_post.status_code, 201, ok_post.text)
        pid = ok_post.json()["id"]

        # 4. Anti-spam: exact duplicate post rejected (409)
        dup_post = self.client.post(
            "/api/community/posts",
            json={
                "category": "job",
                "title": "فرصة عمل: مهندس جودة",
                "content": "مصنع الدلتا يطلب مهندس جودة بخبرة سنتين في الملابس الجاهزة",
                "linked_org_id": fac_org_id,
            },
            headers=self._h(fac_tok),
        )
        self.assertEqual(dup_post.status_code, 409)

        # 5. Anti-spam: duplicate comment within 5 min rejected (409)
        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/comments", json={"content": "مهتم بالتقديم جداً"}, headers=self._h(buyer_tok)).status_code, 201)
        self.assertEqual(self.client.post(f"/api/community/posts/{pid}/comments", json={"content": "مهتم بالتقديم جداً"}, headers=self._h(buyer_tok)).status_code, 409)

        # 6. Edit / delete own post RLS
        self.assertEqual(self.client.put(f"/api/community/posts/{pid}", json={"title": "Hijack"}, headers=self._h(buyer_tok)).status_code, 403)
        self.assertEqual(self.client.put(f"/api/community/posts/{pid}", json={"title": "فرصة عمل محدثة: مهندس جودة"}, headers=self._h(fac_tok)).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/community/posts/{pid}", headers=self._h(fac_tok)).status_code, 200)
        self.assertEqual(self.client.get(f"/api/community/posts/{pid}").status_code, 404)
