"""TEXLINK Conversion Engineering, Order Request Engine, A/B Testing & Analytics Tests.

Covers:
- Guest manufacturing order request submission (no auth required) -> stored in service_requests
- Egyptian WhatsApp validation & normalization (01x and +201x)
- Quantity / missing fields validation
- Image attachment magic bytes, extension, size limits, and admin_only isolation
- Honeypot anti-spam rejection & idempotency duplicate prevention
- Rate limiting on /api/public/order-requests
- Privacy/RLS: guest & regular user cannot read orders or download admin_only attachments
- Admin can view orders, WhatsApp number, variant, UTMs, and attachment link
- Analytics events (page_view, cta_click, form_start, form_submit), dedupe, zero PII leakage
- SSR Hero conversion copy, How It Works, removed stat counters, viewport zoom preserved
- Social feed returns author_platform_role & supports orders/factories/materials filters
"""

import io
import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from app.config import settings
from app.database import get_db, init_db
from app.main import app, _RATE_BUCKETS
from app.security import hash_password

# Minimal valid 1x1 PNG bytes
_VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class TestTexlinkConversion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_up = settings.UPLOAD_DIR
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        cls._tmp_dir = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp_dir.name, "test_conv.db")
        settings.UPLOAD_DIR = Path(cls._tmp_dir.name) / "uploads"
        settings.RATE_LIMIT_ENABLED = False
        _RATE_BUCKETS.clear()
        init_db()
        cls.client = TestClient(app)
        cls.pw = "ConvStrong#2026"
        with get_db() as db:
            db.execute(
                "INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active) VALUES ('Conv Admin', 'cadmin@texlink.eg', ?, 'admin', 'super_admin', 1, 1)",
                (hash_password(cls.pw),),
            )
            db.execute(
                "INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active) VALUES ('Regular User', 'creg@texlink.eg', ?, 'user', 'regular_user', 1, 1)",
                (hash_password(cls.pw),),
            )

    @classmethod
    def tearDownClass(cls):
        settings.DB_PATH = cls._orig_db
        settings.UPLOAD_DIR = cls._orig_up
        settings.RATE_LIMIT_ENABLED = cls._orig_rl
        _RATE_BUCKETS.clear()
        cls._tmp_dir.cleanup()

    def _login(self, email: str) -> str:
        self.client.cookies.clear()
        r = self.client.post("/api/auth/login", json={"email": email, "password": self.pw})
        self.assertEqual(r.status_code, 200, r.text)
        self.client.cookies.clear()
        return r.json()["access_token"]

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_01_ssr_hero_how_it_works_and_viewport(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("البيئة الصناعية الرقمية التي تجمع أطراف صناعة الملابس في مكان واحد", html)
        self.assertIn("ابعت طلب تصنيع مجاناً", html)
        self.assertIn("الربط الصناعي", html)
        self.assertIn("الفرص التجارية", html)
        self.assertIn("العمليات الصناعية", html)
        self.assertIn("TEXLINK Intelligence", html)
        self.assertIn("مكانك ودورك داخل TEXLINK", html)
        self.assertNotIn("maximum-scale=1.0", html)
        # Old landing stat counters removed from homepage
        self.assertNotIn("hero-metrics", html)
        self.assertIn("v4_conversion.js", html)

    def test_02_guest_order_submission_normalization_idempotency_and_privacy(self):
        self.client.cookies.clear()
        r = self.client.post(
            "/api/public/order-requests",
            data={
                "product_type": "هودي أوفر سايز",
                "quantity": "350",
                "delivery_date": "2027-02-01",
                "whatsapp_number": "01012345678",
                "notes": "ميلتون قطن 340 جم",
                "website": "",
                "idempotency_key": "idem-conv-001",
                "ab_variant": "B",
                "utm_source": "facebook",
                "utm_campaign": "winter_hoodies",
                "utm_content": "video_ad_1",
                "visitor_id": "v_test_anon_1",
            },
            files={"attachment": ("sample.png", io.BytesIO(_VALID_PNG), "image/png")},
        )
        self.assertEqual(r.status_code, 201, r.text)
        data = r.json()
        self.assertTrue(data["request_number"].startswith("SRV-"))
        self.assertTrue(data["has_attachment"])
        self.assertEqual(data["variant"], "B")
        order_id = data["id"]

        # Duplicate submit with same idempotency_key returns existing order without duplicating
        dup = self.client.post(
            "/api/public/order-requests",
            data={
                "product_type": "هودي أوفر سايز",
                "quantity": "350",
                "delivery_date": "2027-02-01",
                "whatsapp_number": "01012345678",
                "idempotency_key": "idem-conv-001",
            },
        )
        self.assertEqual(dup.status_code, 201, dup.text)
        self.assertTrue(dup.json().get("duplicate"))
        self.assertEqual(dup.json()["id"], order_id)

        # +20 format normalized cleanly
        r2 = self.client.post(
            "/api/public/order-requests",
            data={
                "product_type": "تيشيرت قطن",
                "quantity": "500",
                "delivery_date": "2027-02-15",
                "whatsapp_number": "+201298765432",
                "idempotency_key": "idem-conv-002",
                "ab_variant": "A",
            },
        )
        self.assertEqual(r2.status_code, 201, r2.text)

        # Guest & regular user CANNOT list orders or download admin_only attachment
        self.assertEqual(self.client.get("/api/institutional/service-requests").status_code, 401)
        user_tok = self._login("creg@texlink.eg")
        user_orders = self.client.get("/api/institutional/service-requests", headers=self._h(user_tok)).json()
        self.assertEqual(len(user_orders), 0)

        # Admin CAN see order, normalized WhatsApp, variant, UTMs, and download attachment
        admin_tok = self._login("cadmin@texlink.eg")
        admin_orders = self.client.get("/api/institutional/service-requests?business_unit=manufacturing_ops", headers=self._h(admin_tok)).json()
        o1 = next(x for x in admin_orders if x["id"] == order_id)
        self.assertEqual(o1["contact_phone"], "+201012345678")
        self.assertEqual(o1["contact_email"], "")
        self.assertEqual(o1["ab_variant"], "B")
        self.assertEqual(o1["utm_source"], "facebook")
        self.assertEqual(o1["utm_campaign"], "winter_hoodies")
        self.assertEqual(o1["utm_content"], "video_ad_1")
        self.assertTrue(o1["attachment_url"].startswith("/api/documents/"))

        # Regular user & anonymous blocked from downloading admin_only attachment
        self.client.cookies.clear()
        self.assertEqual(self.client.get(o1["attachment_url"]).status_code, 401)
        self.assertEqual(self.client.get(o1["attachment_url"], headers=self._h(user_tok)).status_code, 403)
        self.assertEqual(self.client.get(o1["attachment_url"], headers=self._h(admin_tok)).status_code, 200)

        # Zero WhatsApp number leaked in analytics_events!
        with get_db() as db:
            ev_rows = db.execute("SELECT meta_json FROM analytics_events").fetchall()
            joined = " ".join(r["meta_json"] for r in ev_rows)
            self.assertNotIn("01012345678", joined)
            self.assertNotIn("1298765432", joined)

    def test_03_validation_honeypot_bad_image_and_rate_limit(self):
        self.client.cookies.clear()
        # Invalid WhatsApp
        r_wa = self.client.post("/api/public/order-requests", data={"product_type": "قميص", "quantity": "100", "delivery_date": "2027-03-01", "whatsapp_number": "12345"})
        self.assertEqual(r_wa.status_code, 422)
        # Invalid quantity
        r_qty = self.client.post("/api/public/order-requests", data={"product_type": "قميص", "quantity": "0", "delivery_date": "2027-03-01", "whatsapp_number": "01012345678"})
        self.assertEqual(r_qty.status_code, 422)
        # Honeypot filled
        r_hp = self.client.post("/api/public/order-requests", data={"product_type": "قميص", "quantity": "100", "delivery_date": "2027-03-01", "whatsapp_number": "01012345678", "website": "http://spam.example"})
        self.assertEqual(r_hp.status_code, 400)
        # Disallowed file extension
        r_ext = self.client.post(
            "/api/public/order-requests",
            data={"product_type": "قميص", "quantity": "100", "delivery_date": "2027-03-01", "whatsapp_number": "01012345678"},
            files={"attachment": ("evil.html", io.BytesIO(b"<script>alert(1)</script>"), "text/html")},
        )
        self.assertEqual(r_ext.status_code, 400)
        # Fake PNG magic bytes
        r_magic = self.client.post(
            "/api/public/order-requests",
            data={"product_type": "قميص", "quantity": "100", "delivery_date": "2027-03-01", "whatsapp_number": "01012345678"},
            files={"attachment": ("fake.png", io.BytesIO(b"NOT_A_PNG"), "image/png")},
        )
        self.assertEqual(r_magic.status_code, 400)
        # Oversized image (> 5MB)
        r_big = self.client.post(
            "/api/public/order-requests",
            data={"product_type": "قميص", "quantity": "100", "delivery_date": "2027-03-01", "whatsapp_number": "01012345678"},
            files={"attachment": ("big.png", io.BytesIO(_VALID_PNG + b"0" * (5 * 1024 * 1024 + 10)), "image/png")},
        )
        self.assertEqual(r_big.status_code, 413)

        # Rate limit enforcement
        _RATE_BUCKETS.clear()
        settings.RATE_LIMIT_ENABLED = True
        try:
            statuses = [
                self.client.post(
                    "/api/public/order-requests",
                    data={"product_type": "قميص", "quantity": "10", "delivery_date": "2027-03-01", "whatsapp_number": "01000000001", "website": "bot"},
                ).status_code
                for _ in range(12)
            ]
            self.assertIn(429, statuses)
        finally:
            settings.RATE_LIMIT_ENABLED = False
            _RATE_BUCKETS.clear()

    def test_04_analytics_dedupe_pii_strip_and_feed_filters(self):
        self.client.cookies.clear()
        # First event accepted
        e1 = self.client.post(
            "/api/public/analytics/event",
            json={
                "event_name": "cta_click",
                "variant": "A",
                "utm_source": "tiktok",
                "utm_campaign": "launch",
                "utm_content": "01012345678",  # PII must be stripped!
                "visitor_id": "v_anon_99",
                "dedupe_key": "hero_1",
            },
        )
        self.assertEqual(e1.status_code, 201)
        self.assertFalse(e1.json()["deduped"])

        # Duplicate within window deduped
        e2 = self.client.post(
            "/api/public/analytics/event",
            json={"event_name": "cta_click", "variant": "A", "visitor_id": "v_anon_99", "dedupe_key": "hero_1"},
        )
        self.assertEqual(e2.status_code, 201)
        self.assertTrue(e2.json()["deduped"])

        with get_db() as db:
            row = db.execute("SELECT meta_json FROM analytics_events WHERE event_name = 'cta_click' ORDER BY id DESC LIMIT 1").fetchone()
            self.assertNotIn("01012345678", row["meta_json"])

        # Social feed returns author_platform_role & supports feed_filter
        admin_tok = self._login("cadmin@texlink.eg")
        self.client.post("/api/v4/social/posts", json={"post_type": "rfq", "content": "مطلوب تصنيع 200 هودي", "tags": "طلب_تصنيع"}, headers=self._h(admin_tok))
        feed_orders = self.client.get("/api/v4/social/feed?feed_filter=orders").json()["items"]
        self.assertGreaterEqual(len(feed_orders), 1)
        self.assertEqual(feed_orders[0]["author_platform_role"], "admin")
