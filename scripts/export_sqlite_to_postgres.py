"""TEXLINK — Safe Read-Only SQLite to PostgreSQL Export Utility (Neon-compatible).

Reads a SQLite database in read-only mode (NEVER mutates texlink.db) and writes:
  - postgres_schema.sql      : PostgreSQL DDL (tables + indexes) without forward-ref failures
  - postgres_data.sql        : Transactional INSERT statements with sequence resets
  - postgres_constraints.sql : Deferred ALTER TABLE ... FOREIGN KEY constraints (safe on Neon without superuser!)
  - pg_verify_counts.sql     : Post-migration row-count verification query

No `SET session_replication_role = 'replica'` is emitted, so exports apply cleanly on
Neon PostgreSQL, Supabase PostgreSQL, and restricted managed roles.

Usage:
  python scripts/export_sqlite_to_postgres.py --db texlink.db --out exports/pg_migration
"""

import argparse
import re
import sqlite3
from pathlib import Path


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
        return " DEFAULT CURRENT_TIMESTAMP"
    if re.search(r"date\s*\(\s*'now'\s*\)", raw, flags=re.IGNORECASE):
        return " DEFAULT CURRENT_DATE"
    return f" DEFAULT {raw}"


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
            # Break cycles deterministically (constraints are applied after data load anyway)
            ordered.extend(sorted(next_rem))
            break
        remaining = next_rem
    return ordered


def export_sqlite(db_path: str, out_dir: str, include_data: bool = True) -> dict:
    db_file = Path(db_path).resolve()
    if not db_file.exists():
        raise FileNotFoundError(f"Database file not found: {db_file}")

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

    schema_lines = [
        "-- TEXLINK PostgreSQL Schema (auto-exported from SQLite, read-only, Neon-compatible)",
        "-- Apply order: 1) postgres_schema.sql  2) postgres_data.sql  3) postgres_constraints.sql  4) postgres_triggers.sql  5) pg_verify_counts.sql",
        "BEGIN;",
        "",
    ]
    constraint_lines = [
        "-- TEXLINK PostgreSQL Deferred Foreign Key Constraints (Neon-compatible, no superuser required)",
        "BEGIN;",
        "",
    ]
    trigger_lines = [
        "-- TEXLINK PostgreSQL Immutability Triggers (PL/pgSQL translated from SQLite triggers)",
        "BEGIN;",
        "",
    ]
    data_lines = [
        "-- TEXLINK PostgreSQL Data Export (ordered parents-first; Neon-compatible, no superuser required)",
        "-- Note: Review/sanitize any demo or sensitive records before importing to production.",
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

        for idx_fk, fk in enumerate(fks, 1):
            if fk["table"] not in tables:
                continue
            on_del = fk["on_delete"] if fk["on_delete"] and fk["on_delete"] != "NO ACTION" else ""
            cname = f"fk_{table}_{fk['from']}_{idx_fk}"[:63]
            on_del_sql = f" ON DELETE {on_del}" if on_del else ""
            constraint_lines.append(
                f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '{cname}') THEN "
                f"ALTER TABLE {pg_quote_ident(table)} ADD CONSTRAINT {pg_quote_ident(cname)} "
                f"FOREIGN KEY ({pg_quote_ident(fk['from'])}) REFERENCES {pg_quote_ident(fk['table'])}({pg_quote_ident(fk['to'])}){on_del_sql}; "
                f"END IF; END $$;"
            )
            total_fks += 1

        row_count = cur.execute(f"SELECT COUNT(*) FROM {pg_quote_ident(table)}").fetchone()[0]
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
                    data_lines.append(
                        f"SELECT setval(pg_get_serial_sequence('{table}', '{seq_col}'), "
                        f"COALESCE((SELECT MAX({pg_quote_ident(seq_col)}) FROM {pg_quote_ident(table)}), 1));"
                    )
                data_lines.append("")

    # Export non-auto indexes AND inline UNIQUE constraints (SQLite stores them with sql IS NULL, origin='u')
    unique_constraints_exported = 0
    for table in ordered_tables:
        cols = cur.execute(f"PRAGMA table_info({pg_quote_ident(table)})").fetchall()
        pk_cols_set = [c["name"] for c in sorted(cols, key=lambda x: x["pk"]) if c["pk"] > 0]
        idx_list = cur.execute(f"PRAGMA index_list({pg_quote_ident(table)})").fetchall()
        for il in idx_list:
            # origin == 'u' means inline UNIQUE constraint; skip 'pk' (handled by PRIMARY KEY) and 'c' (explicit CREATE INDEX below)
            if il["origin"] != "u" or not il["unique"]:
                continue
            ucols = [r[2] for r in cur.execute(f"PRAGMA index_info({pg_quote_ident(il['name'])})").fetchall() if r[2]]
            if not ucols or ucols == pk_cols_set:
                continue
            uq_name = f"uq_{table}_{'_'.join(ucols)}"[:63]
            uq_cols_sql = ", ".join(pg_quote_ident(c) for c in ucols)
            schema_lines.append(
                f"CREATE UNIQUE INDEX IF NOT EXISTS {pg_quote_ident(uq_name)} ON {pg_quote_ident(table)} ({uq_cols_sql});"
            )
            unique_constraints_exported += 1

    # Export case-insensitive UNIQUE index for SQLite UNIQUE COLLATE NOCASE columns (e.g. users.email)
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
                        f'CREATE UNIQUE INDEX IF NOT EXISTS {pg_quote_ident(idx_n)} ON {pg_quote_ident(table)} (LOWER({pg_quote_ident(cname)}));'
                    )
                    unique_constraints_exported += 1

    # Export SQLite immutability triggers -> PostgreSQL PL/pgSQL
    triggers_exported = 0
    from app.pg_adapter import translate_sqlite_to_pg as _xlate_pg
    for trg_name, tbl_name, trg_sql in cur.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name"
    ).fetchall():
        if not trg_sql:
            continue
        pg_trg = _xlate_pg(trg_sql)
        if pg_trg and "RETURNS trigger" in pg_trg:
            trigger_lines.append(f"-- Trigger: {trg_name} ON {tbl_name}")
            trigger_lines.append(pg_trg.rstrip(";") + ";")
            trigger_lines.append("")
            triggers_exported += 1

    indexes = cur.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name"
    ).fetchall()
    for idx in indexes:
        idx_sql = idx["sql"].strip()
        if not idx_sql.upper().startswith("CREATE UNIQUE INDEX IF NOT EXISTS") and not idx_sql.upper().startswith("CREATE INDEX IF NOT EXISTS"):
            idx_sql = re.sub(r"^CREATE\s+(UNIQUE\s+)?INDEX\s+", r"CREATE \1INDEX IF NOT EXISTS ", idx_sql, flags=re.IGNORECASE)
        schema_lines.append(idx_sql + ";")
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

    constraints_file = out_path / "postgres_constraints.sql"
    constraints_file.write_text("\n".join(constraint_lines), encoding="utf-8")

    triggers_file = out_path / "postgres_triggers.sql"
    triggers_file.write_text("\n".join(trigger_lines), encoding="utf-8")

    verify_file = out_path / "pg_verify_counts.sql"
    verify_file.write_text("\n".join(verify_lines) + "\n", encoding="utf-8")

    data_file = None
    if include_data:
        data_file = out_path / "postgres_data.sql"
        data_file.write_text("\n".join(data_lines), encoding="utf-8")

    conn.close()
    return {
        "tables": len(tables),
        "unique_indexes": unique_constraints_exported,
        "indexes": len(indexes),
        "foreign_keys": total_fks,
        "triggers": triggers_exported,
        "rows_exported": total_rows,
        "schema_file": str(schema_file),
        "constraints_file": str(constraints_file),
        "triggers_file": str(triggers_file),
        "verify_file": str(verify_file),
        "data_file": str(data_file) if data_file else None,
    }


def main():
    parser = argparse.ArgumentParser(description="Export TEXLINK SQLite DB to Neon-compatible PostgreSQL SQL scripts (read-only).")
    parser.add_argument("--db", default="texlink.db", help="Path to source SQLite DB")
    parser.add_argument("--out", default="exports/pg_migration", help="Output directory")
    parser.add_argument("--schema-only", action="store_true", help="Export DDL schema only without row data")
    args = parser.parse_args()

    result = export_sqlite(args.db, args.out, include_data=not args.schema_only)
    print(
        f"Export complete: tables={result['tables']}, unique_indexes={result['unique_indexes']}, "
        f"indexes={result['indexes']}, fks={result['foreign_keys']}, triggers={result['triggers']}, rows={result['rows_exported']}"
    )
    print(f"  1. Schema:      {result['schema_file']}")
    if result["data_file"]:
        print(f"  2. Data:        {result['data_file']}")
    print(f"  3. Constraints: {result['constraints_file']}")
    print(f"  4. Triggers:    {result['triggers_file']}")
    print(f"  5. Verify:      {result['verify_file']}")


if __name__ == "__main__":
    main()
