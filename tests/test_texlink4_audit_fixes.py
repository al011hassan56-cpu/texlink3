"""Regression tests verifying TEXLINK 4.0 audit fixes (security, privacy, RBAC, pagination, headers)."""

import os
import tempfile
import unittest
from fastapi.testclient import TestClient
from app.config import settings
from app.database import get_db, init_db
from app.security import hash_password


class TestTexlink4AuditFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        cls._tmp_dir = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp_dir.name, "test_audit_fixes.db")
        settings.RATE_LIMIT_ENABLED = False
        init_db()
        from app.main import app
        cls.client = TestClient(app)
        cls.pw = "AuditFix#2026!"
        with get_db() as db:
            db.execute(
                "INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active) VALUES ('Audit Admin', 'audit_admin@texlink.eg', ?, 'admin', 'super_admin', 1, 1)",
                (hash_password(cls.pw),),
            )

    @classmethod
    def tearDownClass(cls):
        settings.DB_PATH = cls._orig_db
        settings.RATE_LIMIT_ENABLED = cls._orig_rl
        cls._tmp_dir.cleanup()

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def _signup(self, name: str, email: str, org_name: str | None = None, org_type: str | None = None) -> tuple[str, int, int | None]:
        body = {"full_name": name, "email": email, "password": self.pw, "governorate": "القاهرة"}
        if org_name and org_type:
            body["org_name"] = org_name
            body["org_type"] = org_type
        r = self.client.post("/api/auth/signup", json=body)
        self.assertEqual(r.status_code, 201, r.text)
        tok = r.json()["access_token"]
        me = self.client.get("/api/auth/me", headers=self._h(tok)).json()
        return tok, me["id"], me["active_org_id"]

    def _login(self, email: str, pw: str | None = None) -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": pw or self.pw})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def test_01_individual_signup_without_org_and_change_password(self):
        tok, uid, org_id = self._signup("مصمم مستقل", "designer_ind@texlink.eg")
        self.assertIsNone(org_id)

        # Change password rotates token_version & invalidates old JWT
        new_pw = "NewStrong#2027!"
        ch = self.client.post("/api/auth/change-password", json={"current_password": self.pw, "new_password": new_pw}, headers=self._h(tok))
        self.assertEqual(ch.status_code, 200, ch.text)
        new_tok = ch.json()["access_token"]
        self.assertEqual(self.client.get("/api/auth/me", headers=self._h(tok)).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=self._h(new_tok)).status_code, 200)

        # Old password rejected, new password accepted
        self.assertEqual(self.client.post("/api/auth/login", json={"email": "designer_ind@texlink.eg", "password": self.pw}).status_code, 401)
        self._login("designer_ind@texlink.eg", new_pw)

    def test_02_profile_visibility_enforced(self):
        tok_a, uid_a, _ = self._signup("خاص جدا", "priv_a@texlink.eg")
        tok_b, _, _ = self._signup("عضو اخر", "other_b@texlink.eg")

        # Private profile blocked for non-owner (both anonymous and authenticated)
        self.client.put("/api/v4/profiles/me", json={"visibility": "private", "headline": "Secret"}, headers=self._h(tok_a))
        self.client.cookies.clear()
        self.assertEqual(self.client.get(f"/api/v4/profiles/{uid_a}").status_code, 403)
        self.assertEqual(self.client.get(f"/api/v4/profiles/{uid_a}", headers=self._h(tok_b)).status_code, 403)
        self.assertEqual(self.client.get(f"/api/v4/profiles/{uid_a}", headers=self._h(tok_a)).status_code, 200)

        # Authenticated-only profile hidden from anonymous directory/search/ai and direct profile view
        self.client.put("/api/v4/profiles/me", json={"visibility": "authenticated", "headline": "MemberOnlySpec"}, headers=self._h(tok_a))
        self.client.cookies.clear()
        self.assertEqual(self.client.get(f"/api/v4/profiles/{uid_a}").status_code, 401)
        self.assertEqual(self.client.get(f"/api/v4/profiles/{uid_a}", headers=self._h(tok_b)).status_code, 200)
        anon_search = self.client.get("/api/v4/search?q=MemberOnlySpec&type=people").json()
        self.assertEqual(len(anon_search["results"]["people"]), 0)
        auth_search = self.client.get("/api/v4/search?q=MemberOnlySpec&type=people", headers=self._h(tok_b)).json()
        self.assertEqual(len(auth_search["results"]["people"]), 1)

    def test_03_private_group_visibility_and_block_and_dm_privacy(self):
        admin_tok = self._login("audit_admin@texlink.eg")
        tok_a, uid_a, _ = self._signup("أحمد مالك", "grp_owner@texlink.eg")
        tok_b, uid_b, _ = self._signup("منى عضو", "grp_outsider@texlink.eg")

        # Private group hides members and posts from non-members
        grp = self.client.post("/api/v4/groups", json={"name": "مجموعة سرية", "privacy": "private"}, headers=self._h(tok_a)).json()
        gid = grp["id"]
        gp = self.client.post("/api/v4/social/posts", json={"content": "منشور خاص داخل مجموعة سرية", "group_id": gid, "visibility": "group"}, headers=self._h(tok_a))
        self.assertEqual(gp.status_code, 201)
        gp_id = gp.json()["id"]

        gdetail = self.client.get(f"/api/v4/groups/{gid}", headers=self._h(tok_b)).json()
        self.assertTrue(gdetail["members_restricted"])
        self.assertEqual(len(gdetail["members"]), 0)
        self.assertEqual(self.client.get(f"/api/v4/social/feed?group_id={gid}", headers=self._h(tok_b)).status_code, 403)
        self.assertEqual(self.client.post(f"/api/v4/social/posts/{gp_id}/comments", json={"content": "محاولة"}, headers=self._h(tok_b)).status_code, 403)
        # Main feed must NOT leak private group post
        main_feed_ids = [p["id"] for p in self.client.get("/api/v4/social/feed", headers=self._h(tok_b)).json()["items"]]
        self.assertNotIn(gp_id, main_feed_ids)

        # Connections-only post hidden from non-connection
        cp = self.client.post("/api/v4/social/posts", json={"content": "منشور للاتصالات فقط", "visibility": "connections"}, headers=self._h(tok_a)).json()
        self.assertNotIn(cp["id"], [p["id"] for p in self.client.get("/api/v4/social/feed", headers=self._h(tok_b)).json()["items"]])

        # allow_dm_from = 'connections' blocks strangers from starting DM, but DOES allow sending connection requests
        self.client.put("/api/v4/settings/preferences", json={"allow_dm_from": "connections"}, headers=self._h(tok_a))
        self.assertEqual(self.client.post("/api/v4/messages/conversations", json={"recipient_id": uid_a, "initial_message": "hi"}, headers=self._h(tok_b)).status_code, 403)
        creq = self.client.post("/api/v4/connections/request", json={"recipient_id": uid_a}, headers=self._h(tok_b))
        self.assertEqual(creq.status_code, 201, creq.text)

        # Block hides author's public posts and blocks DMs
        pub_post = self.client.post("/api/v4/social/posts", json={"content": "منشور عام قبل الحظر", "visibility": "public"}, headers=self._h(tok_a)).json()
        self.assertEqual(self.client.post("/api/v4/blocks", json={"blocked_user_id": uid_a}, headers=self._h(tok_b)).status_code, 201)
        b_feed_ids = [p["id"] for p in self.client.get("/api/v4/social/feed", headers=self._h(tok_b)).json()["items"]]
        self.assertNotIn(pub_post["id"], b_feed_ids)
        self.assertEqual(self.client.post("/api/v4/messages/conversations", json={"recipient_id": uid_a, "initial_message": "blocked"}, headers=self._h(tok_b)).status_code, 403)

        # Admin account cannot be suspended via basic status endpoint
        admin_me = self.client.get("/api/auth/me", headers=self._h(admin_tok)).json()
        self.assertEqual(self.client.put(f"/api/v4/admin/users/{admin_me['id']}/status", json={"is_active": False}, headers=self._h(admin_tok)).status_code, 400)

    def test_04_poll_ownership_article_404_and_feed_pagination(self):
        tok_a, _, _ = self._signup("صاحب منشور", "poll_a@texlink.eg")
        tok_b, _, org_b = self._signup("مستخدم ب", "poll_b@texlink.eg", "مصنع ب", "factory")

        p = self.client.post("/api/v4/social/posts", json={"content": "منشور يملكه المستخدم أ فقط"}, headers=self._h(tok_a)).json()
        # User B cannot attach poll to User A's post
        self.assertEqual(
            self.client.post("/api/v4/polls", json={"post_id": p["id"], "question": "اختراق؟", "options": ["أ", "ب"]}, headers=self._h(tok_b)).status_code,
            403,
        )
        # Non-existent article toggle returns 404 (not 500)
        self.assertEqual(self.client.post("/api/v4/media/articles/999999/toggle?kind=like", headers=self._h(tok_b)).status_code, 404)

        # Pagination returns has_more / next_offset
        for i in range(4):
            self.client.post("/api/v4/social/posts", json={"content": f"منشور اختبار ترقيم رقم {i}"}, headers=self._h(tok_a))
        page1 = self.client.get("/api/v4/social/feed?mode=latest&limit=2&offset=0", headers=self._h(tok_a)).json()
        self.assertEqual(len(page1["items"]), 2)
        self.assertTrue(page1["has_more"])
        self.assertEqual(page1["next_offset"], 2)

        # Org viewer cannot add service
        tok_v, uid_v, _ = self._signup("مشاهد فقط", "viewer_c@texlink.eg")
        with get_db() as db:
            db.execute("INSERT INTO organization_members (org_id, user_id, role, status) VALUES (?, ?, 'viewer', 'active')", (org_b, uid_v))
            db.execute("UPDATE users SET active_org_id = ? WHERE id = ?", (org_b, uid_v))
        self.assertEqual(
            self.client.post("/api/v4/services", json={"service_name": "خدمة غير مصرحة", "service_type": "printing"}, headers=self._h(tok_v)).status_code,
            403,
        )

    def test_05_headers_cache_sitemap_and_homepage_paths(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Permissions-Policy", home.headers)
        self.assertNotIn("maximum-scale=1.0", home.text)
        self.assertIn("البيئة الصناعية الرقمية", home.text)
        self.assertIn("ابعت طلب تصنيع مجاناً", home.text)
        self.assertIn("الربط الصناعي", home.text)
        self.assertIn("الفرص التجارية", home.text)
        self.assertIn("العمليات الصناعية", home.text)

        js = self.client.get("/static/js/v4_shell.js")
        self.assertEqual(js.status_code, 200)
        self.assertIn("max-age=", js.headers.get("cache-control", ""))

        sm = self.client.get("/sitemap.xml")
        self.assertEqual(sm.status_code, 200)
        self.assertNotIn("#directory", sm.text)
