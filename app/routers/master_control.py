"""TEXLINK Master Control Center (/api/master/*).

Strictly restricted to the Primary Master Admin (`texlink108@gmail.com`).
Unifies DEMO Order Financing, Production Milestones, Dynamic Order Market,
Pricing Engine, Demo Wallet, Immutable Demo Ledger, Trade Management,
Risk Center, Settlement Center, Isolated Simulation Lab, Users & Factories,
Reports (CSV/XLS), Immutable Audit Logs, and System Settings.

ALL financial figures are strictly DEMO simulation records — zero real money transfers.
"""

import csv
import io
import json
import secrets
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import require_master_admin

router = APIRouter(prefix="/api/master", tags=["TEXLINK Master Control Center"])


# --- Helpers ---
def _safe_csv_cell(val) -> str:
    if val is None:
        return ""
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _master_audit(
    db,
    admin: dict,
    action: str,
    entity_type: str,
    entity_id: str | int = "",
    before: dict | None = None,
    after: dict | None = None,
    reason: str = "",
    approved: bool = True,
) -> None:
    db.execute(
        """
        INSERT INTO master_audit_logs
            (actor_id, actor_email, action, entity_type, entity_id, before_json, after_json, reason, approved, is_demo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """,
        (
            admin["id"],
            admin["email"],
            action,
            entity_type,
            str(entity_id),
            json.dumps(before or {}, ensure_ascii=False, default=str),
            json.dumps(after or {}, ensure_ascii=False, default=str),
            reason.strip(),
            1 if approved else 0,
        ),
    )


def _ensure_wallet(db, user_id: int) -> dict:
    row = db.execute("SELECT * FROM demo_wallets WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        db.execute("INSERT INTO demo_wallets (user_id, demo_cash_balance, reserved_cash, realized_pnl, is_demo) VALUES (?, 0, 0, 0, 1)", (user_id,))
        row = db.execute("SELECT * FROM demo_wallets WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row)


def _get_market_settings(db) -> dict:
    row = db.execute("SELECT * FROM demo_market_settings WHERE id = 1").fetchone()
    if not row:
        db.execute("INSERT OR IGNORE INTO demo_market_settings (id) VALUES (1)")
        row = db.execute("SELECT * FROM demo_market_settings WHERE id = 1").fetchone()
    return dict(row)


def _clamp_price(initial_price: float, proposed_price: float, cfg: dict) -> float:
    max_price = round(initial_price * (1.0 + float(cfg["max_upside_pct"]) / 100.0), 2)
    min_price = round(max(0.01, initial_price * (1.0 - float(cfg["max_downside_pct"]) / 100.0)), 2)
    return round(min(max_price, max(min_price, proposed_price)), 2)


def _apply_price_change(db, listing_id: int, new_price: float, mode: str, reason: str, admin: dict, force_apply: bool = False) -> dict:
    listing = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (listing_id,)).fetchone()
    if not listing:
        raise HTTPException(status_code=404, detail="الأوردر غير موجود")
    cfg = _get_market_settings(db)
    old_price = float(listing["current_unit_price"])
    clamped = _clamp_price(float(listing["initial_unit_price"]), new_price, cfg)
    should_apply = force_apply or mode == "automatic"
    if should_apply:
        high = max(float(listing["high_price"]), clamped)
        low = min(float(listing["low_price"]), clamped)
        db.execute(
            """
            UPDATE demo_order_listings
            SET current_unit_price = ?, high_price = ?, low_price = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (clamped, high, low, listing_id),
        )
        cur = db.execute(
            """
            INSERT INTO demo_price_changes (listing_id, old_price, new_price, mode, status, reason, actor_id, approved_by, decided_at)
            VALUES (?, ?, ?, ?, 'applied', ?, ?, ?, datetime('now'))
            """,
            (listing_id, old_price, clamped, mode, reason, admin["id"], admin["id"]),
        )
        _master_audit(db, admin, "PRICE_UPDATED", "demo_order_listing", listing_id, {"price": old_price}, {"price": clamped}, reason, True)
        return {"id": cur.lastrowid, "status": "applied", "old_price": old_price, "new_price": clamped}
    else:
        cur = db.execute(
            """
            INSERT INTO demo_price_changes (listing_id, old_price, new_price, mode, status, reason, actor_id)
            VALUES (?, ?, ?, 'manual', 'pending_review', ?, ?)
            """,
            (listing_id, old_price, clamped, reason, admin["id"]),
        )
        _master_audit(db, admin, "PRICE_CHANGE_PROPOSED", "demo_order_listing", listing_id, {"price": old_price}, {"proposed_price": clamped}, reason, False)
        return {"id": cur.lastrowid, "status": "pending_review", "old_price": old_price, "proposed_price": clamped}


# --- Pydantic Schemas ---
class DemoOrderCreate(BaseModel):
    order_id: Optional[int] = None
    ticker: str = Field(..., min_length=2, max_length=24)
    title: str = Field(..., min_length=3, max_length=200)
    factory_org_id: Optional[int] = None
    product_specs: str = ""
    image_url: str = ""
    financing_target: float = Field(..., ge=0)
    total_units: int = Field(..., gt=0)
    initial_unit_price: float = Field(..., gt=0)
    target_unit_price: float = Field(..., gt=0)
    platform_fee_rate: float = Field(default=0.025, ge=0, le=0.5)
    estimated_cost: float = Field(default=0, ge=0)
    start_date: str = ""
    end_date: str = ""
    financing_open: bool = False
    is_visible: bool = True


class DemoOrderUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    factory_org_id: Optional[int] = None
    product_specs: Optional[str] = None
    image_url: Optional[str] = None
    financing_target: Optional[float] = Field(default=None, ge=0)
    target_unit_price: Optional[float] = Field(default=None, gt=0)
    platform_fee_rate: Optional[float] = Field(default=None, ge=0, le=0.5)
    estimated_cost: Optional[float] = Field(default=None, ge=0)
    actual_cost: Optional[float] = Field(default=None, ge=0)
    collected_amount: Optional[float] = Field(default=None, ge=0)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    order_state: Optional[Literal["draft", "open_financing", "in_production", "delayed", "defaulted", "delivered", "settled", "archived"]] = None
    is_visible: Optional[bool] = None
    reason: str = Field(default="تحديث إداري", max_length=500)


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(..., min_length=2, max_length=500)


class MilestoneCreate(BaseModel):
    listing_id: int
    title: str = Field(..., min_length=2, max_length=160)
    weight_pct: float = Field(..., ge=0, le=100)
    due_date: str = ""
    proof_url: str = ""
    proof_notes: str = ""


class MilestoneReview(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(..., min_length=2, max_length=500)


class MilestoneDelay(BaseModel):
    delay_days: int = Field(..., ge=1)
    delay_reason: str = Field(..., min_length=2, max_length=500)


class MarketSettingsUpdate(BaseModel):
    market_open: Optional[bool] = None
    pricing_mode: Optional[Literal["automatic", "manual"]] = None
    default_platform_fee_rate: Optional[float] = Field(default=None, ge=0, le=0.5)
    default_trading_fee_rate: Optional[float] = Field(default=None, ge=0, le=0.2)
    max_upside_pct: Optional[float] = Field(default=None, ge=0, le=500)
    max_downside_pct: Optional[float] = Field(default=None, ge=0, le=99)
    delay_impact_pct: Optional[float] = None
    cost_overrun_impact_pct: Optional[float] = None
    completion_bonus_pct: Optional[float] = None
    delivery_bonus_pct: Optional[float] = None
    settlement_rule: Optional[str] = None
    risk_delay_days: Optional[int] = Field(default=None, ge=1)
    risk_cost_variance_pct: Optional[float] = Field(default=None, ge=1)
    reason: str = Field(default="تحديث إعدادات النظام", max_length=500)


class TradingStatusChange(BaseModel):
    trading_status: Literal["active", "paused", "trading_suspended", "settled", "archived"]
    is_visible: Optional[bool] = None
    reason: str = Field(..., min_length=2, max_length=500)


class PriceProposal(BaseModel):
    listing_id: int
    new_price: float = Field(..., gt=0)
    reason: str = Field(..., min_length=2, max_length=500)
    apply_immediately: bool = False


class PriceDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(..., min_length=2, max_length=500)


class WalletAdjust(BaseModel):
    entry_type: Literal["opening_grant", "admin_credit", "admin_debit"]
    amount: float = Field(..., gt=0)
    reason: str = Field(..., min_length=3, max_length=500)


class DemoTradeCreate(BaseModel):
    user_id: int
    listing_id: int
    side: Literal["buy", "sell"]
    quantity: int = Field(..., gt=0)
    price: float = Field(..., gt=0)
    execute_now: bool = False


class CancelTradeRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)


class SettlementApprove(BaseModel):
    notes: str = Field(default="اعتماد التسوية النهائية (DEMO)", max_length=500)


class SimulationScenarioInput(BaseModel):
    scenario_key: Literal[
        "successful",
        "delayed_production",
        "raw_material_surge",
        "lower_margin",
        "delivery_failure",
        "factory_default",
        "partial_loss",
        "total_loss",
    ]
    label: str = Field(default="", max_length=160)
    financing_amount: float = Field(..., gt=0)
    expected_revenue: float = Field(..., ge=0)
    estimated_cost: float = Field(..., gt=0)
    platform_fee_rate: float = Field(default=0.025, ge=0, le=0.5)
    total_units: int = Field(default=100, gt=0)


class UserStatusUpdate(BaseModel):
    is_active: bool
    reason: str = Field(..., min_length=2, max_length=500)


class FactoryReviewUpdate(BaseModel):
    verification_status: Literal["verified", "pending", "rejected", "suspended"]
    reason: str = Field(..., min_length=2, max_length=500)


# ======================== 1. EXECUTIVE OVERVIEW ========================
@router.get("/overview")
def master_overview(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        agg = db.execute(
            """
            SELECT
                COUNT(*) AS total_orders,
                SUM(CASE WHEN financing_open = 1 AND is_archived = 0 THEN 1 ELSE 0 END) AS open_financing_orders,
                COALESCE(SUM(CASE WHEN is_archived = 0 THEN financing_target ELSE 0 END), 0) AS total_financing_requested,
                COALESCE(SUM(CASE WHEN is_archived = 0 THEN financing_raised ELSE 0 END), 0) AS total_financing_completed,
                SUM(CASE WHEN order_state = 'in_production' THEN 1 ELSE 0 END) AS in_production_orders,
                SUM(CASE WHEN order_state = 'defaulted' THEN 1 ELSE 0 END) AS defaulted_orders,
                SUM(CASE WHEN order_state = 'settled' THEN 1 ELSE 0 END) AS settled_orders,
                COALESCE(SUM(trading_volume), 0) AS total_trading_volume
            FROM demo_order_listings
            """
        ).fetchone()
        participants = int(db.execute("SELECT COUNT(DISTINCT user_id) AS c FROM demo_holdings WHERE owned_units > 0").fetchone()["c"])
        total_units_owned = int(db.execute("SELECT COALESCE(SUM(owned_units), 0) AS c FROM demo_holdings").fetchone()["c"])
        total_demo_balances = float(db.execute("SELECT COALESCE(SUM(demo_cash_balance), 0) AS v FROM demo_wallets").fetchone()["v"])
        realized_pnl = float(db.execute("SELECT COALESCE(SUM(realized_pnl), 0) AS v FROM demo_wallets").fetchone()["v"])
        unrealized_pnl = float(
            db.execute(
                """
                SELECT COALESCE(SUM((l.current_unit_price - h.avg_cost) * h.owned_units), 0) AS v
                FROM demo_holdings h
                JOIN demo_order_listings l ON l.id = h.listing_id
                """
            ).fetchone()["v"]
        )
        trades_series = db.execute(
            """
            SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS trades_count, COALESCE(SUM(gross_amount), 0) AS volume
            FROM demo_trades WHERE status = 'executed'
            GROUP BY substr(created_at, 1, 10) ORDER BY day ASC LIMIT 30
            """
        ).fetchall()
        price_series = db.execute(
            """
            SELECT substr(created_at, 1, 10) AS day, ROUND(AVG(new_price), 2) AS avg_price
            FROM demo_price_changes WHERE status = 'applied'
            GROUP BY substr(created_at, 1, 10) ORDER BY day ASC LIMIT 30
            """
        ).fetchall()
        cfg = _get_market_settings(db)

    return {
        "environment": "DEMO",
        "disclaimer": "جميع الأرقام والأرصدة والصفقات في بيئة المحاكاة التجريبية DEMO ولا تمثل تحويلات مالية حقيقية.",
        "market_open": bool(cfg["market_open"]),
        "pricing_mode": cfg["pricing_mode"],
        "kpis": {
            "total_orders": int(agg["total_orders"] or 0),
            "open_financing_orders": int(agg["open_financing_orders"] or 0),
            "total_financing_requested": round(float(agg["total_financing_requested"] or 0), 2),
            "total_financing_completed": round(float(agg["total_financing_completed"] or 0), 2),
            "participating_users": participants,
            "total_units_owned": total_units_owned,
            "trading_volume": round(float(agg["total_trading_volume"] or 0), 2),
            "total_demo_balances": round(total_demo_balances, 2),
            "simulated_pnl": round(realized_pnl + unrealized_pnl, 2),
            "realized_pnl": round(realized_pnl, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "in_production_orders": int(agg["in_production_orders"] or 0),
            "defaulted_orders": int(agg["defaulted_orders"] or 0),
            "settled_orders": int(agg["settled_orders"] or 0),
        },
        "charts": {
            "trading_by_day": [dict(r) for r in trades_series],
            "avg_price_by_day": [dict(r) for r in price_series],
        },
    }


# ======================== 2. ORDER MANAGEMENT ========================
@router.get("/orders")
def list_master_orders(include_archived: bool = Query(default=True), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        where = "" if include_archived else "WHERE l.is_archived = 0"
        rows = db.execute(
            f"""
            SELECT l.*, o.name AS factory_name,
                   (SELECT COUNT(*) FROM demo_order_milestones m WHERE m.listing_id = l.id) AS milestones_count,
                   (SELECT COUNT(*) FROM demo_order_milestones m WHERE m.listing_id = l.id AND m.status = 'approved') AS approved_milestones
            FROM demo_order_listings l
            LEFT JOIN organizations o ON o.id = l.factory_org_id
            {where}
            ORDER BY l.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_master_order(payload: DemoOrderCreate, admin: dict = Depends(require_master_admin)):
    ticker = payload.ticker.strip().upper()
    with get_db() as db:
        if db.execute("SELECT id FROM demo_order_listings WHERE ticker = ?", (ticker,)).fetchone():
            raise HTTPException(status_code=409, detail="رمز التداول (Ticker) مستخدم بالفعل")
        if payload.factory_org_id and not db.execute("SELECT id FROM organizations WHERE id = ?", (payload.factory_org_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المصنع غير موجود")
        state = "open_financing" if payload.financing_open else "draft"
        cur = db.execute(
            """
            INSERT INTO demo_order_listings (
                order_id, ticker, title, factory_org_id, product_specs, image_url,
                financing_target, total_units, initial_unit_price, current_unit_price,
                target_unit_price, high_price, low_price, platform_fee_rate,
                estimated_cost, start_date, end_date, financing_open,
                order_state, is_visible, is_demo, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                payload.order_id, ticker, payload.title.strip(), payload.factory_org_id,
                payload.product_specs.strip(), payload.image_url.strip(),
                payload.financing_target, payload.total_units,
                payload.initial_unit_price, payload.initial_unit_price, payload.target_unit_price,
                payload.initial_unit_price, payload.initial_unit_price, payload.platform_fee_rate,
                payload.estimated_cost, payload.start_date.strip(), payload.end_date.strip(),
                1 if payload.financing_open else 0, state, 1 if payload.is_visible else 0, admin["id"],
            ),
        )
        lid = cur.lastrowid
        _master_audit(db, admin, "ORDER_CREATED", "demo_order_listing", lid, {}, {"ticker": ticker, "title": payload.title, "financing_target": payload.financing_target}, "إنشاء أوردر تمويل تجريبي")
    return {"id": lid, "ticker": ticker, "message": "تم إنشاء الأوردر التجريبي بنجاح"}


@router.get("/orders/{listing_id}")
def get_master_order_detail(listing_id: int, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        listing = db.execute(
            """
            SELECT l.*, o.name AS factory_name
            FROM demo_order_listings l
            LEFT JOIN organizations o ON o.id = l.factory_org_id
            WHERE l.id = ?
            """,
            (listing_id,),
        ).fetchone()
        if not listing:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        milestones = db.execute("SELECT * FROM demo_order_milestones WHERE listing_id = ? ORDER BY id ASC", (listing_id,)).fetchall()
        trades = db.execute("SELECT t.*, u.email AS user_email FROM demo_trades t JOIN users u ON u.id = t.user_id WHERE t.listing_id = ? ORDER BY t.id DESC LIMIT 50", (listing_id,)).fetchall()
        prices = db.execute("SELECT * FROM demo_price_changes WHERE listing_id = ? ORDER BY id DESC LIMIT 50", (listing_id,)).fetchall()
        settlement = db.execute("SELECT * FROM demo_settlements WHERE listing_id = ?", (listing_id,)).fetchone()
    return {
        "order": dict(listing),
        "milestones": [dict(m) for m in milestones],
        "trades": [dict(t) for t in trades],
        "price_changes": [dict(p) for p in prices],
        "settlement": dict(settlement) if settlement else None,
    }


@router.put("/orders/{listing_id}")
def update_master_order(listing_id: int, payload: DemoOrderUpdate, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        existing = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (listing_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        before = dict(existing)
        fields = {
            "title": payload.title,
            "factory_org_id": payload.factory_org_id,
            "product_specs": payload.product_specs,
            "image_url": payload.image_url,
            "financing_target": payload.financing_target,
            "target_unit_price": payload.target_unit_price,
            "platform_fee_rate": payload.platform_fee_rate,
            "estimated_cost": payload.estimated_cost,
            "actual_cost": payload.actual_cost,
            "collected_amount": payload.collected_amount,
            "start_date": payload.start_date,
            "end_date": payload.end_date,
            "order_state": payload.order_state,
            "is_visible": int(payload.is_visible) if payload.is_visible is not None else None,
        }
        updates = {k: v for k, v in fields.items() if v is not None}
        if not updates:
            return {"message": "لا توجد تغييرات"}
        sets = ", ".join(f"{k} = ?" for k in updates.keys()) + ", updated_at = datetime('now')"
        db.execute(f"UPDATE demo_order_listings SET {sets} WHERE id = ?", list(updates.values()) + [listing_id])
        _master_audit(db, admin, "ORDER_UPDATED", "demo_order_listing", listing_id, before, updates, payload.reason)
    return {"message": "تم تحديث بيانات الأوردر بنجاح"}


@router.post("/orders/{listing_id}/approve")
def approve_master_order(listing_id: int, payload: ApprovalDecision, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        row = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        db.execute(
            "UPDATE demo_order_listings SET approval_status = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.decision, listing_id),
        )
        _master_audit(db, admin, f"ORDER_{payload.decision.upper()}", "demo_order_listing", listing_id, {"approval_status": row["approval_status"]}, {"approval_status": payload.decision}, payload.reason, payload.decision == "approved")
    return {"approval_status": payload.decision, "message": "تم حفظ قرار الاعتماد"}


@router.post("/orders/{listing_id}/toggle-financing")
def toggle_order_financing(listing_id: int, open_flag: bool = Query(...), reason: str = Query(default="تبديل حالة التمويل التجريبي"), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        row = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        new_state = "open_financing" if open_flag else row["order_state"]
        db.execute(
            "UPDATE demo_order_listings SET financing_open = ?, order_state = ?, updated_at = datetime('now') WHERE id = ?",
            (1 if open_flag else 0, new_state, listing_id),
        )
        _master_audit(db, admin, "FINANCING_TOGGLED", "demo_order_listing", listing_id, {"financing_open": row["financing_open"]}, {"financing_open": int(open_flag)}, reason)
    return {"financing_open": open_flag}


@router.post("/orders/{listing_id}/archive")
def archive_master_order(listing_id: int, reason: str = Query(default="أرشفة إدارية"), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        row = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        db.execute(
            "UPDATE demo_order_listings SET is_archived = 1, is_visible = 0, financing_open = 0, trading_status = 'archived', order_state = 'archived', updated_at = datetime('now') WHERE id = ?",
            (listing_id,),
        )
        _master_audit(db, admin, "ORDER_ARCHIVED", "demo_order_listing", listing_id, {"is_archived": 0}, {"is_archived": 1}, reason)
    return {"message": "تم أرشفة الأوردر دون حذف سجلاته"}


# ======================== 3. PRODUCTION MILESTONES ========================
@router.get("/milestones")
def list_all_milestones(listing_id: Optional[int] = Query(default=None), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        if listing_id:
            rows = db.execute("SELECT m.*, l.ticker, l.title AS order_title FROM demo_order_milestones m JOIN demo_order_listings l ON l.id = m.listing_id WHERE m.listing_id = ? ORDER BY m.id ASC", (listing_id,)).fetchall()
        else:
            rows = db.execute("SELECT m.*, l.ticker, l.title AS order_title FROM demo_order_milestones m JOIN demo_order_listings l ON l.id = m.listing_id ORDER BY m.id DESC").fetchall()
    return [dict(r) for r in rows]


@router.post("/milestones", status_code=status.HTTP_201_CREATED)
def create_milestone(payload: MilestoneCreate, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        if not db.execute("SELECT id FROM demo_order_listings WHERE id = ?", (payload.listing_id,)).fetchone():
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        cur = db.execute(
            """
            INSERT INTO demo_order_milestones (listing_id, title, weight_pct, due_date, proof_url, proof_notes, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
            """,
            (payload.listing_id, payload.title.strip(), payload.weight_pct, payload.due_date.strip(), payload.proof_url.strip(), payload.proof_notes.strip()),
        )
        _master_audit(db, admin, "MILESTONE_CREATED", "demo_order_milestone", cur.lastrowid, {}, payload.model_dump(), "إضافة مرحلة إنتاج")
    return {"id": cur.lastrowid, "message": "تم إضافة المرحلة (لن تؤثر على السعر إلا بعد اعتمادها)"}


@router.post("/milestones/{milestone_id}/review")
def review_milestone(milestone_id: int, payload: MilestoneReview, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        ms = db.execute("SELECT * FROM demo_order_milestones WHERE id = ?", (milestone_id,)).fetchone()
        if not ms:
            raise HTTPException(status_code=404, detail="المرحلة غير موجودة")
        listing = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (ms["listing_id"],)).fetchone()
        cfg = _get_market_settings(db)
        price_res = None

        if payload.decision == "approved":
            db.execute(
                "UPDATE demo_order_milestones SET status = 'approved', approved_by = ?, approved_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
                (admin["id"], milestone_id),
            )
            # Only approved milestones impact price according to simulation rules!
            if not ms["price_impact_applied"]:
                spread = float(listing["target_unit_price"]) - float(listing["initial_unit_price"])
                delta = spread * (float(ms["weight_pct"]) / 100.0)
                proposed = round(float(listing["current_unit_price"]) + delta, 2)
                price_res = _apply_price_change(
                    db,
                    ms["listing_id"],
                    proposed,
                    cfg["pricing_mode"],
                    f"اعتماد مرحلة: {ms['title']} ({ms['weight_pct']}%)",
                    admin,
                )
                db.execute("UPDATE demo_order_milestones SET price_impact_applied = 1 WHERE id = ?", (milestone_id,))
        else:
            db.execute(
                "UPDATE demo_order_milestones SET status = 'rejected', updated_at = datetime('now') WHERE id = ?",
                (milestone_id,),
            )

        _master_audit(db, admin, f"MILESTONE_{payload.decision.upper()}", "demo_order_milestone", milestone_id, {"status": ms["status"]}, {"status": payload.decision, "price_effect": price_res}, payload.reason, payload.decision == "approved")
    return {"status": payload.decision, "price_effect": price_res}


@router.post("/milestones/{milestone_id}/delay")
def mark_milestone_delay(milestone_id: int, payload: MilestoneDelay, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        ms = db.execute("SELECT * FROM demo_order_milestones WHERE id = ?", (milestone_id,)).fetchone()
        if not ms:
            raise HTTPException(status_code=404, detail="المرحلة غير موجودة")
        db.execute(
            "UPDATE demo_order_milestones SET is_delayed = 1, delay_days = ?, delay_reason = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.delay_days, payload.delay_reason.strip(), milestone_id),
        )
        db.execute(
            "UPDATE demo_order_listings SET order_state = 'delayed', risk_level = 'high', risk_notes = ?, updated_at = datetime('now') WHERE id = ?",
            (f"تأخير {payload.delay_days} يوم في مرحلة {ms['title']}: {payload.delay_reason}", ms["listing_id"]),
        )
        _master_audit(db, admin, "MILESTONE_DELAYED", "demo_order_milestone", milestone_id, {"is_delayed": ms["is_delayed"]}, payload.model_dump(), payload.delay_reason)
    return {"message": "تم تسجيل التأخير وتحديث مؤشر المخاطر"}


@router.post("/milestones/{milestone_id}/reopen")
def reopen_milestone(milestone_id: int, reason: str = Query(..., min_length=2), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        ms = db.execute("SELECT * FROM demo_order_milestones WHERE id = ?", (milestone_id,)).fetchone()
        if not ms:
            raise HTTPException(status_code=404, detail="المرحلة غير موجودة")
        db.execute("UPDATE demo_order_milestones SET status = 'reopened', updated_at = datetime('now') WHERE id = ?", (milestone_id,))
        _master_audit(db, admin, "MILESTONE_REOPENED", "demo_order_milestone", milestone_id, {"status": ms["status"]}, {"status": "reopened"}, reason)
    return {"message": "تم إعادة فتح المرحلة مع توثيق السبب"}


# ======================== 4. DYNAMIC MARKET CONTROL ========================
@router.get("/market")
def get_market_control(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        cfg = _get_market_settings(db)
        listings = db.execute("SELECT id, ticker, title, current_unit_price, initial_unit_price, target_unit_price, high_price, low_price, trading_volume, trading_status, is_visible, order_state FROM demo_order_listings WHERE is_archived = 0 ORDER BY id DESC").fetchall()
        order_book = db.execute(
            """
            SELECT t.*, l.ticker, u.email AS user_email
            FROM demo_trades t
            JOIN demo_order_listings l ON l.id = t.listing_id
            JOIN users u ON u.id = t.user_id
            WHERE t.status = 'pending'
            ORDER BY t.id DESC LIMIT 100
            """
        ).fetchall()
    return {
        "settings": cfg,
        "listings": [dict(l) for l in listings],
        "pending_orders": [dict(o) for o in order_book],
    }


@router.post("/market/{listing_id}/trading-status")
def set_listing_trading_status(listing_id: int, payload: TradingStatusChange, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        row = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        vis = int(payload.is_visible) if payload.is_visible is not None else row["is_visible"]
        db.execute(
            "UPDATE demo_order_listings SET trading_status = ?, is_visible = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.trading_status, vis, listing_id),
        )
        _master_audit(db, admin, "TRADING_STATUS_CHANGED", "demo_order_listing", listing_id, {"trading_status": row["trading_status"]}, {"trading_status": payload.trading_status, "is_visible": vis}, payload.reason)
    return {"trading_status": payload.trading_status, "message": "تم تحديث حالة التداول دون حذف أي بيانات"}


# ======================== 5. PRICING ENGINE ========================
@router.get("/pricing/config")
def get_pricing_config(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        return _get_market_settings(db)


@router.put("/pricing/config")
def update_pricing_config(payload: MarketSettingsUpdate, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        before = _get_market_settings(db)
        updates = {}
        for k in (
            "market_open", "pricing_mode", "default_platform_fee_rate", "default_trading_fee_rate",
            "max_upside_pct", "max_downside_pct", "delay_impact_pct", "cost_overrun_impact_pct",
            "completion_bonus_pct", "delivery_bonus_pct", "settlement_rule", "risk_delay_days", "risk_cost_variance_pct",
        ):
            v = getattr(payload, k)
            if v is not None:
                updates[k] = int(v) if isinstance(v, bool) else v
        if updates:
            sets = ", ".join(f"{k} = ?" for k in updates.keys()) + ", updated_by = ?, updated_at = datetime('now')"
            db.execute(f"UPDATE demo_market_settings SET {sets} WHERE id = 1", list(updates.values()) + [admin["id"]])
            _master_audit(db, admin, "PRICING_SETTINGS_UPDATED", "demo_market_settings", 1, before, updates, payload.reason)
        return _get_market_settings(db)


@router.get("/pricing/changes")
def list_price_changes(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT p.*, l.ticker, l.title AS order_title, u.email AS actor_email
            FROM demo_price_changes p
            JOIN demo_order_listings l ON l.id = p.listing_id
            LEFT JOIN users u ON u.id = p.actor_id
            ORDER BY p.id DESC LIMIT 100
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/pricing/propose")
def propose_price_change(payload: PriceProposal, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        cfg = _get_market_settings(db)
        res = _apply_price_change(
            db,
            payload.listing_id,
            payload.new_price,
            "automatic" if (payload.apply_immediately or cfg["pricing_mode"] == "automatic") else "manual",
            payload.reason,
            admin,
            force_apply=payload.apply_immediately,
        )
    return res


@router.post("/pricing/changes/{change_id}/decide")
def decide_price_change(change_id: int, payload: PriceDecision, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        ch = db.execute("SELECT * FROM demo_price_changes WHERE id = ?", (change_id,)).fetchone()
        if not ch:
            raise HTTPException(status_code=404, detail="التغيير غير موجود")
        if ch["status"] != "pending_review":
            raise HTTPException(status_code=400, detail="تم البت في هذا التغيير مسبقاً")
        if payload.decision == "approved":
            listing = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (ch["listing_id"],)).fetchone()
            np_val = float(ch["new_price"])
            db.execute(
                "UPDATE demo_order_listings SET current_unit_price = ?, high_price = ?, low_price = ?, updated_at = datetime('now') WHERE id = ?",
                (np_val, max(float(listing["high_price"]), np_val), min(float(listing["low_price"]), np_val), ch["listing_id"]),
            )
            db.execute("UPDATE demo_price_changes SET status = 'applied', approved_by = ?, decided_at = datetime('now') WHERE id = ?", (admin["id"], change_id))
        else:
            db.execute("UPDATE demo_price_changes SET status = 'rejected', approved_by = ?, decided_at = datetime('now') WHERE id = ?", (admin["id"], change_id))
        _master_audit(db, admin, f"PRICE_CHANGE_{payload.decision.upper()}", "demo_price_changes", change_id, {"status": "pending_review"}, {"status": payload.decision, "new_price": ch["new_price"]}, payload.reason, payload.decision == "approved")
    return {"status": payload.decision}


# ======================== 6. WALLET CONTROL ========================
@router.get("/wallets")
def list_demo_wallets(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        users = db.execute(
            """
            SELECT u.id, u.full_name, u.email, u.is_active,
                   COALESCE(w.demo_cash_balance, 0) AS demo_cash_balance,
                   COALESCE(w.reserved_cash, 0) AS reserved_cash,
                   COALESCE(w.realized_pnl, 0) AS realized_pnl,
                   (SELECT COALESCE(SUM(h.owned_units), 0) FROM demo_holdings h WHERE h.user_id = u.id) AS owned_units,
                   (SELECT COALESCE(SUM(h.reserved_units), 0) FROM demo_holdings h WHERE h.user_id = u.id) AS reserved_units,
                   (SELECT COALESCE(SUM(h.owned_units * l.current_unit_price), 0)
                    FROM demo_holdings h JOIN demo_order_listings l ON l.id = h.listing_id
                    WHERE h.user_id = u.id) AS holdings_value
            FROM users u
            LEFT JOIN demo_wallets w ON w.user_id = u.id
            ORDER BY u.id ASC
            """
        ).fetchall()
    return [
        dict(r) | {"portfolio_value": round(float(r["demo_cash_balance"]) + float(r["holdings_value"]), 2), "is_demo": True}
        for r in users
    ]


@router.get("/wallets/{user_id}")
def get_user_wallet_detail(user_id: int, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        w = _ensure_wallet(db, user_id)
        holdings = db.execute(
            """
            SELECT h.*, l.ticker, l.title, l.current_unit_price,
                   ROUND((l.current_unit_price - h.avg_cost) * h.owned_units, 2) AS unrealized_pnl
            FROM demo_holdings h
            JOIN demo_order_listings l ON l.id = h.listing_id
            WHERE h.user_id = ?
            """,
            (user_id,),
        ).fetchall()
        ledger = db.execute("SELECT * FROM demo_ledger WHERE user_id = ? ORDER BY id DESC LIMIT 100", (user_id,)).fetchall()
    return {"wallet": w, "holdings": [dict(h) for h in holdings], "ledger": [dict(e) for e in ledger]}


@router.post("/wallets/{user_id}/adjust")
def adjust_demo_wallet(user_id: int, payload: WalletAdjust, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        if not db.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        w = _ensure_wallet(db, user_id)
        before_bal = float(w["demo_cash_balance"])
        if payload.entry_type == "admin_debit":
            if before_bal - float(w["reserved_cash"]) < payload.amount:
                raise HTTPException(status_code=400, detail="الرصيد المتاح (غير المحجوز) لا يكفي للخصم")
            new_bal = round(before_bal - payload.amount, 2)
            signed = -payload.amount
        else:
            new_bal = round(before_bal + payload.amount, 2)
            signed = payload.amount

        db.execute("UPDATE demo_wallets SET demo_cash_balance = ?, updated_at = datetime('now') WHERE user_id = ?", (new_bal, user_id))
        db.execute(
            """
            INSERT INTO demo_ledger (user_id, entry_type, amount, units_delta, balance_after, reason, reference_type, reference_id, actor_id, is_demo)
            VALUES (?, ?, ?, 0, ?, ?, 'admin_adjustment', ?, ?, 1)
            """,
            (user_id, payload.entry_type, signed, new_bal, payload.reason.strip(), str(user_id), admin["id"]),
        )
        _master_audit(db, admin, f"WALLET_{payload.entry_type.upper()}", "demo_wallet", user_id, {"balance": before_bal}, {"balance": new_bal, "delta": signed}, payload.reason)
    return {"balance_after": new_bal, "is_demo": True, "message": "تم تسجيل التعديل الإداري في Demo Ledger"}


# ======================== 7. TRADE CONTROL ========================
@router.get("/trades")
def list_demo_trades(status_filter: Optional[str] = Query(default=None, alias="status"), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        params: list = []
        where = ""
        if status_filter:
            where = "WHERE t.status = ?"
            params.append(status_filter)
        rows = db.execute(
            f"""
            SELECT t.*, l.ticker, l.title AS order_title, u.email AS user_email
            FROM demo_trades t
            JOIN demo_order_listings l ON l.id = t.listing_id
            JOIN users u ON u.id = t.user_id
            {where}
            ORDER BY t.id DESC LIMIT 200
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/trades", status_code=status.HTTP_201_CREATED)
def create_demo_trade(payload: DemoTradeCreate, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        cfg = _get_market_settings(db)
        if not cfg["market_open"]:
            raise HTTPException(status_code=400, detail="السوق التجريبي مغلق حالياً")
        listing = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (payload.listing_id,)).fetchone()
        if not listing:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        if listing["trading_status"] in ("trading_suspended", "paused", "settled", "archived"):
            raise HTTPException(status_code=400, detail="التداول موقوف لهذا الأوردر حالياً")

        w = _ensure_wallet(db, payload.user_id)
        gross = round(payload.quantity * payload.price, 2)
        fee = round(gross * float(cfg["default_trading_fee_rate"]), 2)
        code = f"DTR-{secrets.token_hex(4).upper()}"

        if payload.side == "buy":
            needed = round(gross + fee, 2)
            avail = float(w["demo_cash_balance"]) - float(w["reserved_cash"])
            if avail < needed:
                raise HTTPException(status_code=400, detail="الرصيد التجريبي المتاح غير كافٍ")
            db.execute("UPDATE demo_wallets SET reserved_cash = reserved_cash + ?, updated_at = datetime('now') WHERE user_id = ?", (needed, payload.user_id))
            db.execute(
                "INSERT INTO demo_ledger (user_id, listing_id, entry_type, amount, units_delta, balance_after, reason, reference_type, reference_id, actor_id, is_demo) VALUES (?, ?, 'trade_reserve', ?, 0, ?, ?, 'demo_trade', ?, ?, 1)",
                (payload.user_id, payload.listing_id, -needed, float(w["demo_cash_balance"]), f"حجز رصيد لأمر شراء {code}", code, admin["id"]),
            )
        else:
            h = db.execute("SELECT * FROM demo_holdings WHERE user_id = ? AND listing_id = ?", (payload.user_id, payload.listing_id)).fetchone()
            avail_units = (int(h["owned_units"]) - int(h["reserved_units"])) if h else 0
            if avail_units < payload.quantity:
                raise HTTPException(status_code=400, detail="الوحدات المتاحة غير كافية للبيع")
            db.execute("UPDATE demo_holdings SET reserved_units = reserved_units + ?, updated_at = datetime('now') WHERE user_id = ? AND listing_id = ?", (payload.quantity, payload.user_id, payload.listing_id))

        cur = db.execute(
            """
            INSERT INTO demo_trades (trade_code, user_id, listing_id, side, quantity, price, gross_amount, fee_amount, status, is_demo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 1)
            """,
            (code, payload.user_id, payload.listing_id, payload.side, payload.quantity, payload.price, gross, fee),
        )
        tid = cur.lastrowid
        if payload.execute_now:
            _execute_trade_internal(db, tid, admin)
    return {"id": tid, "trade_code": code, "status": "executed" if payload.execute_now else "pending"}


def _execute_trade_internal(db, trade_id: int, admin: dict) -> dict:
    tr = db.execute("SELECT * FROM demo_trades WHERE id = ?", (trade_id,)).fetchone()
    if not tr:
        raise HTTPException(status_code=404, detail="الصفقة غير موجودة")
    if tr["status"] != "pending":
        raise HTTPException(status_code=400, detail="لا يمكن تنفيذ صفقة ليست في حالة معلّقة")
    w = _ensure_wallet(db, tr["user_id"])
    gross = float(tr["gross_amount"])
    fee = float(tr["fee_amount"])
    qty = int(tr["quantity"])
    price = float(tr["price"])

    if tr["side"] == "buy":
        total_cost = round(gross + fee, 2)
        new_cash = round(float(w["demo_cash_balance"]) - total_cost, 2)
        new_res = round(max(0.0, float(w["reserved_cash"]) - total_cost), 2)
        db.execute("UPDATE demo_wallets SET demo_cash_balance = ?, reserved_cash = ?, updated_at = datetime('now') WHERE user_id = ?", (new_cash, new_res, tr["user_id"]))
        h = db.execute("SELECT * FROM demo_holdings WHERE user_id = ? AND listing_id = ?", (tr["user_id"], tr["listing_id"])).fetchone()
        if h:
            old_u = int(h["owned_units"])
            new_u = old_u + qty
            avg_c = round(((old_u * float(h["avg_cost"])) + gross) / new_u, 2)
            db.execute("UPDATE demo_holdings SET owned_units = ?, avg_cost = ?, updated_at = datetime('now') WHERE id = ?", (new_u, avg_c, h["id"]))
        else:
            db.execute("INSERT INTO demo_holdings (user_id, listing_id, owned_units, reserved_units, avg_cost) VALUES (?, ?, ?, 0, ?)", (tr["user_id"], tr["listing_id"], qty, price))
        db.execute("UPDATE demo_order_listings SET units_sold = units_sold + ?, trading_volume = trading_volume + ?, updated_at = datetime('now') WHERE id = ?", (qty, gross, tr["listing_id"]))
        db.execute("INSERT INTO demo_ledger (user_id, listing_id, entry_type, amount, units_delta, balance_after, reason, reference_type, reference_id, actor_id, is_demo) VALUES (?, ?, 'trade_buy', ?, ?, ?, ?, 'demo_trade', ?, ?, 1)", (tr["user_id"], tr["listing_id"], -gross, qty, new_cash, f"تنفيذ شراء {tr['trade_code']}", tr["trade_code"], admin["id"]))
        if fee > 0:
            db.execute("INSERT INTO demo_ledger (user_id, listing_id, entry_type, amount, units_delta, balance_after, reason, reference_type, reference_id, actor_id, is_demo) VALUES (?, ?, 'trading_fee', ?, 0, ?, ?, 'demo_trade', ?, ?, 1)", (tr["user_id"], tr["listing_id"], -fee, new_cash, f"عمولة تداول تجريبية {tr['trade_code']}", tr["trade_code"], admin["id"]))
    else:
        net = round(gross - fee, 2)
        h = db.execute("SELECT * FROM demo_holdings WHERE user_id = ? AND listing_id = ?", (tr["user_id"], tr["listing_id"])).fetchone()
        pnl = round((price - float(h["avg_cost"])) * qty - fee, 2)
        new_cash = round(float(w["demo_cash_balance"]) + net, 2)
        db.execute("UPDATE demo_wallets SET demo_cash_balance = ?, realized_pnl = realized_pnl + ?, updated_at = datetime('now') WHERE user_id = ?", (new_cash, pnl, tr["user_id"]))
        db.execute("UPDATE demo_holdings SET owned_units = owned_units - ?, reserved_units = MAX(0, reserved_units - ?), updated_at = datetime('now') WHERE id = ?", (qty, qty, h["id"]))
        db.execute("UPDATE demo_order_listings SET trading_volume = trading_volume + ?, updated_at = datetime('now') WHERE id = ?", (gross, tr["listing_id"]))
        db.execute("INSERT INTO demo_ledger (user_id, listing_id, entry_type, amount, units_delta, balance_after, reason, reference_type, reference_id, actor_id, is_demo) VALUES (?, ?, 'trade_sell', ?, ?, ?, ?, 'demo_trade', ?, ?, 1)", (tr["user_id"], tr["listing_id"], gross, -qty, new_cash, f"تنفيذ بيع {tr['trade_code']}", tr["trade_code"], admin["id"]))

    db.execute("UPDATE demo_trades SET status = 'executed', executed_at = datetime('now') WHERE id = ?", (trade_id,))
    _master_audit(db, admin, "TRADE_EXECUTED", "demo_trade", trade_id, {"status": "pending"}, {"status": "executed", "code": tr["trade_code"]}, "تنفيذ صفقة تجريبية")
    return {"status": "executed"}


@router.post("/trades/{trade_id}/execute")
def execute_demo_trade(trade_id: int, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        return _execute_trade_internal(db, trade_id, admin)


@router.post("/trades/{trade_id}/cancel")
def cancel_pending_trade(trade_id: int, payload: CancelTradeRequest, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        tr = db.execute("SELECT * FROM demo_trades WHERE id = ?", (trade_id,)).fetchone()
        if not tr:
            raise HTTPException(status_code=404, detail="الصفقة غير موجودة")
        if tr["status"] == "executed":
            raise HTTPException(status_code=400, detail="لا يمكن تعديل أو إلغاء أو حذف صفقة منفذة")
        if tr["status"] == "cancelled":
            raise HTTPException(status_code=400, detail="الطلب ملغي بالفعل")

        if tr["side"] == "buy":
            needed = round(float(tr["gross_amount"]) + float(tr["fee_amount"]), 2)
            w = _ensure_wallet(db, tr["user_id"])
            new_res = round(max(0.0, float(w["reserved_cash"]) - needed), 2)
            db.execute("UPDATE demo_wallets SET reserved_cash = ?, updated_at = datetime('now') WHERE user_id = ?", (new_res, tr["user_id"]))
            db.execute("INSERT INTO demo_ledger (user_id, listing_id, entry_type, amount, units_delta, balance_after, reason, reference_type, reference_id, actor_id, is_demo) VALUES (?, ?, 'trade_release', ?, 0, ?, ?, 'demo_trade', ?, ?, 1)", (tr["user_id"], tr["listing_id"], needed, float(w["demo_cash_balance"]), f"إلغاء حجز أمر {tr['trade_code']}: {payload.reason}", tr["trade_code"], admin["id"]))
        else:
            db.execute("UPDATE demo_holdings SET reserved_units = MAX(0, reserved_units - ?), updated_at = datetime('now') WHERE user_id = ? AND listing_id = ?", (int(tr["quantity"]), tr["user_id"], tr["listing_id"]))

        db.execute("UPDATE demo_trades SET status = 'cancelled', cancelled_by = ?, cancelled_at = datetime('now'), cancel_reason = ? WHERE id = ?", (admin["id"], payload.reason.strip(), trade_id))
        _master_audit(db, admin, "TRADE_CANCELLED", "demo_trade", trade_id, {"status": "pending"}, {"status": "cancelled"}, payload.reason)
    return {"status": "cancelled", "message": "تم إلغاء الطلب المعلّق وتحرير الحجز تلقائياً"}


# ======================== 8. RISK CENTER ========================
@router.get("/risk-center")
def get_risk_center(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        cfg = _get_market_settings(db)
        rows = db.execute("SELECT * FROM demo_order_listings WHERE is_archived = 0").fetchall()
        delayed_ms = db.execute("SELECT m.*, l.ticker FROM demo_order_milestones m JOIN demo_order_listings l ON l.id = m.listing_id WHERE m.is_delayed = 1").fetchall()
        incomplete_ms = db.execute("SELECT m.*, l.ticker FROM demo_order_milestones m JOIN demo_order_listings l ON l.id = m.listing_id WHERE m.status IN ('pending', 'submitted', 'reopened')").fetchall()

    alerts = []
    for r in rows:
        est = float(r["estimated_cost"] or 0)
        act = float(r["actual_cost"] or 0)
        var_pct = round(((act - est) / est) * 100.0, 2) if est > 0 and act > 0 else 0.0
        if r["order_state"] == "defaulted":
            alerts.append({"severity": "critical", "type": "defaulted", "listing_id": r["id"], "ticker": r["ticker"], "message": "أوردر متعثر يحتاج تدخل إداري"})
        elif r["order_state"] == "delayed":
            alerts.append({"severity": "high", "type": "delayed", "listing_id": r["id"], "ticker": r["ticker"], "message": r["risk_notes"] or "تأخير في مراحل الإنتاج"})
        if var_pct >= float(cfg["risk_cost_variance_pct"]):
            alerts.append({"severity": "high", "type": "cost_variance", "listing_id": r["id"], "ticker": r["ticker"], "message": f"ارتفاع التكاليف الفعلية بنسبة {var_pct}% عن التقديرات"})
        if float(r["current_unit_price"]) < float(r["initial_unit_price"]):
            loss_pct = round(((float(r["current_unit_price"]) - float(r["initial_unit_price"])) / float(r["initial_unit_price"])) * 100.0, 2)
            alerts.append({"severity": "medium", "type": "simulated_loss", "listing_id": r["id"], "ticker": r["ticker"], "message": f"انخفاض السعر المحاكي بنسبة {loss_pct}%"})

    return {
        "alerts": alerts,
        "delayed_milestones": [dict(d) for d in delayed_ms],
        "incomplete_milestones_count": len(incomplete_ms),
    }


# ======================== 9. FINANCIAL LEDGER ========================
@router.get("/ledger")
def get_demo_ledger(user_id: Optional[int] = Query(default=None), listing_id: Optional[int] = Query(default=None), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        clauses = ["1=1"]
        params: list = []
        if user_id:
            clauses.append("dl.user_id = ?")
            params.append(user_id)
        if listing_id:
            clauses.append("dl.listing_id = ?")
            params.append(listing_id)
        rows = db.execute(
            f"""
            SELECT dl.*, u.email AS user_email, l.ticker
            FROM demo_ledger dl
            LEFT JOIN users u ON u.id = dl.user_id
            LEFT JOIN demo_order_listings l ON l.id = dl.listing_id
            WHERE {' AND '.join(clauses)}
            ORDER BY dl.id DESC LIMIT 300
            """,
            params,
        ).fetchall()
        fees = float(db.execute("SELECT COALESCE(SUM(ABS(amount)), 0) AS v FROM demo_ledger WHERE entry_type IN ('platform_fee', 'trading_fee')").fetchone()["v"])
    return {"entries": [dict(r) for r in rows], "total_simulated_fees": round(fees, 2), "is_demo": True}


# ======================== 10. SETTLEMENT CENTER ========================
@router.get("/settlements")
def list_settlements(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT s.*, l.ticker, l.title AS order_title
            FROM demo_settlements s
            JOIN demo_order_listings l ON l.id = s.listing_id
            ORDER BY s.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/settlements/{listing_id}/preview")
def preview_settlement(listing_id: int, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        l = db.execute("SELECT * FROM demo_order_listings WHERE id = ?", (listing_id,)).fetchone()
        if not l:
            raise HTTPException(status_code=404, detail="الأوردر غير موجود")
        gross = float(l["collected_amount"] or 0)
        actual_cost = float(l["actual_cost"] or l["estimated_cost"] or 0)
        fee = round(max(0.0, gross * float(l["platform_fee_rate"])), 2)
        net = round(max(0.0, gross - fee), 2)
        units = int(l["total_units"])
        payout_per_unit = round(net / units, 4) if units > 0 else 0.0
        pnl = round(net - actual_cost, 2)
        db.execute(
            """
            INSERT INTO demo_settlements (listing_id, total_units, gross_collected, actual_cost, platform_fee, net_distributable, payout_per_unit, simulated_pnl, status, is_demo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'draft', 1)
            ON CONFLICT(listing_id) DO UPDATE SET
                gross_collected = excluded.gross_collected, actual_cost = excluded.actual_cost,
                platform_fee = excluded.platform_fee, net_distributable = excluded.net_distributable,
                payout_per_unit = excluded.payout_per_unit, simulated_pnl = excluded.simulated_pnl
            WHERE status != 'settled'
            """,
            (listing_id, units, gross, actual_cost, fee, net, payout_per_unit, pnl),
        )
        row = db.execute("SELECT * FROM demo_settlements WHERE listing_id = ?", (listing_id,)).fetchone()
    return dict(row)


@router.post("/settlements/{listing_id}/approve")
def approve_settlement(listing_id: int, payload: SettlementApprove, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        s = db.execute("SELECT * FROM demo_settlements WHERE listing_id = ?", (listing_id,)).fetchone()
        if not s:
            raise HTTPException(status_code=404, detail="يرجى إنشاء معاينة التسوية أولاً")
        if s["status"] == "settled":
            raise HTTPException(status_code=400, detail="تم اعتماد هذه التسوية مسبقاً")
        holdings = db.execute("SELECT * FROM demo_holdings WHERE listing_id = ? AND owned_units > 0", (listing_id,)).fetchall()
        payout_per_unit = float(s["payout_per_unit"])
        for h in holdings:
            units = int(h["owned_units"])
            payout = round(units * payout_per_unit, 2)
            pnl = round(payout - (units * float(h["avg_cost"])), 2)
            w = _ensure_wallet(db, h["user_id"])
            new_cash = round(float(w["demo_cash_balance"]) + payout, 2)
            db.execute("UPDATE demo_wallets SET demo_cash_balance = ?, realized_pnl = realized_pnl + ?, updated_at = datetime('now') WHERE user_id = ?", (new_cash, pnl, h["user_id"]))
            db.execute("UPDATE demo_holdings SET owned_units = 0, reserved_units = 0, updated_at = datetime('now') WHERE id = ?", (h["id"],))
            db.execute("INSERT INTO demo_ledger (user_id, listing_id, entry_type, amount, units_delta, balance_after, reason, reference_type, reference_id, actor_id, is_demo) VALUES (?, ?, 'settlement_payout', ?, ?, ?, ?, 'settlement', ?, ?, 1)", (h["user_id"], listing_id, payout, -units, new_cash, f"صرف تسوية تجريبية: {payload.notes}", str(s["id"]), admin["id"]))

        db.execute("UPDATE demo_settlements SET status = 'settled', notes = ?, reviewed_by = ?, settled_at = datetime('now') WHERE listing_id = ?", (payload.notes, admin["id"], listing_id))
        db.execute("UPDATE demo_order_listings SET order_state = 'settled', trading_status = 'settled', financing_open = 0, updated_at = datetime('now') WHERE id = ?", (listing_id,))
        _master_audit(db, admin, "SETTLEMENT_APPROVED", "demo_settlement", s["id"], {"status": s["status"]}, {"status": "settled", "net": s["net_distributable"]}, payload.notes)
    return {"status": "settled", "message": "تم اعتماد التسوية وتوزيع العوائد التجريبية في Demo Ledger"}


# ======================== 11. ISOLATED SIMULATION LAB ========================
SCENARIO_MULTIPLIERS = {
    "successful": (1.0, 1.0, 0, "أوردر ناجح"),
    "delayed_production": (0.95, 1.05, 14, "تأخر الإنتاج"),
    "raw_material_surge": (1.0, 1.25, 0, "ارتفاع أسعار الخامات"),
    "lower_margin": (0.85, 1.0, 0, "انخفاض هامش الربح"),
    "delivery_failure": (0.4, 1.1, 30, "فشل التسليم"),
    "factory_default": (0.2, 1.0, 45, "تعثر المصنع"),
    "partial_loss": (0.6, 1.0, 10, "خسارة جزئية"),
    "total_loss": (0.0, 1.0, 60, "خسارة كاملة"),
}


@router.get("/simulation-lab")
def list_simulation_runs(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        rows = db.execute("SELECT * FROM demo_simulation_runs ORDER BY id DESC LIMIT 50").fetchall()
    return [dict(r) | {"inputs": json.loads(r["inputs_json"]), "results": json.loads(r["results_json"])} for r in rows]


@router.post("/simulation-lab")
def run_simulation_scenario(payload: SimulationScenarioInput, admin: dict = Depends(require_master_admin)):
    rev_mult, cost_mult, delay_days, default_label = SCENARIO_MULTIPLIERS[payload.scenario_key]
    sim_rev = round(payload.expected_revenue * rev_mult, 2)
    sim_cost = round(payload.estimated_cost * cost_mult, 2)
    fee = round(sim_rev * payload.platform_fee_rate, 2)
    net = round(sim_rev - fee, 2)
    pnl = round(net - sim_cost, 2)
    roi_pct = round((pnl / payload.financing_amount) * 100.0, 2)
    payout_per_unit = round(max(0.0, net) / payload.total_units, 2)
    results = {
        "simulated_revenue": sim_rev,
        "simulated_cost": sim_cost,
        "simulated_platform_fee": fee,
        "net_distributable": net,
        "simulated_pnl": pnl,
        "roi_pct": roi_pct,
        "delay_days": delay_days,
        "payout_per_unit": payout_per_unit,
        "isolated": True,
    }
    label = payload.label.strip() or default_label
    with get_db() as db:
        cur = db.execute(
            "INSERT INTO demo_simulation_runs (scenario_key, label, inputs_json, results_json, created_by) VALUES (?, ?, ?, ?, ?)",
            (payload.scenario_key, label, json.dumps(payload.model_dump(), ensure_ascii=False), json.dumps(results, ensure_ascii=False), admin["id"]),
        )
    return {"id": cur.lastrowid, "label": label, "scenario_key": payload.scenario_key, "results": results}


# ======================== 12. USERS & FACTORIES ========================
@router.get("/users-factories")
def list_users_and_factories(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        users = db.execute("SELECT id, full_name, email, phone, platform_role, account_type, is_active, created_at FROM users ORDER BY id DESC").fetchall()
        factories = db.execute(
            """
            SELECT o.*, (SELECT COUNT(*) FROM demo_order_listings l WHERE l.factory_org_id = o.id) AS linked_orders_count
            FROM organizations o WHERE o.org_type = 'factory' ORDER BY o.id DESC
            """
        ).fetchall()
    return {"users": [dict(u) for u in users], "factories": [dict(f) for f in factories]}


@router.post("/users/{user_id}/status")
def set_user_active_status(user_id: int, payload: UserStatusUpdate, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        u = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        if u["id"] == admin["id"] and not payload.is_active:
            raise HTTPException(status_code=400, detail="لا يمكن تعليق حساب المدير الرئيسي")
        db.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if payload.is_active else 0, user_id))
        _master_audit(db, admin, "USER_STATUS_CHANGED", "user", user_id, {"is_active": u["is_active"]}, {"is_active": int(payload.is_active)}, payload.reason)
    return {"is_active": payload.is_active}


@router.post("/factories/{org_id}/review")
def review_factory_account(org_id: int, payload: FactoryReviewUpdate, admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        f = db.execute("SELECT * FROM organizations WHERE id = ?", (org_id,)).fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="المصنع غير موجود")
        db.execute("UPDATE organizations SET verification_status = ?, verified_by = ?, verified_at = datetime('now') WHERE id = ?", (payload.verification_status, admin["id"], org_id))
        _master_audit(db, admin, "FACTORY_REVIEWED", "organization", org_id, {"verification_status": f["verification_status"]}, {"verification_status": payload.verification_status}, payload.reason)
    return {"verification_status": payload.verification_status}


# ======================== 13. REPORTS (CSV / XLS-compatible) ========================
@router.get("/reports/{report_type}")
def export_master_report(
    report_type: Literal["orders", "financing", "trades", "wallets", "pnl", "risks", "factories", "settlements"],
    fmt: Literal["csv", "xls"] = Query(default="csv", alias="format"),
    admin: dict = Depends(require_master_admin),
):
    queries = {
        "orders": "SELECT id, ticker, title, total_units, current_unit_price, order_state, trading_status, financing_target, financing_raised, created_at FROM demo_order_listings ORDER BY id DESC",
        "financing": "SELECT id, ticker, title, financing_target, financing_raised, financing_open, approval_status, start_date, end_date FROM demo_order_listings ORDER BY id DESC",
        "trades": "SELECT trade_code, user_id, listing_id, side, quantity, price, gross_amount, fee_amount, status, executed_at, created_at FROM demo_trades ORDER BY id DESC",
        "wallets": "SELECT u.id AS user_id, u.email, COALESCE(w.demo_cash_balance, 0) AS cash, COALESCE(w.reserved_cash, 0) AS reserved, COALESCE(w.realized_pnl, 0) AS realized_pnl FROM users u LEFT JOIN demo_wallets w ON w.user_id = u.id ORDER BY u.id ASC",
        "pnl": "SELECT u.email, COALESCE(w.realized_pnl, 0) AS realized_pnl, COALESCE((SELECT SUM((l.current_unit_price - h.avg_cost) * h.owned_units) FROM demo_holdings h JOIN demo_order_listings l ON l.id = h.listing_id WHERE h.user_id = u.id), 0) AS unrealized_pnl FROM users u LEFT JOIN demo_wallets w ON w.user_id = u.id",
        "risks": "SELECT id, ticker, title, order_state, risk_level, risk_notes, estimated_cost, actual_cost FROM demo_order_listings WHERE is_archived = 0",
        "factories": "SELECT o.id, o.name, o.governorate, o.verification_status, (SELECT COUNT(*) FROM demo_order_listings l WHERE l.factory_org_id = o.id) AS linked_orders FROM organizations o WHERE o.org_type = 'factory'",
        "settlements": "SELECT s.id, l.ticker, s.total_units, s.gross_collected, s.actual_cost, s.platform_fee, s.net_distributable, s.payout_per_unit, s.simulated_pnl, s.status, s.settled_at FROM demo_settlements s JOIN demo_order_listings l ON l.id = s.listing_id",
    }
    with get_db() as db:
        rows = db.execute(queries[report_type]).fetchall()
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for proper Arabic Excel rendering
    writer = csv.writer(buf)
    if rows:
        writer.writerow(list(rows[0].keys()))
        for r in rows:
            writer.writerow([_safe_csv_cell(v) for v in r])
    else:
        writer.writerow(["no_records"])
    ext = "csv" if fmt == "csv" else "xls"
    media = "text/csv; charset=utf-8" if fmt == "csv" else "application/vnd.ms-excel; charset=utf-8"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="texlink_demo_{report_type}.{ext}"'},
    )


# ======================== 14. IMMUTABLE AUDIT LOGS & 15. SETTINGS ========================
@router.get("/audit-logs")
def list_master_audit_logs(limit: int = Query(default=200, ge=1, le=500), admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        rows = db.execute("SELECT * FROM master_audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


@router.get("/settings")
def get_master_settings(admin: dict = Depends(require_master_admin)):
    with get_db() as db:
        return _get_market_settings(db)


@router.put("/settings")
def update_master_settings(payload: MarketSettingsUpdate, admin: dict = Depends(require_master_admin)):
    return update_pricing_config(payload, admin)
