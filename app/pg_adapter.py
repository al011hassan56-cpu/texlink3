"""TEXLINK Real PostgreSQL Compatibility Layer (psycopg3 + connection pool).

Used automatically when DATABASE_URL is set to a postgresql:// or postgres:// URI.
Preserves SQLite cleanly for local development and unit tests when DATABASE_URL is unset.
Never exposes connection strings, credentials, or hosts in health responses or errors.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

logger = logging.getLogger("texlink.pg")

_POOL = None


PG_INIT_ADVISORY_LOCK_KEY = 4280194013  # Stable TEXLINK-specific int64 advisory lock key
PG_UTC_NOW_TEXT = "TO_CHAR(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')"


class _PgAdvisoryLock:
    """Session-level PostgreSQL advisory lock ensuring concurrent cold-start init_db() safety.
    Always releases the lock in __exit__ even if initialization raises an exception.
    """

    def __init__(self, conn, lock_key: int = PG_INIT_ADVISORY_LOCK_KEY):
        self._conn = conn
        self._lock_key = int(lock_key)
        self._acquired = False

    def __enter__(self):
        self._conn.execute("SELECT pg_advisory_lock(?)", (self._lock_key,))
        self._acquired = True
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._acquired:
            try:
                self._conn.execute("SELECT pg_advisory_unlock(?)", (self._lock_key,))
            except Exception:
                logger.warning("Failed to explicitly release advisory lock %s (session close will release it)", self._lock_key)
            finally:
                self._acquired = False
        return False


def pg_advisory_lock(conn, lock_key: int = PG_INIT_ADVISORY_LOCK_KEY) -> _PgAdvisoryLock:
    return _PgAdvisoryLock(conn, lock_key)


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


def normalize_pg_dsn(dsn: str) -> str:
    """Normalize legacy postgres:// scheme and ensure sslmode=require for Neon hosts."""
    norm = (dsn or "").strip()
    if norm.startswith("postgres://"):
        norm = norm.replace("postgres://", "postgresql://", 1)
    try:
        parsed = urlparse(norm)
        host = (parsed.hostname or "").lower()
        qs = dict(parse_qsl(parsed.query, keep_blank_values=True))
        if ".neon.tech" in host and "sslmode" not in qs:
            qs["sslmode"] = "require"
            norm = urlunparse(parsed._replace(query=urlencode(qs)))
    except Exception:
        pass
    return norm


def split_sql_script(script: str) -> list[str]:
    """Split a SQL script on semicolons outside quotes, comments, and BEGIN..END blocks."""
    statements: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    begin_depth = 0
    i = 0
    n = len(script)

    while i < n:
        ch = script[i]
        nxt = script[i + 1] if i + 1 < n else ""

        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            buf.append(ch)
            if ch == "*" and nxt == "/":
                buf.append("/")
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_single:
            buf.append(ch)
            if ch == "'" and nxt == "'":
                buf.append("'")
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue

        if in_double:
            buf.append(ch)
            if ch == '"' and nxt == '"':
                buf.append('"')
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue

        # Comments
        if ch == "-" and nxt == "-":
            buf.append("--")
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            buf.append("/*")
            in_block_comment = True
            i += 2
            continue

        # Quotes
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == '"':
            in_double = True
            buf.append(ch)
            i += 1
            continue

        # Track SQLite trigger BEGIN ... END blocks
        if ch.isalpha():
            j = i
            while j < n and (script[j].isalnum() or script[j] == "_"):
                j += 1
            word = script[i:j]
            upper_w = word.upper()
            if upper_w == "BEGIN":
                # Only treat BEGIN as block opener inside a CREATE TRIGGER statement
                cur_text = "".join(buf).upper()
                if "CREATE" in cur_text and "TRIGGER" in cur_text:
                    begin_depth += 1
            elif upper_w == "END" and begin_depth > 0:
                begin_depth -= 1
            buf.append(word)
            i = j
            continue

        if ch == ";" and begin_depth == 0:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue

        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _translate_sqlite_trigger(sql: str) -> str | None:
    """Translate SQLite RAISE(ABORT, '...') immutability triggers into PostgreSQL PL/pgSQL."""
    m = re.match(
        r"^\s*CREATE\s+TRIGGER\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s+"
        r"(BEFORE|AFTER)\s+(INSERT|UPDATE|DELETE)\s+ON\s+(\w+)\s*"
        r"(?:WHEN\s+(.*?)\s*)?BEGIN\s+SELECT\s+RAISE\(\s*ABORT\s*,\s*'([^']*)'\s*\)\s*;?\s*END\s*;?\s*$",
        sql,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not m:
        return None
    trg_name, timing, event, table, when_clause, err_msg = m.groups()
    fn_name = f"fn_{trg_name.lower()}"
    safe_msg = err_msg.replace("'", "''")
    when_sql = f"WHEN ({when_clause.strip()}) " if when_clause and when_clause.strip() else ""
    return (
        f"CREATE OR REPLACE FUNCTION {fn_name}() RETURNS trigger AS $$ "
        f"BEGIN RAISE EXCEPTION '{safe_msg}'; END; $$ LANGUAGE plpgsql; "
        f"DROP TRIGGER IF EXISTS {trg_name} ON {table}; "
        f"CREATE TRIGGER {trg_name} {timing.upper()} {event.upper()} ON {table} "
        f"FOR EACH ROW {when_sql}EXECUTE FUNCTION {fn_name}()"
    )


def translate_sqlite_to_pg(sql: str) -> str:
    """Safely translate common SQLite syntax patterns used by TEXLINK to PostgreSQL SQL."""
    s = sql

    # Strip PRAGMA runtime directives that don't apply on PostgreSQL
    if re.match(r"^\s*PRAGMA\s+(foreign_keys|journal_mode)\b", s, flags=re.IGNORECASE):
        return "SELECT 1"

    # Translate PRAGMA table_info(tbl) -> information_schema.columns (with or without quotes)
    m_pragma = re.match(
        r"""^\s*PRAGMA\s+table_info\(\s*["']?([a-zA-Z0-9_]+)["']?\s*\)\s*;?\s*$""",
        s,
        flags=re.IGNORECASE,
    )
    if m_pragma:
        tbl = m_pragma.group(1).lower()
        return (
            "SELECT ordinal_position - 1 AS cid, column_name AS name, data_type AS type, "
            "CASE WHEN is_nullable = 'NO' THEN 1 ELSE 0 END AS notnull, "
            "column_default AS dflt_value, 0 AS pk "
            f"FROM information_schema.columns WHERE table_schema = 'public' AND table_name = '{tbl}' "
            "ORDER BY ordinal_position"
        )

    # Translate SQLite immutability triggers -> PostgreSQL PL/pgSQL
    if re.match(r"^\s*CREATE\s+TRIGGER\b", s, flags=re.IGNORECASE):
        translated_trg = _translate_sqlite_trigger(s)
        if translated_trg:
            return translated_trg

    # SQLite datetime('now', '-N unit') -> UTC YYYY-MM-DD HH24:MI:SS matching SQLite TEXT format
    def _dt_offset(match: re.Match) -> str:
        sign = match.group(1)
        num = match.group(2)
        unit = match.group(3)
        op = "-" if sign == "-" else "+"
        return f"TO_CHAR((CURRENT_TIMESTAMP AT TIME ZONE 'UTC') {op} INTERVAL '{num} {unit}', 'YYYY-MM-DD HH24:MI:SS')"

    s = re.sub(
        r"datetime\(\s*'now'\s*,\s*'([+-]?)(\d+)\s+(day|days|hour|hours|minute|minutes|second|seconds)'\s*\)",
        _dt_offset,
        s,
        flags=re.IGNORECASE,
    )
    # Parameterized datetime('now', ?) -> UTC formatted string offset
    s = re.sub(
        r"datetime\(\s*'now'\s*,\s*\?\s*\)",
        "TO_CHAR((CURRENT_TIMESTAMP AT TIME ZONE 'UTC') + (?)::interval, 'YYYY-MM-DD HH24:MI:SS')",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"DEFAULT\s+\(\s*datetime\(\s*'now'\s*\)\s*\)", f"DEFAULT ({PG_UTC_NOW_TEXT})", s, flags=re.IGNORECASE)
    s = re.sub(r"datetime\(\s*'now'\s*\)", PG_UTC_NOW_TEXT, s, flags=re.IGNORECASE)
    s = re.sub(r"DEFAULT\s+\(\s*date\(\s*'now'\s*\)\s*\)", "DEFAULT (TO_CHAR(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD'))", s, flags=re.IGNORECASE)
    s = re.sub(r"date\(\s*'now'\s*\)", "TO_CHAR(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD')", s, flags=re.IGNORECASE)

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

    # Replace unquoted ? placeholders with %s and LIKE with ILIKE (matching SQLite case-insensitive LIKE)
    out: list[str] = []
    in_str = False
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "'":
            out.append(ch)
            if in_str and i + 1 < n and s[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_str = not in_str
            i += 1
        elif ch == "?" and not in_str:
            out.append("%s")
            i += 1
        elif not in_str and ch in ("L", "l") and s[i:i + 4].upper() == "LIKE":
            prev_ch = s[i - 1] if i > 0 else " "
            next_ch = s[i + 4] if i + 4 < n else " "
            if not (prev_ch.isalnum() or prev_ch == "_") and not (next_ch.isalnum() or next_ch == "_"):
                out.append("ILIKE")
                i += 4
                continue
            out.append(ch)
            i += 1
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

        if is_insert and not has_returning and "ON CONFLICT" not in pg_sql.upper():
            # Use a SAVEPOINT so tables without an `id` column NEVER roll back uncommitted work
            stripped = pg_sql.rstrip().rstrip(";")
            sp_name = "_texlink_ret_id"
            try:
                cur.execute(f"SAVEPOINT {sp_name}")
                cur.execute(stripped + " RETURNING id", params or None)
                row = cur.fetchone()
                lastrowid = row[0] if row else None
                cur.execute(f"RELEASE SAVEPOINT {sp_name}")
                return _PgCursor(cur, lastrowid=lastrowid)
            except Exception as exc:
                err_msg = str(exc).lower()
                try:
                    cur.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                    cur.execute(f"RELEASE SAVEPOINT {sp_name}")
                except Exception:
                    pass
                # Re-raise real constraint/data errors instead of retrying blindly
                if "column \"id\" does not exist" not in err_msg and "undefinedcolumn" not in type(exc).__name__.lower():
                    raise
                cur = self._conn.cursor()

        cur.execute(pg_sql, params or None)
        return _PgCursor(cur, lastrowid=lastrowid)

    def executescript(self, script: str) -> None:
        for stmt in split_sql_script(script):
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
        min_size=0,
        max_size=3,
        timeout=15.0,
        check=ConnectionPool.check_connection,
        open=True,
    )
    return _POOL


def get_pg_connection(dsn: str) -> PgConnection:
    norm_dsn = normalize_pg_dsn(dsn)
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
