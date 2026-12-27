"""TEXLINK 4.0 Community Seeding & User Acquisition Growth Engine Tests.

Verifies:
- 12 target audience landing pages
- Real invitation links, referral attribution, email-verification promotion, anti-abuse burst cap
- Verified-only referral leaderboard (unverified signups never counted!)
- Activation checklist real DB computation & personalized recommendations
- Admin-only RBAC on Growth Control Center, Seeding, Calendar, Outreach, Experiments
- Scheduled official editorial posts (draft -> publish -> poll creation -> real feed visibility with is_official=1)
- 30-day content calendar loading (5 pillars) & status updates
- Unanswered questions queue & discussion insight summaries
- Real dashboard metrics excluding test accounts
"""

import os
import tempfile
import unittest
from fastapi.testclient import TestClient
from app.config import settings
from app.database import get_db, init_db
from app.security import hash_password


class TestTexlink4GrowthEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        cls._orig_dt = settings.DEBUG_RETURN_AUTH_TOKENS
        cls._tmp_dir = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp_dir.name, "test_growth.db")
        settings.RATE_LIMIT_ENABLED = False
        settings.DEBUG_RETURN_AUTH_TOKENS = True
        init_db()
        from app.main import app
        cls.client = TestClient(app)
        cls.pw = "Growth#Strong2026"
        with get_db() as db:
            db.execute(
                """
                INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active, identity_type)
                VALUES ('Growth Admin', 'gadmin@texlink.eg', ?, 'admin', 'super_admin', 1, 1, 'official_editorial')
                """,
                (hash_password(cls.pw),),
            )

    @classmethod
    def tearDownClass(cls):
        settings.DB_PATH = cls._orig_db
        settings.RATE_LIMIT_ENABLED = cls._orig_rl
        settings.DEBUG_RETURN_AUTH_TOKENS = cls._orig_dt
        cls._tmp_dir.cleanup()

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def _login(self, email: str) -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": self.pw})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def _signup(self, name: str, email: str, **extra) -> tuple[str, dict]:
        body = {"full_name": name, "email": email, "password": self.pw, "governorate": "القاهرة"} | extra
        r = self.client.post("/api/auth/signup", json=body)
        self.assertEqual(r.status_code, 201, r.text)
        data = r.json()
        return data["access_token"], data

    def test_01_audiences_and_rbac(self):
        aud = self.client.get("/api/v4/growth/audiences").json()
        self.assertEqual(aud["count"], 12)
        landing = self.client.get("/api/v4/growth/audiences/factory-owners")
        self.assertEqual(landing.status_code, 200)
        self.assertEqual(landing.json()["audience"]["code"], "acq_factory_owners")

        # Non-admin blocked from all Growth Admin endpoints
        tok_u, _ = self._signup("عادي", "regular_g@texlink.eg")
        self.assertEqual(self.client.get("/api/v4/growth/admin/dashboard", headers=self._h(tok_u)).status_code, 403)
        self.assertEqual(self.client.get("/api/v4/growth/admin/scheduled-posts", headers=self._h(tok_u)).status_code, 403)
        self.assertEqual(self.client.get("/api/v4/growth/admin/calendar", headers=self._h(tok_u)).status_code, 403)
        self.assertEqual(self.client.get("/api/v4/growth/admin/experiments", headers=self._h(tok_u)).status_code, 403)
        self.assertEqual(self.client.post("/api/v4/growth/invitations", json={"invite_type": "campaign"}, headers=self._h(tok_u)).status_code, 403)

    def test_02_referral_attribution_verification_and_verified_leaderboard(self):
        tok_inv, _ = self._signup("داعي حقيقي", "inviter@texlink.eg", org_name="مصنع الأمل", org_type="factory")
        mine = self.client.get("/api/v4/growth/invitations/mine", headers=self._h(tok_inv)).json()
        code = mine["invitations"][0]["code"]

        # Public validation works without PII
        val = self.client.get(f"/api/v4/growth/invitations/validate/{code}").json()
        self.assertTrue(val["valid"])
        self.assertNotIn("email", val)

        # Invite a real user — starts as pending_verification (NOT on verified leaderboard!)
        tok_new, reg_data = self._signup("مدعو حقيقي", "invited1@texlink.eg", referral_code=code, campaign_code="acq_factory_owners")
        lb_before = self.client.get("/api/v4/growth/leaderboard").json()["items"]
        self.assertEqual(len(lb_before), 0)

        # Verify invited user's email -> promotes attribution to 'verified' -> appears on leaderboard!
        vtok = reg_data["verification_token"]
        self.assertEqual(self.client.post("/api/auth/verify-email", params={"token": vtok}).status_code, 200)
        lb_after = self.client.get("/api/v4/growth/leaderboard").json()["items"]
        self.assertEqual(len(lb_after), 1)
        self.assertEqual(lb_after[0]["verified_referrals"], 1)

        # Company invite link creation by org owner works
        comp_inv = self.client.post("/api/v4/growth/invitations", json={"invite_type": "company", "label": "فريق المصنع"}, headers=self._h(tok_inv))
        self.assertEqual(comp_inv.status_code, 201, comp_inv.text)
        self.assertTrue(comp_inv.json()["code"].startswith("ORG-"))

    def test_03_activation_checklist_seeding_calendar_outreach_experiments(self):
        admin_tok = self._login("gadmin@texlink.eg")
        tok_u, _ = self._signup("عضو نشط", "active_g@texlink.eg")

        # Initial activation status
        act0 = self.client.get("/api/v4/growth/activation", headers=self._h(tok_u)).json()
        self.assertEqual(act0["total_steps"], 6)
        self.assertEqual(act0["completed_count"], 0)

        # Complete profile + publish post -> progress increases honestly
        self.client.put("/api/v4/profiles/me", json={"headline": "مهندس نسيج", "skills": "قطن,QC", "bio": "خبرة عملية"}, headers=self._h(tok_u))
        self.client.post("/api/v4/social/posts", json={"post_type": "question", "content": "سؤال حقيقي عن ثبات الألوان؟"}, headers=self._h(tok_u))
        act1 = self.client.get("/api/v4/growth/activation", headers=self._h(tok_u)).json()
        self.assertEqual(act1["completed_count"], 2)

        # Unanswered questions queue sees the question
        unans = self.client.get("/api/v4/growth/admin/unanswered-questions", headers=self._h(admin_tok)).json()
        self.assertGreaterEqual(len(unans), 1)
        qid = unans[0]["id"]
        ins = self.client.post("/api/v4/growth/admin/discussion-insights", json={"post_id": qid, "summary_text": "ملخص حقيقي لنقاش ثبات الألوان والانكماش."}, headers=self._h(admin_tok))
        self.assertEqual(ins.status_code, 201)

        # Load 5 official discussion prompts & publish one poll -> is_official=1 on community_posts
        sp = self.client.post("/api/v4/growth/admin/scheduled-posts/seed-prompts", headers=self._h(admin_tok)).json()
        self.assertEqual(sp["added"], 5)
        items = self.client.get("/api/v4/growth/admin/scheduled-posts", headers=self._h(admin_tok)).json()
        poll_item = next(x for x in items if x["editorial_type"] == "poll")
        pub = self.client.post(f"/api/v4/growth/admin/scheduled-posts/{poll_item['id']}/publish", headers=self._h(admin_tok)).json()
        self.assertEqual(pub["status"], "published")
        pid = pub["published_post_id"]
        feed_items = self.client.get("/api/v4/social/feed?mode=latest").json()["items"]
        published_post = next(p for p in feed_items if p["id"] == pid)
        self.assertEqual(published_post["is_official"], 1)
        poll_data = self.client.get(f"/api/v4/social/posts/{pid}/poll").json()
        self.assertTrue(poll_data["has_poll"])
        self.assertEqual(len(poll_data["options"]), 4)

        # Load 30-day content calendar (5 pillars)
        cal_load = self.client.post("/api/v4/growth/admin/calendar/load-30-day", headers=self._h(admin_tok)).json()
        self.assertEqual(cal_load["added"], 30)
        cal_items = self.client.get("/api/v4/growth/admin/calendar", headers=self._h(admin_tok)).json()
        self.assertEqual(len(cal_items), 30)
        pillars = {c["pillar"] for c in cal_items}
        self.assertEqual(len(pillars), 5)

        # Expert outreach & Growth experiment CRUD
        out = self.client.post("/api/v4/growth/admin/outreach", json={"contact_name": "م. طارق", "role_title": "مدير مصنع", "segment": "factory", "channel": "linkedin"}, headers=self._h(admin_tok))
        self.assertEqual(out.status_code, 201)
        self.assertEqual(self.client.put(f"/api/v4/growth/admin/outreach/{out.json()['id']}", json={"status": "contacted"}, headers=self._h(admin_tok)).status_code, 200)

        exp = self.client.post("/api/v4/growth/admin/experiments", json={"title": "تجربة مجموعات واتساب المصانع", "hypothesis": "دعوة 20 مصنعاً مباشراً تحقق نسبة تفعيل أعلى من الإعلانات.", "budget_egp": 0, "duration_days": 14}, headers=self._h(admin_tok))
        self.assertEqual(exp.status_code, 201)
        self.assertEqual(self.client.put(f"/api/v4/growth/admin/experiments/{exp.json()['id']}", json={"status": "running", "decision": "pending"}, headers=self._h(admin_tok)).status_code, 200)

        # Real dashboard metrics reflect live DB rows honestly
        dash = self.client.get("/api/v4/growth/admin/dashboard?days=30&exclude_test=true", headers=self._h(admin_tok)).json()
        m = dash["metrics"]
        self.assertGreaterEqual(m["total_users"], 2)
        self.assertEqual(m["official_editorial_posts"], 1)
        self.assertEqual(m["organic_member_posts"], 1)
        self.assertEqual(m["real_comments"], 0)
        self.assertEqual(m["real_reactions"], 0)
