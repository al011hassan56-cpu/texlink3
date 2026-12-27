"""TEXLINK Real PostgreSQL Compatibility Layer (psycopg3 + connection pool).

Used automatically when DATABASE_URL is set to a postgresql:// or postgres:// URI.
Preserves SQLite cleanly for local development and unit tests when DATABASE_URL is unset.
Never exposes connection strings, credentials, or hosts in health responses or errors.
"""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger("texlink.pg")

_POOL = None


class _HybridRow(dict):
    """Row behaving like sqlite3.Row: supports both row['col'] and row[index] access."""

    def __init__(self, columns: list[str], values: tuple[Any, ...]):
        super().__init__(zip(columns, values))
        self._values = values
        self._columns = columns

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)

    def keys(self):
        return self._columns


def translate_sqlite_to_pg(sql: str) -> str:
    """Safely translate common SQLite syntax patterns used by TEXLINK to PostgreSQL SQL."""
    s = sql

    # Strip PRAGMA runtime directives that don't apply on PostgreSQL
    if re.match(r"^\s*PRAGMA\s+(foreign_keys|journal_mode)\b", s, flags=re.IGNORECASE):
        return "SELECT 1"

    # Translate PRAGMA table_info(tbl) -> information_schema.columns
    m_pragma = re.match(r"^\s*PRAGMA\s+table_info\(\s*([a-zA-Z0-9_]+)\s*\)\s*;?\s*$", s, flags=re.IGNORECASE)
    if m_pragma:
        tbl = m_pragma.group(1).lower()
        return (
            "SELECT ordinal_position - 1 AS cid, column_name AS name, data_type AS type, "
            "CASE WHEN is_nullable = 'NO' THEN 1 ELSE 0 END AS notnull, "
            "column_default AS dflt_value, 0 AS pk "
            f"FROM information_schema.columns WHERE table_schema = 'public' AND table_name = '{tbl}' "
            "ORDER BY ordinal_position"
        )

    # SQLite datetime('now', '-N unit') -> PostgreSQL (CURRENT_TIMESTAMP - INTERVAL 'N unit')
    def _dt_offset(match: re.Match) -> str:
        sign = match.group(1)
        num = match.group(2)
        unit = match.group(3)
        op = "-" if sign == "-" else "+"
        return f"(CURRENT_TIMESTAMP {op} INTERVAL '{num} {unit}')"

    s = re.sub(
        r"datetime\(\s*'now'\s*,\s*'([+-]?)(\d+)\s+(day|days|hour|hours|minute|minutes|second|seconds)'\s*\)",
        _dt_offset,
        s,
        flags=re.IGNORECASE,
    )
    # Parameterized datetime('now', ?) -> (CURRENT_TIMESTAMP + (?)::interval)
    s = re.sub(
        r"datetime\(\s*'now'\s*,\s*\?\s*\)",
        "(CURRENT_TIMESTAMP + (?)::interval)",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"datetime\(\s*'now'\s*\)", "CURRENT_TIMESTAMP", s, flags=re.IGNORECASE)
    s = re.sub(r"date\(\s*'now'\s*\)", "CURRENT_DATE", s, flags=re.IGNORECASE)

    # INSERT OR IGNORE INTO -> INSERT INTO ... ON CONFLICT DO NOTHING
    is_insert_or_ignore = bool(re.match(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\s+", s, flags=re.IGNORECASE))
    if is_insert_or_ignore:
        s = re.sub(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\s+", "INSERT INTO ", s, flags=re.IGNORECASE)
        stripped = s.rstrip().rstrip(";")
        if "ON CONFLICT" not in stripped.upper():
            s = stripped + " ON CONFLICT DO NOTHING"

    # SQLite DDL translations
    s = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", "BIGSERIAL PRIMARY KEY", s, flags=re.IGNORECASE)
    s = re.sub(r"\bCOLLATE\s+NOCASE\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\bRANDOM\(\)", "RANDOM()", s, flags=re.IGNORECASE)

    # sqlite_master table check -> information_schema
    if "sqlite_master" in s.lower():
        s = re.sub(
            r"FROM\s+sqlite_master\s+WHERE\s+type\s*=\s*'table'",
            "FROM information_schema.tables WHERE table_schema = 'public'",
            s,
            flags=re.IGNORECASE,
        )
        s = re.sub(r"\bname\b(?=\s*=\s*)", "table_name", s)

    # MAX(0, expr) -> GREATEST(0, expr) for 2-arg numeric clamping
    s = re.sub(r"\bMAX\(\s*0\s*,", "GREATEST(0,", s, flags=re.IGNORECASE)

    # Replace unquoted ? placeholders with %s (preserving ? inside single-quoted literals)
    out: list[str] = []
    in_str = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "'":
            out.append(ch)
            if in_str and i + 1 < len(s) and s[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_str = not in_str
        elif ch == "?" and not in_str:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class _PgCursor:
    def __init__(self, cur, lastrowid: int | None = None):
        self._cur = cur
        self.lastrowid = lastrowid
        self.rowcount = cur.rowcount

    def _wrap(self, row):
        if row is None:
            return None
        cols = [d.name for d in self._cur.description] if self._cur.description else []
        return _HybridRow(cols, tuple(row))

    def fetchone(self):
        return self._wrap(self._cur.fetchone())

    def fetchall(self):
        cols = [d.name for d in self._cur.description] if self._cur.description else []
        return [_HybridRow(cols, tuple(r)) for r in self._cur.fetchall()]


class PgConnection:
    """Thin adapter exposing sqlite3.Connection-compatible execute/commit/rollback/close."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql: str, params: tuple | list | None = None) -> _PgCursor:
        pg_sql = translate_sqlite_to_pg(sql)
        cur = self._conn.cursor()
        is_insert = bool(re.match(r"^\s*INSERT\s+INTO\s+", pg_sql, flags=re.IGNORECASE))
        has_returning = "RETURNING" in pg_sql.upper()
        lastrowid = None

        if is_insert and not has_returning and "ON CONFLICT DO NOTHING" not in pg_sql.upper():
            # Try appending RETURNING id safely for tables with an `id` PK
            stripped = pg_sql.rstrip().rstrip(";")
            try:
                cur.execute(stripped + " RETURNING id", params or None)
                row = cur.fetchone()
                lastrowid = row[0] if row else None
                return _PgCursor(cur, lastrowid=lastrowid)
            except Exception:
                # Table may not have an `id` column (e.g. user_preferences, schema_migrations)
                self._conn.rollback()
                cur = self._conn.cursor()

        cur.execute(pg_sql, params or None)
        return _PgCursor(cur, lastrowid=lastrowid)

    def executescript(self, script: str) -> None:
        for stmt in script.split(";"):
            clean = stmt.strip()
            if not clean:
                continue
            self.execute(clean)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass


def _get_pool(dsn: str):
    global _POOL
    if _POOL is not None:
        return _POOL
    try:
        from psycopg_pool import ConnectionPool
    except ImportError as exc:
        raise RuntimeError(
            "PostgreSQL driver (psycopg / psycopg_pool) is not installed. Run: pip install -r requirements.txt"
        ) from exc
    _POOL = ConnectionPool(
        conninfo=dsn,
        min_size=1,
        max_size=5,
        timeout=15.0,
        open=True,
    )
    return _POOL


def get_pg_connection(dsn: str) -> PgConnection:
    # Normalize legacy postgres:// scheme for psycopg3
    norm_dsn = dsn.replace("postgres://", "postgresql://", 1) if dsn.startswith("postgres://") else dsn
    try:
        pool = _get_pool(norm_dsn)
        raw_conn = pool.getconn(timeout=10.0)
        return _PooledPgConnection(pool, raw_conn)
    except Exception:
        # Fallback to single direct connection if pool cannot initialize
        import psycopg
        raw_conn = psycopg.connect(norm_dsn, connect_timeout=10)
        return PgConnection(raw_conn)


class _PooledPgConnection(PgConnection):
    def __init__(self, pool, conn):
        super().__init__(conn)
        self._pool = pool

    def close(self) -> None:
        try:
            self._pool.putconn(self._conn)
        except Exception:
            try:
                self._conn.close()
            except Exception:
                pass
