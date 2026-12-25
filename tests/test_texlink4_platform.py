"""TEXLINK 4.0 Comprehensive Gate Verification Tests (Gates 1-7)."""

import os
import tempfile
import unittest
from fastapi.testclient import TestClient
from app.config import settings
from app.database import get_db, init_db
from app.security import hash_password


class TestTexlink4Platform(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        cls._tmp_dir = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp_dir.name, "test_v4.db")
        settings.RATE_LIMIT_ENABLED = False
        init_db()
        from app.main import app
        cls.client = TestClient(app)

        cls.pw = "Texlink4#Strong"
        with get_db() as db:
            pw_h = hash_password(cls.pw)
            db.execute(
                "INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active, governorate) VALUES ('Admin User', 'admin4@texlink.eg', ?, 'admin', 'super_admin', 1, 1, 'القاهرة')",
                (pw_h,),
            )

    @classmethod
    def tearDownClass(cls):
        settings.DB_PATH = cls._orig_db
        settings.RATE_LIMIT_ENABLED = cls._orig_rl
        cls._tmp_dir.cleanup()

    def _login(self, email: str) -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": self.pw})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def _signup(self, name: str, email: str, org: str, otype: str = "brand") -> tuple[str, int, int]:
        r = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": name,
                "email": email,
                "password": self.pw,
                "org_name": org,
                "org_type": otype,
                "governorate": "القاهرة",
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        data = r.json()
        tok = data["access_token"]
        me = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
        return tok, me["id"], me["active_org_id"]

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_gate_1_ssr_landing_and_health(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("TEXLINK", html)
        self.assertNotIn("جاري تحميل بيئة التشغيل...", html)
        self.assertIn("v4-hero", html)
        self.assertIn("tl-logo-box", html)

        h = self.client.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["app"], "TEXLINK 4.0")
        self.assertTrue(h.json()["madar_independent"])

    def test_gates_2_to_7_end_to_end(self):
        admin_tok = self._login("admin4@texlink.eg")
        tok_a, uid_a, org_a = self._signup("سارة أحمد", "sara@texlink.eg", "كايرو فاشون", "brand")
        tok_b, uid_b, org_b = self._signup("خالد حسن", "khaled@texlink.eg", "النيل للنسيج", "supplier")

        # Gate 3: Individual & Company Profiles
        upd = self.client.put(
            "/api/v4/profiles/me",
            json={
                "headline": "مؤسسة علامة أزياء شبابية",
                "job_title": "مدير إبداعي",
                "company_name": "كايرو فاشون",
                "skills": "تصميم,هوديز,ميلتون",
                "bio": "خبرة 8 سنوات في صناعة الملابس",
            },
            headers=self._h(tok_a),
        )
        self.assertEqual(upd.status_code, 200, upd.text)
        self.assertEqual(upd.json()["headline"], "مؤسسة علامة أزياء شبابية")

        # Add a public catalog item for supplier B
        cat = self.client.post(
            "/api/orgs/catalog",
            json={
                "sku": "MIL-340-V4",
                "name": "قماش ميلتون قطن 340 جم",
                "category": "أقمشة شتوية",
                "unit": "كجم",
                "moq": 50,
                "reference_price": 270,
            },
            headers=self._h(tok_b),
        )
        self.assertIn(cat.status_code, (200, 201), cat.text)

        # Gate 4: Social Feed (create, react, comment, save, repost)
        post = self.client.post(
            "/api/v4/social/posts",
            json={
                "post_type": "showcase",
                "title": "توفر قماش ميلتون قطن شتوي",
                "content": "دفعة جديدة من الميلتون 340 جرام جاهزة للتوريد الفوري لجميع المصانع.",
                "tags": "ميلتون,قطن",
            },
            headers=self._h(tok_b),
        )
        self.assertEqual(post.status_code, 201, post.text)
        pid = post.json()["id"]

        self.assertEqual(
            self.client.post(f"/api/v4/social/posts/{pid}/react", json={"reaction_type": "like"}, headers=self._h(tok_a)).json()["likes_count"],
            1,
        )
        self.assertEqual(
            self.client.post(f"/api/v4/social/posts/{pid}/comments", json={"content": "ممتاز، ما الحد الأدنى للطلب؟"}, headers=self._h(tok_a)).status_code,
            201,
        )
        self.assertTrue(
            self.client.post(f"/api/v4/social/posts/{pid}/save", headers=self._h(tok_a)).json()["is_saved"]
        )
        self.assertEqual(
            self.client.post("/api/v4/social/posts", json={"content": "مشاركة مفيدة", "original_post_id": pid}, headers=self._h(tok_a)).status_code,
            201,
        )

        # Connections & Follows
        creq = self.client.post("/api/v4/connections/request", json={"recipient_id": uid_b, "note": "أرغب في التعاون"}, headers=self._h(tok_a))
        self.assertEqual(creq.status_code, 201, creq.text)
        cid = creq.json()["id"]
        self.assertEqual(
            self.client.post(f"/api/v4/connections/{cid}/respond", json={"action": "accept"}, headers=self._h(tok_b)).json()["status"],
            "accepted",
        )
        self.assertTrue(
            self.client.post("/api/v4/follows/toggle", json={"target_type": "org", "target_id": org_b}, headers=self._h(tok_a)).json()["is_following"]
        )

        # Direct Messaging (1-to-1)
        conv = self.client.post("/api/v4/messages/conversations", json={"recipient_id": uid_b, "initial_message": "مرحباً أستاذ خالد"}, headers=self._h(tok_a))
        self.assertEqual(conv.status_code, 200, conv.text)
        conv_id = conv.json()["conversation_id"]
        self.assertEqual(self.client.get("/api/v4/messages/unread-count", headers=self._h(tok_b)).json()["unread_count"], 1)
        msgs = self.client.get(f"/api/v4/messages/conversations/{conv_id}", headers=self._h(tok_b))
        self.assertEqual(len(msgs.json()["messages"]), 1)
        self.assertEqual(self.client.get("/api/v4/messages/unread-count", headers=self._h(tok_b)).json()["unread_count"], 0)
        # Third user cannot read private conversation
        tok_c, _, _ = self._signup("زائر ثالث", "visitor@texlink.eg", "متجر الأمل", "buyer")
        self.assertEqual(self.client.get(f"/api/v4/messages/conversations/{conv_id}", headers=self._h(tok_c)).status_code, 404)

        # Gate 5: Directory & Market Discovery
        d = self.client.get("/api/v4/directory?q=ميلتون")
        self.assertEqual(d.status_code, 200)
        self.assertGreaterEqual(d.json()["counts"]["professionals"], 1)
        mk = self.client.get("/api/v4/market/discover?q=ميلتون")
        self.assertEqual(mk.status_code, 200)
        self.assertGreaterEqual(len(mk.json()["products"]), 1)

        # Gate 7: Groups
        grp = self.client.post("/api/v4/groups", json={"name": "ملتقى مصنعي الهوديز", "category": "manufacturing", "description": "نقاشات التصنيع"}, headers=self._h(tok_a))
        self.assertEqual(grp.status_code, 201)
        gid = grp.json()["id"]
        self.assertEqual(self.client.post(f"/api/v4/groups/{gid}/join", headers=self._h(tok_b)).json()["status"], "active")

        # Industry Media (member submits -> admin approves)
        art = self.client.post(
            "/api/v4/media/articles",
            json={"title": "دليل اختيار الميلتون في الشتاء", "content": "محتوى تقني متكامل يشرح مواصفات الجرام والتركيب ومعدل الفرد.", "category": "report"},
            headers=self._h(tok_a),
        )
        self.assertEqual(art.status_code, 201)
        aid = art.json()["id"]
        self.assertEqual(art.json()["status"], "pending_review")
        self.assertEqual(self.client.put(f"/api/v4/media/articles/{aid}/moderate", json={"status": "published", "is_featured": True}, headers=self._h(admin_tok)).status_code, 200)
        self.assertEqual(self.client.get(f"/api/v4/media/articles/{aid}").json()["views_count"], 1)

        # Academy (course + lesson + enroll + complete -> verifiable certificate)
        course = self.client.post("/api/v4/academy/courses", json={"title": "دورة فحص جودة الملابس", "category": "quality", "level": "beginner"}, headers=self._h(admin_tok))
        self.assertEqual(course.status_code, 201)
        course_id = course.json()["id"]
        lesson = self.client.post(f"/api/v4/academy/courses/{course_id}/lessons", json={"title": "معايير القياس", "content": "شرح تفصيلي لجدول المقاسات ونسب التسامح."}, headers=self._h(admin_tok))
        self.assertEqual(lesson.status_code, 201)
        lid = lesson.json()["id"]
        self.assertEqual(self.client.post(f"/api/v4/academy/courses/{course_id}/enroll", headers=self._h(tok_a)).status_code, 200)
        comp = self.client.post(f"/api/v4/academy/courses/{course_id}/lessons/{lid}/complete", headers=self._h(tok_a)).json()
        self.assertEqual(comp["progress_pct"], 100)
        self.assertTrue(comp["certificate_code"].startswith("TXA-"))

        # AI Discovery (honest local matcher)
        ai = self.client.get("/api/v4/ai/discover?q=أريد قماش ميلتون")
        self.assertEqual(ai.status_code, 200)
        self.assertEqual(ai.json()["intent_detected"], "sourcing")
        self.assertGreaterEqual(ai.json()["total"], 1)

        # Verification Center & Admin approval
        vr = self.client.post("/api/v4/verification/requests", json={"subject_type": "org", "subject_id": org_b, "tier": "business", "notes": "سجل تجاري رقم 12345"}, headers=self._h(tok_b))
        self.assertEqual(vr.status_code, 201)
        vid = vr.json()["id"]
        # Non-admin blocked
        self.assertEqual(self.client.put(f"/api/v4/verification/admin/requests/{vid}", json={"status": "approved"}, headers=self._h(tok_a)).status_code, 403)
        # Admin approves -> org becomes verified
        self.assertEqual(self.client.put(f"/api/v4/verification/admin/requests/{vid}", json={"status": "approved"}, headers=self._h(admin_tok)).status_code, 200)

        # Advertising (create -> admin activate -> serve impression -> click)
        ad = self.client.post("/api/v4/ads", json={"title": "حملة الشتاء", "headline": "خصم على أثواب الميلتون", "placement": "feed", "budget_egp": 2500}, headers=self._h(tok_b))
        self.assertEqual(ad.status_code, 201)
        ad_id = ad.json()["id"]
        self.assertEqual(self.client.put(f"/api/v4/ads/{ad_id}/status", json={"status": "active"}, headers=self._h(admin_tok)).status_code, 200)
        served = self.client.get("/api/v4/ads/serve?placement=feed")
        self.assertEqual(len(served.json()["items"]), 1)
        self.assertTrue(self.client.post(f"/api/v4/ads/{ad_id}/click").json()["ok"])

        # Gate 6: Admin overview & RBAC
        self.assertEqual(self.client.get("/api/v4/admin/overview", headers=self._h(tok_a)).status_code, 403)
        ov = self.client.get("/api/v4/admin/overview", headers=self._h(admin_tok))
        self.assertEqual(ov.status_code, 200)
        m = ov.json()["metrics"]
        self.assertEqual(m["academy_certificates"], 1)
        self.assertEqual(m["ads_active"], 1)
        self.assertEqual(ov.json()["ads_summary"]["impressions"], 1)
        self.assertEqual(ov.json()["ads_summary"]["clicks"], 1)

        # ---- Master Product Vision Systems (Events, Polls, Inquiries, Services, Search, Moderation, Blocks, Preferences, PWA/SEO) ----
        # Events
        ev = self.client.post(
            "/api/v4/events",
            json={"title": "معرض الأقمشة المصرية 2027", "event_type": "exhibition", "mode": "offline", "start_datetime": "2027-03-10 10:00", "capacity": 2},
            headers=self._h(tok_a),
        )
        self.assertEqual(ev.status_code, 201, ev.text)
        ev_id = ev.json()["id"]
        self.assertEqual(self.client.post(f"/api/v4/events/{ev_id}/register", headers=self._h(tok_b)).status_code, 200)
        self.assertEqual(self.client.get(f"/api/v4/events/{ev_id}", headers=self._h(tok_b)).json()["registered_count"], 1)
        self.assertEqual(self.client.delete(f"/api/v4/events/{ev_id}/register", headers=self._h(tok_b)).status_code, 200)

        # Polls
        poll = self.client.post("/api/v4/polls", json={"question": "أفضل خامة للهودي؟", "options": ["ميلتون", "فرينش تيري"]}, headers=self._h(tok_a))
        self.assertEqual(poll.status_code, 201, poll.text)
        poll_id = poll.json()["poll_id"]
        poll_post_id = poll.json()["post_id"]
        opts = self.client.get(f"/api/v4/social/posts/{poll_post_id}/poll").json()["options"]
        vote = self.client.post(f"/api/v4/polls/{poll_id}/vote", json={"option_id": opts[0]["id"]}, headers=self._h(tok_b))
        self.assertEqual(vote.status_code, 200)
        self.assertEqual(vote.json()["total_votes"], 1)
        # Duplicate vote blocked
        self.assertEqual(self.client.post(f"/api/v4/polls/{poll_id}/vote", json={"option_id": opts[1]["id"]}, headers=self._h(tok_b)).status_code, 409)

        # Services & Business Inquiries (discovery-only)
        srv = self.client.post("/api/v4/services", json={"service_name": "تطريز كمبيوتر حديث", "service_type": "embroidery", "governorate": "القاهرة"}, headers=self._h(tok_b))
        self.assertEqual(srv.status_code, 201, srv.text)
        inq = self.client.post("/api/v4/inquiries", json={"target_org_id": org_b, "listing_type": "service", "listing_id": srv.json()["id"], "subject": "استفسار تطريز", "message": "هل يتوفر تطريز شعارات بكميات؟"}, headers=self._h(tok_a))
        self.assertEqual(inq.status_code, 201, inq.text)
        inq_id = inq.json()["id"]
        self.assertGreaterEqual(len(self.client.get("/api/v4/inquiries/inbox", headers=self._h(tok_b)).json()), 1)
        self.assertEqual(self.client.put(f"/api/v4/inquiries/{inq_id}/reply", json={"status": "replied", "reply_text": "نعم متوفر"}, headers=self._h(tok_b)).status_code, 200)

        # Unified Search across all 9 entity types
        srch = self.client.get("/api/v4/search?q=ميلتون&type=all")
        self.assertEqual(srch.status_code, 200)
        self.assertGreaterEqual(srch.json()["total"], 1)
        self.assertIn("events", srch.json()["results"])
        self.assertIn("services", srch.json()["results"])

        # Reports & Moderation + Admin User Status
        rep = self.client.post("/api/v4/reports", json={"target_type": "post", "target_id": pid, "reason": "سبام تجريبي"}, headers=self._h(tok_c))
        self.assertEqual(rep.status_code, 201)
        rep_id = rep.json()["id"]
        self.assertEqual(self.client.get("/api/v4/admin/reports", headers=self._h(tok_a)).status_code, 403)
        self.assertEqual(self.client.put(f"/api/v4/admin/reports/{rep_id}", json={"status": "action_taken", "hide_target": True}, headers=self._h(admin_tok)).json()["action_taken"], "post_hidden")

        # Block user
        self.assertEqual(self.client.post("/api/v4/blocks", json={"blocked_user_id": uid_b}, headers=self._h(tok_c)).status_code, 201)
        self.assertEqual(len(self.client.get("/api/v4/blocks", headers=self._h(tok_c)).json()), 1)
        self.assertEqual(self.client.delete(f"/api/v4/blocks/{uid_b}", headers=self._h(tok_c)).status_code, 200)

        # Onboarding & Privacy Preferences + Company Dashboard
        self.assertEqual(self.client.put("/api/v4/settings/preferences", json={"language": "en", "interests": ["التصنيع"], "onboarding_completed": True}, headers=self._h(tok_a)).json()["language"], "en")
        self.assertTrue(self.client.get("/api/v4/company/dashboard", headers=self._h(tok_b)).json()["has_company"])

        # PWA & SEO endpoints
        self.assertEqual(self.client.get("/manifest.webmanifest").status_code, 200)
        self.assertEqual(self.client.get("/sw.js").status_code, 200)
        self.assertEqual(self.client.get("/robots.txt").status_code, 200)
        sm = self.client.get("/sitemap.xml")
        self.assertEqual(sm.status_code, 200)
        self.assertIn("<urlset", sm.text)
