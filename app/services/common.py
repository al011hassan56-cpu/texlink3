"""Shared Domain Helpers: Codes, Timestamps, Order Stage Sync & Pagination."""

import secrets
import sqlite3
from datetime import datetime, timezone
from typing import Any

STAGE_TO_LEGACY_STATUS: dict[str, str] = {
    "new": "created",
    "under_review": "created",
    "quotation": "created",
    "approved": "confirmed",
    "processing": "in_production",
    "shipped": "shipped",
    "delivered": "delivered",
    "collected": "delivered",
    "completed": "completed",
    "cancelled": "cancelled",
}

LEGACY_STATUS_TO_STAGE: dict[str, str] = {
    "created": "new",
    "confirmed": "approved",
    "in_production": "processing",
    "qc_passed": "processing",
    "shipped": "shipped",
    "delivered": "delivered",
    "completed": "completed",
    "disputed": "delivered",
    "cancelled": "cancelled",
}


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def is_expired(expires_at_str: str | None) -> bool:
    if not expires_at_str:
        return True
    try:
        exp = datetime.strptime(expires_at_str[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= exp
    except ValueError:
        return True


def gen_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m')}-{secrets.token_hex(2).upper()}"


def normalize_pagination(limit: int | None, offset: int | None, default_limit: int = 20, max_limit: int = 100) -> tuple[int, int]:
    lim = default_limit if limit is None else max(1, min(int(limit), max_limit))
    off = 0 if offset is None else max(0, int(offset))
    return lim, off


def paginate_query(
    db: sqlite3.Connection,
    sql_select: str,
    sql_from_where: str,
    order_by: str,
    params: list[Any],
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    lim, off = normalize_pagination(limit, offset)
    total = int(db.execute(f"SELECT COUNT(*) AS c {sql_from_where}", params).fetchone()["c"])
    rows = db.execute(
        f"{sql_select} {sql_from_where} {order_by} LIMIT ? OFFSET ?",
        [*params, lim, off],
    ).fetchall()
    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "limit": lim,
        "offset": off,
    }
