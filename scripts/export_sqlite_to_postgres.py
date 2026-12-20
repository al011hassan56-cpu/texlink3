"""TEXLINK — Safe Read-Only SQLite to PostgreSQL Export Utility.

Reads a SQLite database in read-only mode (NEVER mutates texlink.db) and writes:
  - postgres_schema.sql : PostgreSQL DDL translated from SQLite tables & indexes
  - postgres_data.sql   : Transactional INSERT statements with sequence resets

Usage:
  python scripts/export_sqlite_to_postgres.py --db texlink.db --out exports/pg_migration
"""

import argparse
import os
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

    schema_lines = [
        "-- TEXLINK PostgreSQL Schema (auto-exported from SQLite, read-only)",
        "-- Review constraints/types before applying to production Neon/Supabase PostgreSQL.",
        "BEGIN;",
        "",
    ]
    data_lines = [
        "-- TEXLINK PostgreSQL Data Export",
        "-- Note: Review/sanitize any demo or sensitive records before importing to production.",
        "BEGIN;",
        "SET session_replication_role = 'replica';",
        "",
    ]

    total_rows = 0
    for table in tables:
        cols = cur.execute(f"PRAGMA table_info({pg_quote_ident(table)})").fetchall()
        fks = cur.execute(f"PRAGMA foreign_key_list({pg_quote_ident(table)})").fetchall()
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

        for fk in fks:
            on_del = fk["on_delete"] if fk["on_delete"] and fk["on_delete"] != "NO ACTION" else ""
            fk_clause = (
                f"  FOREIGN KEY ({pg_quote_ident(fk['from'])}) "
                f"REFERENCES {pg_quote_ident(fk['table'])}({pg_quote_ident(fk['to'])})"
            )
            if on_del:
                fk_clause += f" ON DELETE {on_del}"
            col_defs.append(fk_clause)

        schema_lines.append(f"CREATE TABLE IF NOT EXISTS {pg_quote_ident(table)} (")
        schema_lines.append(",\n".join(col_defs))
        schema_lines.append(");")
        schema_lines.append("")

        if include_data:
            rows = cur.execute(f"SELECT * FROM {pg_quote_ident(table)}").fetchall()
            if rows:
                col_names = [c["name"] for c in cols]
                col_list = ", ".join(pg_quote_ident(c) for c in col_names)
                for row in rows:
                    vals = ", ".join(pg_literal(row[c]) for c in col_names)
                    data_lines.append(f"INSERT INTO {pg_quote_ident(table)} ({col_list}) VALUES ({vals});")
                    total_rows += 1
                if seq_col:
                    data_lines.append(
                        f"SELECT setval(pg_get_serial_sequence('{table}', '{seq_col}'), "
                        f"COALESCE((SELECT MAX({pg_quote_ident(seq_col)}) FROM {pg_quote_ident(table)}), 1));"
                    )
                data_lines.append("")

    # Export non-auto indexes
    indexes = cur.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name"
    ).fetchall()
    for idx in indexes:
        idx_sql = idx["sql"].strip()
        if not idx_sql.upper().startswith("CREATE UNIQUE INDEX IF NOT EXISTS") and not idx_sql.upper().startswith("CREATE INDEX IF NOT EXISTS"):
            idx_sql = re.sub(r"^CREATE\s+(UNIQUE\s+)?INDEX\s+", r"CREATE \1INDEX IF NOT EXISTS ", idx_sql, flags=re.IGNORECASE)
        schema_lines.append(idx_sql + ";")
    schema_lines.extend(["", "COMMIT;", ""])
    data_lines.extend(["SET session_replication_role = 'origin';", "COMMIT;", ""])

    schema_file = out_path / "postgres_schema.sql"
    schema_file.write_text("\n".join(schema_lines), encoding="utf-8")

    data_file = None
    if include_data:
        data_file = out_path / "postgres_data.sql"
        data_file.write_text("\n".join(data_lines), encoding="utf-8")

    conn.close()
    return {
        "tables": len(tables),
        "indexes": len(indexes),
        "rows_exported": total_rows,
        "schema_file": str(schema_file),
        "data_file": str(data_file) if data_file else None,
    }


def main():
    parser = argparse.ArgumentParser(description="Export TEXLINK SQLite DB to PostgreSQL SQL scripts (read-only).")
    parser.add_argument("--db", default="texlink.db", help="Path to source SQLite DB")
    parser.add_argument("--out", default="exports/pg_migration", help="Output directory")
    parser.add_argument("--schema-only", action="store_true", help="Export DDL schema only without row data")
    args = parser.parse_args()

    result = export_sqlite(args.db, args.out, include_data=not args.schema_only)
    print(f"Export complete: tables={result['tables']}, indexes={result['indexes']}, rows={result['rows_exported']}")
    print(f"  Schema: {result['schema_file']}")
    if result["data_file"]:
        print(f"  Data:   {result['data_file']}")


if __name__ == "__main__":
    main()
