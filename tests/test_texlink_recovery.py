"""TEXLINK Website Accessibility, Reliability, SEO & Performance Recovery Tests."""

import os
import tempfile
import unittest
from fastapi.testclient import TestClient
from app.config import settings
from app.database import init_db
from app.main import app


class TestTexlinkRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._tmp_dir = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp_dir.name, "test_recovery.db")
        init_db()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        settings.DB_PATH = cls._orig_db
        cls._tmp_dir.cleanup()

    def test_01_direct_public_routes_return_200_with_seo_and_a11y(self):
        routes = [
            "/", "/feed", "/directory", "/market", "/groups", "/media",
            "/academy", "/events", "/ai", "/search", "/join", "/join/factory-owners",
            "/company/1",
        ]
        for path in routes:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, f"{path} returned {r.status_code}")
            html = r.text
            self.assertIn('rel="canonical"', html, f"missing canonical on {path}")
            self.assertIn('property="og:url"', html, f"missing og:url on {path}")
            self.assertIn('name="twitter:card"', html, f"missing twitter:card on {path}")
            self.assertIn('class="skip-link"', html, f"missing skip-link on {path}")
            self.assertIn('<footer class="v4-footer"', html, f"missing footer on {path}")
            self.assertIn('<noscript>', html, f"missing noscript on {path}")
            self.assertNotIn("maximum-scale=1.0", html)
            self.assertIn('/static/js/v4_shell.js?v=4.8" defer', html)

        # Distinct titles for key public routes
        self.assertIn("الدليل الصناعي", self.client.get("/directory").text)
        self.assertIn("الموجز المهني", self.client.get("/feed").text)
        self.assertIn("السوق والمنتجات", self.client.get("/market").text)

    def test_02_favicon_robots_sitemap_and_sw(self):
        for ico in ("/favicon.ico", "/favicon.svg"):
            r = self.client.get(ico)
            self.assertEqual(r.status_code, 200)
            self.assertIn("image/svg+xml", r.headers.get("content-type", ""))
            self.assertIn("max-age=", r.headers.get("cache-control", ""))

        rb = self.client.get("/robots.txt")
        self.assertEqual(rb.status_code, 200)
        self.assertIn("Disallow: /api/", rb.text)
        self.assertIn("Disallow: /admin", rb.text)
        self.assertRegex(rb.text, r"Sitemap: https?://.+/sitemap\.xml")

        sm = self.client.get("/sitemap.xml")
        self.assertEqual(sm.status_code, 200)
        self.assertIn("<urlset", sm.text)
        self.assertNotIn("#", sm.text)
        self.assertIn("/directory</loc>", sm.text)
        self.assertIn("/market</loc>", sm.text)
        self.assertIn("/feed</loc>", sm.text)

        sw = self.client.get("/sw.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("v=4.8", sw.text)
        self.assertIn("/api/", sw.text)

    def test_03_caching_gzip_and_security_preserved(self):
        css = self.client.get("/static/css/v4.css?v=4.8", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(css.status_code, 200)
        self.assertIn("immutable", css.headers.get("cache-control", ""))
        self.assertIn("max-age=31536000", css.headers.get("cache-control", ""))

        # GZip header check (TestClient decompresses automatically when reading .text)
        self.assertIn("gzip", css.headers.get("content-encoding", ""))

        # Security controls still block unauthorized access
        self.assertEqual(self.client.get("/api/v4/admin/overview").status_code, 401)
        self.assertEqual(self.client.get("/api/institutional/service-requests").status_code, 401)
