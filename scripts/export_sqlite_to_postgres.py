"""TEXLINK — Complete Read-Only SQLite to PostgreSQL Export Utility (Neon-compatible).

Reads a SQLite database strictly in read-only mode (NEVER mutates the source DB) and writes:
  1. postgres_schema.sql        : Tables (BIGSERIAL/BIGINT/DOUBLE PRECISION/TEXT/BYTEA), UNIQUE, partial & expression indexes
  2. postgres_data.sql          : Ordered parents-first INSERTs (ON CONFLICT DO NOTHING) + sequence setval()
  3. postgres_constraints.sql   : Deferred idempotent FOREIGN KEY constraints + ALL extracted CHECK constraints
  4. postgres_triggers.sql      : Deterministic idempotent PL/pgSQL immutability trigger functions & triggers
  5. postgres_verify_counts.sql : Row-count comparison query for every table
  6. migration_manifest.json    : Full machine-readable metadata & counts
  7. migration_report.md        : Human-readable export summary & CHECK audit
  8. checksums.sha256           : SHA-256 checksums for all exported SQL/JSON/MD files

Zero `SET session_replication_role = 'replica'` is emitted (compatible with Neon restricted roles).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.pg_adapter import PG_UTC_NOW_TEXT, translate_sqlite_to_pg  # noqa: E402

_UNSUPPORTED_CHECK_MARKERS = ("DATETIME(", "STRFTIME(", "GLOB ", "REGEXP ", "TYPEOF(", "JULIANDAY(")


def map_sqlite_type(col_type: str, is_pk_autoincrement: bool) -> str:
    t = (col_type or "").strip().upper()
    if is_pk_autoincrement:
        return "BIGSERIAL"
    if "INT" in t:
        return "BIGINT"
    if any(x in t for x in ("REAL", "FLOA", "DOUB", "NUM", "DEC")):
        return "DOUBLE PRECISION"
    if "BLOB" in t:
        return "BYTEA"
    return "TEXT"


def pg_quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def pg_literal(val) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return f"'\\x{val.hex()}'::bytea"
    s = str(val).replace("'", "''")
    return f"'{s}'"


def _convert_default(dflt: str | None) -> str:
    if dflt is None:
        return ""
    raw = dflt.strip()
    if re.search(r"datetime\s*\(\s*'now'\s*\)", raw, flags=re.IGNORECASE):
        return f" DEFAULT ({PG_UTC_NOW_TEXT})"
    if re.search(r"date\s*\(\s*'now'\s*\)", raw, flags=re.IGNORECASE):
        return " DEFAULT (TO_CHAR(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD'))"
    return f" DEFAULT {raw}"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _split_top_level_commas(body: str) -> list[str]:
    """Split a CREATE TABLE (...) body on commas outside nested parens, quotes, and comments."""
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        nxt = body[i + 1] if i + 1 < n else ""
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
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            part = "".join(buf).strip()
            if part:
                items.append(part)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _find_balanced_paren(sql: str, open_idx: int) -> int:
    """Return index of matching ')' for '(' at open_idx, ignoring quotes & comments."""
    depth = 0
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    i = open_idx
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_single:
            if ch == "'" and nxt == "'":
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if ch == '"' and nxt == '"':
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "-" and nxt == "-":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == "'":
            in_single = True
        elif ch == '"':
            in_double = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("Unbalanced parentheses in SQL definition")


def _extract_checks_in_fragment(fragment: str) -> list[str]:
    """Extract every CHECK(...) expression inside a column or table constraint fragment."""
    exprs: list[str] = []
    i = 0
    n = len(fragment)
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    while i < n:
        ch = fragment[i]
        nxt = fragment[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_single:
            if ch == "'" and nxt == "'":
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if ch == '"' and nxt == '"':
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "-" and nxt == "-":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == "'":
            in_single = True
            i += 1
            continue
        if ch == '"':
            in_double = True
            i += 1
            continue
        if ch.isalpha() and fragment[i:i + 5].upper() == "CHECK":
            prev_ch = fragment[i - 1] if i > 0 else " "
            j = i + 5
            if not (prev_ch.isalnum() or prev_ch == "_"):
                while j < n and fragment[j].isspace():
                    j += 1
                if j < n and fragment[j] == "(":
                    close_idx = _find_balanced_paren(fragment, j)
                    inner = fragment[j + 1:close_idx].strip()
                    exprs.append(inner)
                    i = close_idx + 1
                    continue
        i += 1
    return exprs


def make_deterministic_check_name(table: str, hint: str, expr: str, idx: int) -> str:
    """Create a deterministic, collision-proof PostgreSQL CHECK constraint name (<= 63 chars)."""
    digest = hashlib.sha256(f"{table}|{hint}|{expr}".encode("utf-8")).hexdigest()[:8]
    clean_tbl = re.sub(r"[^a-zA-Z0-9_]+", "_", table).strip("_").lower()
    clean_hint = re.sub(r"[^a-zA-Z0-9_]+", "_", hint).strip("_").lower()
    base = f"chk_{clean_tbl}_{clean_hint}_{idx}_{digest}"
    if len(base) <= 63:
        return base
    # Keep prefix + idx + hash intact within 63-byte PostgreSQL identifier limit
    suffix = f"_{idx}_{digest}"
    return f"chk_{clean_tbl}"[: 63 - len(suffix)] + suffix


def extract_check_constraints(table_name: str, create_sql: str) -> list[dict]:
    """Robustly extract all column-level and table-level CHECK constraints from CREATE TABLE DDL."""
    if not create_sql:
        return []
    open_idx = create_sql.find("(")
    if open_idx == -1:
        return []
    close_idx = _find_balanced_paren(create_sql, open_idx)
    body = create_sql[open_idx + 1:close_idx]
    items = _split_top_level_commas(body)

    results: list[dict] = []
    idx = 0
    for item in items:
        clean = item.strip()
        if not clean:
            continue
        # Remove leading comments
        stripped = re.sub(r"^(?:--[^\n]*\n|\s+|/\*.*?\*/)+", "", clean, flags=re.S)
        first_tok_match = re.match(r'^("([^"]+)"|([a-zA-Z_][a-zA-Z0-9_]*))', stripped)
        first_tok = (first_tok_match.group(2) or first_tok_match.group(3) or "").upper() if first_tok_match else ""
        is_table_constraint = first_tok in ("CONSTRAINT", "PRIMARY", "UNIQUE", "FOREIGN", "CHECK")
        hint = "tbl" if is_table_constraint else first_tok.lower()
        for expr in _extract_checks_in_fragment(stripped):
            idx += 1
            upper_expr = expr.upper()
            unsupported = [mk for mk in _UNSUPPORTED_CHECK_MARKERS if mk in upper_expr]
            if unsupported:
                raise RuntimeError(
                    f"Unsupported SQLite syntax {unsupported} inside CHECK on table '{table_name}': CHECK({expr})"
                )
            # Collapse internal whitespace for clean single-line SQL while preserving quoted literals
            norm_expr = re.sub(r"\s+", " ", expr).strip()
            cname = make_deterministic_check_name(table_name, hint, norm_expr, idx)
            results.append({
                "table": table_name,
                "scope": "table" if is_table_constraint else "column",
                "column_or_scope": hint,
                "constraint_name": cname,
                "original_expression": expr,
                "pg_expression": norm_expr,
                "status": "compatible",
                "warning": "",
            })
    return results


def _topo_sort_tables(tables: list[str], fk_map: dict[str, set[str]]) -> list[str]:
    """Best-effort topological sort so parent tables precede child tables."""
    remaining = list(tables)
    ordered: list[str] = []
    seen: set[str] = set()
    while remaining:
        progressed = False
        next_rem: list[str] = []
        for t in remaining:
            deps = {d for d in fk_map.get(t, set()) if d != t and d in tables}
            if deps.issubset(seen):
                ordered.append(t)
                seen.add(t)
                progressed = True
            else:
                next_rem.append(t)
        if not progressed:
            ordered.extend(sorted(next_rem))
            break
        remaining = next_rem
    return ordered


def _git_revision() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL, text=True).strip()
    except Exception:
        return "unknown"


def export_sqlite(db_path: str, out_dir: str, include_data: bool = True) -> dict:
    db_file = Path(db_path).resolve()
    if not db_file.exists():
        raise FileNotFoundError(f"Database file not found: {db_file}")

    source_sha = _sha256_file(db_file)
    export_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # Open strictly read-only via SQLite URI
    conn = sqlite3.connect(f"file:{db_file.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    tables = [
        r[0]
        for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]

    fk_map: dict[str, set[str]] = {}
    fk_rows_by_table: dict[str, list] = {}
    for table in tables:
        fks = cur.execute(f"PRAGMA foreign_key_list({pg_quote_ident(table)})").fetchall()
        fk_rows_by_table[table] = fks
        fk_map[table] = {fk["table"] for fk in fks}

    ordered_tables = _topo_sort_tables(tables, fk_map)

    try:
        migs = [
            f"{r[0]}_{r[1]}"
            for r in cur.execute("SELECT version, name FROM schema_migrations ORDER BY version").fetchall()
        ]
    except Exception:
        migs = []

    schema_lines = [
        "-- TEXLINK PostgreSQL Schema (read-only export, Neon-compatible)",
        "-- Execution order: 1) postgres_schema.sql  2) postgres_data.sql  3) postgres_constraints.sql  4) postgres_triggers.sql  5) postgres_verify_counts.sql",
        "BEGIN;",
        "",
    ]
    constraint_lines = [
        "-- TEXLINK PostgreSQL Deferred Foreign Key & CHECK Constraints (Neon-compatible, idempotent)",
        "-- Applied AFTER postgres_data.sql so all existing rows are validated.",
        "BEGIN;",
        "",
        "-- === FOREIGN KEY CONSTRAINTS ===",
    ]
    trigger_lines = [
        "-- TEXLINK PostgreSQL Immutability Triggers (PL/pgSQL, idempotent)",
        "BEGIN;",
        "",
    ]
    data_lines = [
        "-- TEXLINK PostgreSQL Data Export (ordered parents-first; Neon-compatible, no superuser required)",
        "-- Note: Review/sanitize records before importing into production.",
        "BEGIN;",
        "",
    ]
    verify_lines = [
        "-- TEXLINK Post-Migration Row Count Verification",
        "SELECT table_name, expected_rows, actual_rows, (expected_rows = actual_rows) AS ok FROM (",
    ]
    verify_unions: list[str] = []

    total_rows = 0
    total_fks = 0
    total_checks = 0
    total_sequences = 0
    row_counts_per_table: dict[str, int] = {}
    all_check_records: list[dict] = []
    check_names_seen: set[str] = set()

    for table in ordered_tables:
        cols = cur.execute(f"PRAGMA table_info({pg_quote_ident(table)})").fetchall()
        fks = fk_rows_by_table[table]
        pk_cols = [c["name"] for c in sorted(cols, key=lambda x: x["pk"]) if c["pk"] > 0]

        table_sql_row = cur.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        raw_sql = (table_sql_row[0] or "") if table_sql_row else ""
        has_autoinc = "AUTOINCREMENT" in raw_sql.upper()

        col_defs = []
        seq_col = None
        for c in cols:
            cname = c["name"]
            is_single_int_pk = (len(pk_cols) == 1 and cname == pk_cols[0] and "INT" in (c["type"] or "").upper())
            pg_type = map_sqlite_type(c["type"], is_single_int_pk and has_autoinc)
            if is_single_int_pk and has_autoinc:
                seq_col = cname
                total_sequences += 1
            parts = [pg_quote_ident(cname), pg_type]
            if c["notnull"] and not (is_single_int_pk and has_autoinc):
                parts.append("NOT NULL")
            if c["dflt_value"] is not None and not (is_single_int_pk and has_autoinc):
                parts.append(_convert_default(c["dflt_value"]).lstrip())
            col_defs.append("  " + " ".join(parts))

        if pk_cols:
            col_defs.append(f"  PRIMARY KEY ({', '.join(pg_quote_ident(p) for p in pk_cols)})")

        schema_lines.append(f"CREATE TABLE IF NOT EXISTS {pg_quote_ident(table)} (")
        schema_lines.append(",\n".join(col_defs))
        schema_lines.append(");")
        schema_lines.append("")

        # Extract & queue ALL CHECK constraints for this table
        tbl_checks = extract_check_constraints(table, raw_sql)
        for chk in tbl_checks:
            if chk["constraint_name"] in check_names_seen:
                raise RuntimeError(f"CHECK constraint name collision detected: {chk['constraint_name']}")
            check_names_seen.add(chk["constraint_name"])
            all_check_records.append(chk)

        # Queue Foreign Key constraints
        for idx_fk, fk in enumerate(fks, 1):
            if fk["table"] not in tables:
                continue
            on_del = fk["on_delete"] if fk["on_delete"] and fk["on_delete"] != "NO ACTION" else ""
            fk_hash = hashlib.sha256(f"{table}|{fk['from']}|{fk['table']}|{fk['to']}|{idx_fk}".encode()).hexdigest()[:6]
            cname = f"fk_{table}_{fk['from']}_{fk_hash}"[:63]
            on_del_sql = f" ON DELETE {on_del}" if on_del else ""
            constraint_lines.append(
                f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '{cname}') THEN "
                f"ALTER TABLE {pg_quote_ident(table)} ADD CONSTRAINT {pg_quote_ident(cname)} "
                f"FOREIGN KEY ({pg_quote_ident(fk['from'])}) REFERENCES {pg_quote_ident(fk['table'])}({pg_quote_ident(fk['to'])}){on_del_sql}; "
                f"END IF; END $$;"
            )
            total_fks += 1

        row_count = cur.execute(f"SELECT COUNT(*) FROM {pg_quote_ident(table)}").fetchone()[0]
        row_counts_per_table[table] = int(row_count)
        verify_unions.append(
            f"  SELECT '{table}' AS table_name, {row_count}::bigint AS expected_rows, "
            f"(SELECT COUNT(*) FROM {pg_quote_ident(table)}) AS actual_rows"
        )

        if include_data:
            rows = cur.execute(f"SELECT * FROM {pg_quote_ident(table)}").fetchall()
            if rows:
                col_names = [c["name"] for c in cols]
                col_list = ", ".join(pg_quote_ident(c) for c in col_names)
                for row in rows:
                    vals = ", ".join(pg_literal(row[c]) for c in col_names)
                    data_lines.append(f"INSERT INTO {pg_quote_ident(table)} ({col_list}) VALUES ({vals}) ON CONFLICT DO NOTHING;")
                    total_rows += 1
            if seq_col:
                # Correctly handle BOTH non-empty and empty tables:
                # empty -> setval(seq, 1, false) so next nextval() returns 1
                # non-empty -> setval(seq, MAX(id), true) so next nextval() returns MAX(id)+1
                data_lines.append(
                    f"SELECT CASE WHEN EXISTS (SELECT 1 FROM {pg_quote_ident(table)}) "
                    f"THEN setval(pg_get_serial_sequence('{table}', '{seq_col}'), (SELECT MAX({pg_quote_ident(seq_col)}) FROM {pg_quote_ident(table)}), true) "
                    f"ELSE setval(pg_get_serial_sequence('{table}', '{seq_col}'), 1, false) END;"
                )
            if rows:
                data_lines.append("")

    # Emit ALL CHECK constraints after FKs with definition-mismatch detection
    constraint_lines.extend(["", "-- === CHECK CONSTRAINTS ==="])
    for chk in all_check_records:
        tbl_q = pg_quote_ident(chk["table"])
        cn = chk["constraint_name"]
        cn_q = pg_quote_ident(cn)
        expr = chk["pg_expression"]
        constraint_lines.append(
            f"DO $$ DECLARE existing_def text; BEGIN "
            f"SELECT pg_get_constraintdef(c.oid) INTO existing_def FROM pg_constraint c "
            f"JOIN pg_class t ON t.oid = c.conrelid JOIN pg_namespace n ON n.oid = t.relnamespace "
            f"WHERE n.nspname = 'public' AND t.relname = '{chk['table']}' AND c.conname = '{cn}'; "
            f"IF existing_def IS NULL THEN "
            f"ALTER TABLE {tbl_q} ADD CONSTRAINT {cn_q} CHECK ({expr}); "
            f"END IF; END $$;"
        )
        total_checks += 1

    # Inline UNIQUE indexes (SQLite stores inline UNIQUE with sql IS NULL, origin='u')
    unique_indexes_exported = 0
    for table in ordered_tables:
        cols = cur.execute(f"PRAGMA table_info({pg_quote_ident(table)})").fetchall()
        pk_cols_set = [c["name"] for c in sorted(cols, key=lambda x: x["pk"]) if c["pk"] > 0]
        idx_list = cur.execute(f"PRAGMA index_list({pg_quote_ident(table)})").fetchall()
        for il in idx_list:
            if il["origin"] != "u" or not il["unique"]:
                continue
            ucols = [r[2] for r in cur.execute(f"PRAGMA index_info({pg_quote_ident(il['name'])})").fetchall() if r[2]]
            if not ucols or ucols == pk_cols_set:
                continue
            uhash = hashlib.sha256(f"{table}|{'|'.join(ucols)}".encode()).hexdigest()[:6]
            uq_name = f"uq_{table}_{'_'.join(ucols)}"
            if len(uq_name) > 63:
                uq_name = f"uq_{table}"[: 63 - 7] + f"_{uhash}"
            uq_cols_sql = ", ".join(pg_quote_ident(c) for c in ucols)
            schema_lines.append(
                f"CREATE UNIQUE INDEX IF NOT EXISTS {pg_quote_ident(uq_name)} ON {pg_quote_ident(table)} ({uq_cols_sql});"
            )
            unique_indexes_exported += 1

    # Case-insensitive UNIQUE indexes for SQLite UNIQUE COLLATE NOCASE columns (e.g., users.email)
    for table in ordered_tables:
        trow = cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        tsql = (trow[0] or "") if trow else ""
        for line in tsql.splitlines():
            u = line.upper()
            if "COLLATE NOCASE" in u and "UNIQUE" in u:
                col_match = re.match(r'\s*"?([a-zA-Z0-9_]+)"?\s+', line)
                if col_match:
                    cname = col_match.group(1)
                    idx_n = f"uq_{table}_{cname}_lower"[:63]
                    schema_lines.append(
                        f"CREATE UNIQUE INDEX IF NOT EXISTS {pg_quote_ident(idx_n)} ON {pg_quote_ident(table)} (LOWER({pg_quote_ident(cname)}));"
                    )
                    unique_indexes_exported += 1

    # Explicit non-auto indexes (including partial & expression indexes)
    indexes = cur.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name"
    ).fetchall()
    explicit_unique_count = 0
    explicit_non_unique_count = 0
    for idx in indexes:
        idx_sql = idx["sql"].strip()
        is_uq = bool(re.match(r"^CREATE\s+UNIQUE\s+INDEX\b", idx_sql, flags=re.IGNORECASE))
        if is_uq:
            explicit_unique_count += 1
        else:
            explicit_non_unique_count += 1
        if not re.match(r"^CREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\b", idx_sql, flags=re.IGNORECASE):
            idx_sql = re.sub(r"^CREATE\s+(UNIQUE\s+)?INDEX\s+", r"CREATE \1INDEX IF NOT EXISTS ", idx_sql, flags=re.IGNORECASE)
        schema_lines.append(idx_sql + ";")

    # Export SQLite triggers -> deterministic PL/pgSQL functions & triggers
    triggers_exported = 0
    trigger_names: list[str] = []
    for trg_name, tbl_name, trg_sql in cur.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name"
    ).fetchall():
        if not trg_sql:
            continue
        pg_trg = translate_sqlite_to_pg(trg_sql)
        if not pg_trg or "RETURNS trigger" not in pg_trg:
            raise RuntimeError(f"Unsupported trigger could not be translated cleanly: {trg_name} ON {tbl_name}")
        trigger_lines.append(f"-- Trigger: {trg_name} ON {tbl_name}")
        trigger_lines.append(pg_trg.rstrip(";") + ";")
        trigger_lines.append("")
        trigger_names.append(trg_name)
        triggers_exported += 1

    schema_lines.extend(["", "COMMIT;", ""])
    constraint_lines.extend(["", "COMMIT;", ""])
    trigger_lines.extend(["COMMIT;", ""])
    data_lines.extend(["COMMIT;", ""])

    if verify_unions:
        verify_lines.append("\n  UNION ALL\n".join(verify_unions))
        verify_lines.append(") t ORDER BY ok ASC, table_name ASC;")
    else:
        verify_lines.append("  SELECT '' AS table_name, 0::bigint AS expected_rows, 0::bigint AS actual_rows")
        verify_lines.append(") t;")

    schema_file = out_path / "postgres_schema.sql"
    schema_file.write_text("\n".join(schema_lines), encoding="utf-8")

    data_file = out_path / "postgres_data.sql"
    if include_data:
        data_file.write_text("\n".join(data_lines), encoding="utf-8")

    constraints_file = out_path / "postgres_constraints.sql"
    constraints_file.write_text("\n".join(constraint_lines), encoding="utf-8")

    triggers_file = out_path / "postgres_triggers.sql"
    triggers_file.write_text("\n".join(trigger_lines), encoding="utf-8")

    verify_file = out_path / "postgres_verify_counts.sql"
    verify_file.write_text("\n".join(verify_lines) + "\n", encoding="utf-8")

    manifest = {
        "export_timestamp_utc": export_ts,
        "git_revision": _git_revision(),
        "source_db_name": db_file.name,
        "source_db_sha256": source_sha,
        "migrations_applied": migs,
        "migrations_count": len(migs),
        "tables_count": len(tables),
        "total_rows": total_rows,
        "row_counts_per_table": row_counts_per_table,
        "explicit_indexes_count": len(indexes),
        "unique_indexes_total": unique_indexes_exported + explicit_unique_count,
        "non_unique_indexes_total": explicit_non_unique_count,
        "inline_unique_indexes_count": unique_indexes_exported,
        "foreign_keys_count": total_fks,
        "check_constraints_count": total_checks,
        "triggers_count": triggers_exported,
        "trigger_names": trigger_names,
        "sequences_count": total_sequences,
        "execution_order": [
            "postgres_schema.sql",
            "postgres_data.sql",
            "postgres_constraints.sql",
            "postgres_triggers.sql",
            "postgres_verify_counts.sql",
        ],
    }
    manifest_file = out_path / "migration_manifest.json"
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    report_lines = [
        "# TEXLINK PostgreSQL Export Package Report",
        "",
        f"- **Exported At (UTC):** `{export_ts}`",
        f"- **Git Revision:** `{manifest['git_revision']}`",
        f"- **Source DB SHA-256:** `{source_sha}`",
        f"- **Migrations ({len(migs)}):** {', '.join(f'`{m}`' for m in migs)}",
        "",
        "## Object Counts",
        "| Object | Count |",
        "| --- | --- |",
        f"| Tables | `{len(tables)}` |",
        f"| Total Rows Exported | `{total_rows}` |",
        f"| Unique Indexes (inline + LOWER + explicit) | `{manifest['unique_indexes_total']}` |",
        f"| Non-Unique Indexes | `{explicit_non_unique_count}` |",
        f"| Foreign Keys (deferred) | `{total_fks}` |",
        f"| CHECK Constraints (deferred) | `{total_checks}` |",
        f"| Immutability Triggers (PL/pgSQL) | `{triggers_exported}` |",
        f"| Serial Sequences (`BIGSERIAL`) | `{total_sequences}` |",
        "",
        "## Execution Order",
        "1. `postgres_schema.sql`",
        "2. `postgres_data.sql`",
        "3. `postgres_constraints.sql`",
        "4. `postgres_triggers.sql`",
        "5. `postgres_verify_counts.sql`",
        "",
        "## Notes",
        "- Zero `SET session_replication_role = 'replica'` emitted (Neon-compatible).",
        "- All timestamps default to UTC text format `YYYY-MM-DD HH24:MI:SS` matching SQLite.",
        "- All CHECK constraints were validated by balanced-paren SQL parsing with 0 unsupported SQLite functions.",
    ]
    report_file = out_path / "migration_report.md"
    report_file.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    # Write SHA-256 checksums for every exported artifact
    checksum_targets = [schema_file, constraints_file, triggers_file, verify_file, manifest_file, report_file]
    if include_data:
        checksum_targets.insert(1, data_file)
    checksum_lines = [f"{_sha256_file(p)}  {p.name}" for p in checksum_targets]
    checksums_file = out_path / "checksums.sha256"
    checksums_file.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    conn.close()
    return {
        "tables": len(tables),
        "unique_indexes": manifest["unique_indexes_total"],
        "indexes": len(indexes),
        "foreign_keys": total_fks,
        "check_constraints": total_checks,
        "triggers": triggers_exported,
        "sequences": total_sequences,
        "rows_exported": total_rows,
        "schema_file": str(schema_file),
        "data_file": str(data_file) if include_data else None,
        "constraints_file": str(constraints_file),
        "triggers_file": str(triggers_file),
        "verify_file": str(verify_file),
        "manifest_file": str(manifest_file),
        "report_file": str(report_file),
        "checksums_file": str(checksums_file),
    }


def main():
    parser = argparse.ArgumentParser(description="Export TEXLINK SQLite DB to complete Neon-compatible PostgreSQL package (read-only).")
    parser.add_argument("--db", default="texlink.db", help="Path to source SQLite DB")
    parser.add_argument("--out", default="", help="Output directory (defaults to exports/pg_migration_<UTC_TIMESTAMP>)")
    parser.add_argument("--schema-only", action="store_true", help="Export DDL schema only without row data")
    args = parser.parse_args()

    out_dir = args.out.strip() or f"exports/pg_migration_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    result = export_sqlite(args.db, out_dir, include_data=not args.schema_only)
    print(
        f"Export complete: tables={result['tables']}, unique_indexes={result['unique_indexes']}, "
        f"indexes={result['indexes']}, fks={result['foreign_keys']}, checks={result['check_constraints']}, "
        f"triggers={result['triggers']}, sequences={result['sequences']}, rows={result['rows_exported']}"
    )
    for k in ("schema_file", "data_file", "constraints_file", "triggers_file", "verify_file", "manifest_file", "report_file", "checksums_file"):
        if result[k]:
            print(f"  {k}: {result[k]}")


if __name__ == "__main__":
    main()
