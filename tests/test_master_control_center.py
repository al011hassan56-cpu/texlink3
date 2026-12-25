import os
import sqlite3
import tempfile
import unittest
from fastapi.testclient import TestClient
from app.config import settings
from app.database import get_db, init_db
from app.security import hash_password


class TestMasterControlCenter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db = settings.DB_PATH
        cls._orig_rl = settings.RATE_LIMIT_ENABLED
        cls._tmp_dir = tempfile.TemporaryDirectory()
        settings.DB_PATH = os.path.join(cls._tmp_dir.name, "test_master.db")
        settings.RATE_LIMIT_ENABLED = False
        init_db()

        from app.main import app
        cls.client = TestClient(app)

        cls.pw = "MasterTest#2026"
        with get_db() as db:
            pw_hash = hash_password(cls.pw)
            db.execute(
                "INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active) VALUES (?, ?, ?, 'admin', 'super_admin', 1, 1)",
                ("Master Admin", "texlink108@gmail.com", pw_hash),
            )
            db.execute(
                "INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active) VALUES (?, ?, ?, 'admin', 'admin', 1, 1)",
                ("Other Admin", "otheradmin@texlink.eg", pw_hash),
            )
            cur_u = db.execute(
                "INSERT INTO users (full_name, email, password_hash, platform_role, account_type, is_verified, is_active) VALUES (?, ?, ?, 'user', 'regular_user', 1, 1)",
                ("Regular Investor", "investor@texlink.eg", pw_hash),
            )
            db.execute(
                "INSERT INTO organizations (name, slug, org_type, governorate, verification_status, is_active, created_by) VALUES ('Delta Factory', 'delta-factory-master-test', 'factory', 'القاهرة', 'verified', 1, ?)",
                (cur_u.lastrowid,),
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

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_01_strict_master_admin_authorization(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/master/overview").status_code, 401)
        user_tok = self._login("investor@texlink.eg")
        other_admin_tok = self._login("otheradmin@texlink.eg")
        master_tok = self._login("texlink108@gmail.com")

        self.assertEqual(self.client.get("/api/master/overview", headers=self._h(user_tok)).status_code, 403)
        self.assertEqual(self.client.get("/api/master/overview", headers=self._h(other_admin_tok)).status_code, 403)
        r_ok = self.client.get("/api/master/overview", headers=self._h(master_tok))
        self.assertEqual(r_ok.status_code, 200, r_ok.text)
        self.assertEqual(r_ok.json()["environment"], "DEMO")

    def test_02_order_milestone_pricing_wallet_trade_settlement_and_immutability(self):
        master_tok = self._login("texlink108@gmail.com")
        h = self._h(master_tok)

        with get_db() as db:
            inv_id = db.execute("SELECT id FROM users WHERE email = 'investor@texlink.eg'").fetchone()["id"]
            fac_id = db.execute("SELECT id FROM organizations WHERE org_type = 'factory'").fetchone()["id"]

        # Create demo order listing
        cr = self.client.post(
            "/api/master/orders",
            json={
                "ticker": "TX-DEMO1",
                "title": "تشغيلة تيشيرتات تجريبية",
                "factory_org_id": fac_id,
                "financing_target": 10000,
                "total_units": 100,
                "initial_unit_price": 100,
                "target_unit_price": 140,
                "estimated_cost": 8000,
                "financing_open": True,
            },
            headers=h,
        )
        self.assertEqual(cr.status_code, 201, cr.text)
        lid = cr.json()["id"]

        # Add milestone (must NOT change price before approval!)
        ms = self.client.post("/api/master/milestones", json={"listing_id": lid, "title": "القص", "weight_pct": 25}, headers=h)
        self.assertEqual(ms.status_code, 201)
        mid = ms.json()["id"]
        self.assertEqual(self.client.get(f"/api/master/orders/{lid}", headers=h).json()["order"]["current_unit_price"], 100)

        # Switch to automatic mode & approve milestone -> price increases +10 (25% of 40)
        self.client.put("/api/master/pricing/config", json={"pricing_mode": "automatic", "market_open": True, "reason": "test auto"}, headers=h)
        rev = self.client.post(f"/api/master/milestones/{mid}/review", json={"decision": "approved", "reason": "مكتمل"}, headers=h)
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(self.client.get(f"/api/master/orders/{lid}", headers=h).json()["order"]["current_unit_price"], 110)

        # Grant wallet balance & activate trading
        self.assertEqual(self.client.post(f"/api/master/wallets/{inv_id}/adjust", json={"entry_type": "opening_grant", "amount": 5000, "reason": "رصيد افتتاحي"}, headers=h).status_code, 200)
        self.assertEqual(self.client.post(f"/api/master/market/{lid}/trading-status", json={"trading_status": "active", "reason": "فتح التداول"}, headers=h).status_code, 200)

        # Pending buy -> cancel releases reserved cash
        tr1 = self.client.post("/api/master/trades", json={"user_id": inv_id, "listing_id": lid, "side": "buy", "quantity": 10, "price": 100, "execute_now": False}, headers=h)
        self.assertEqual(tr1.status_code, 201)
        self.assertEqual(self.client.post(f"/api/master/trades/{tr1.json()['id']}/cancel", json={"reason": "إلغاء"}, headers=h).status_code, 200)
        self.assertEqual(self.client.get(f"/api/master/wallets/{inv_id}", headers=h).json()["wallet"]["reserved_cash"], 0)

        # Execute buy trade
        tr2 = self.client.post("/api/master/trades", json={"user_id": inv_id, "listing_id": lid, "side": "buy", "quantity": 10, "price": 100, "execute_now": True}, headers=h)
        self.assertEqual(tr2.status_code, 201)
        exec_tid = tr2.json()["id"]

        # Suspend trading without deleting records
        self.assertEqual(self.client.post(f"/api/master/market/{lid}/trading-status", json={"trading_status": "trading_suspended", "reason": "مراجعة"}, headers=h).status_code, 200)
        self.assertEqual(self.client.post("/api/master/trades", json={"user_id": inv_id, "listing_id": lid, "side": "buy", "quantity": 1, "price": 100}, headers=h).status_code, 400)

        # Trigger immutability checks directly on SQLite!
        with get_db() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM demo_ledger")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE demo_ledger SET amount = 0")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM demo_trades WHERE id = ?", (exec_tid,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM master_audit_logs")

        # Isolated Simulation Lab (must NOT change real wallets/orders!)
        wallets_before = self.client.get("/api/master/wallets", headers=h).json()
        sim = self.client.post("/api/master/simulation-lab", json={"scenario_key": "raw_material_surge", "financing_amount": 10000, "expected_revenue": 14000, "estimated_cost": 10000}, headers=h)
        self.assertEqual(sim.status_code, 200)
        self.assertTrue(sim.json()["results"]["isolated"])
        self.assertEqual(self.client.get("/api/master/wallets", headers=h).json(), wallets_before)

        # Settlement preview & approve
        self.client.put(f"/api/master/orders/{lid}", json={"collected_amount": 12000, "actual_cost": 8500}, headers=h)
        prev = self.client.post(f"/api/master/settlements/{lid}/preview", headers=h)
        self.assertEqual(prev.status_code, 200)
        self.assertEqual(self.client.post(f"/api/master/settlements/{lid}/approve", json={"notes": "اعتماد التسوية"}, headers=h).status_code, 200)

        # Reports export (CSV + XLS with UTF-8 BOM)
        csv_r = self.client.get("/api/master/reports/orders?format=csv", headers=h)
        self.assertEqual(csv_r.status_code, 200)
        self.assertIn("TX-DEMO1", csv_r.text)
        xls_r = self.client.get("/api/master/reports/settlements?format=xls", headers=h)
        self.assertEqual(xls_r.status_code, 200)
