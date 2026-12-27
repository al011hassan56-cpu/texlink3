# TEXLINK — Independent Read-Only Sequence & Export Package Audit

- **Audited Package:** `exports/pg_migration_20261227_090338/`
- **Reference Staging DB (Read-Only):** `backups/staging_pg_20261227_090153/texlink_staging.db`
- **Audit Scope:** Strictly Read-Only (zero edits to `texlink.db`, staging DB, or package files; zero external DB connections; zero env/secret access).

---

## 1. Root Cause of `109` vs `24` Discrepancy (RESOLVED)

**The correct count of `BIGSERIAL` sequences is `109` — NOT `24`.**

The previous audit number (`24`) counted **only the `24` non-empty `AUTOINCREMENT` tables** that had a `setval()` statement emitted by the older exporter (which skipped empty tables). The staging schema actually contains **`109`** `INTEGER PRIMARY KEY AUTOINCREMENT` tables (`24` non-empty + `85` empty = `109`).

### Complete Breakdown of All `116` Tables
| SQLite PK Definition | Count | Mapped PostgreSQL Type | Sequence? |
| --- | --- | --- | --- |
| `INTEGER PRIMARY KEY AUTOINCREMENT` (non-empty) | `24` | `BIGSERIAL` | YES (`24`) |
| `INTEGER PRIMARY KEY AUTOINCREMENT` (empty) | `85` | `BIGSERIAL` | YES (`85`) |
| Plain `INTEGER PRIMARY KEY` (no `AUTOINCREMENT`) | `4` | `BIGINT` | **NO** |
| `TEXT PRIMARY KEY` | `2` | `TEXT` | **NO** |
| Composite Primary Key | `1` | Composite PK | **NO** |
| No Primary Key | `0` | — | — |
| **Total** | **`116`** | — | **`109` sequences** |

### Verified Non-`BIGSERIAL` Integer/Text/Composite PK Tables
- **Plain `INTEGER PRIMARY KEY` → `BIGINT` (correctly NOT converted to `BIGSERIAL`):**
  - `demo_market_settings.id` (1 row, `CHECK(id = 1)`)
  - `demo_wallets.user_id` (0 rows, FK to `users.id`)
  - `notification_preferences.user_id` (0 rows, FK to `users.id`)
  - `user_preferences.user_id` (0 rows, FK to `users.id`)
- **`TEXT PRIMARY KEY` → `TEXT`:**
  - `schema_migrations.version`
  - `system_settings.key`
- **Composite PK:**
  - `role_permissions(role_code, permission_code)`

---

## 2. BIGSERIAL Conversion & Ownership Audit
- **`PG_BIGSERIAL_COUNT`:** `109`
- **Missing `BIGSERIAL` conversions:** `0` (`MISMATCHED_BIGSERIAL = []`)
- **Unexpected / unnecessary `BIGSERIAL` conversions:** `0` (`EXTRA_PG_BIGSERIAL = []`)
- **Sequence ownership in PostgreSQL:** Every column uses native `BIGSERIAL`, which implicitly creates `<table_name>_<col_name>_seq` with `OWNED BY "<table>"."<col>"` so `pg_get_serial_sequence('<table>', '<col>')` resolves deterministically and sequences drop cleanly with their owning table.
- **Identifier length check:** `0` table names exceed PostgreSQL's 63-byte limit.

---

## 3. `setval()` Statements Audit (All `109` Statements)
Every `BIGSERIAL` table has an exact matching statement of the form:
```sql
SELECT CASE WHEN EXISTS (SELECT 1 FROM "<table>")
  THEN setval(pg_get_serial_sequence('<table>', '<col>'), (SELECT MAX("<col>") FROM "<table>"), true)
  ELSE setval(pg_get_serial_sequence('<table>', '<col>'), 1, false)
END;
```
- **Total `setval()` `CASE` blocks:** `109 / 109`
- **Internal table/column name mismatches:** `0`
- **Missing `setval()` for any `BIGSERIAL` column:** `0`
- **Extra `setval()` for any non-`BIGSERIAL` column:** `0`
- **Empty tables (`85`):** Correctly call `setval(seq, 1, false)` so the first inserted row receives `id = 1`.
- **Non-empty tables (`24`):** Correctly call `setval(seq, MAX(id), true)` so the next inserted row receives `MAX(id) + 1`.
- **Note on non-contiguous IDs:** Two tables contain historical ID gaps from SQLite `INSERT OR IGNORE`:
  - `permissions.id`: `rows = 35`, `max_id = 1187` → next PG ID will safely be `1188`.
  - `roles.id`: `rows = 17`, `max_id = 785` → next PG ID will safely be `786`.
  - `setval()` correctly uses `MAX(id)` rather than `COUNT(*)`, preventing primary-key collisions.

---

## 4. Full Cross-Source Package Reconciliation
| Check | Staging DB | Exported SQL | Manifest | Status |
| --- | --- | --- | --- | --- |
| Tables | `116` | `116` | `116` | **MATCH** |
| Total Rows | `325` | `325` (`INSERT`) | `325` | **MATCH (`0` diffs across all 116 tables)** |
| `postgres_verify_counts.sql` tables | `116` | `116` | `116` | **MATCH** |
| Foreign Keys | `243` | `243` | `243` | **MATCH** |
| `CHECK` Constraints | — | `194` | `194` | **MATCH** |
| Triggers (PL/pgSQL) | `6` | `6` | `6` | **MATCH** |
| Unique Indexes | — | `85` | `85` | **MATCH** |
| Non-Unique Indexes | — | `95` | `95` | **MATCH** |
| Constraint names (`437` total) | — | `0` > 63 chars, `0` dups | — | **MATCH** |
| `checksums.sha256` | — | `0` mismatches | — | **PASS** |
| SQLite-isms left (`COLLATE NOCASE`, `AUTOINCREMENT`, `session_replication_role`) | — | `0` | — | **PASS** |

---

## 5. Verdict
- **Is `exports/pg_migration_20261227_090338/` safe to run on an isolated Neon Test Branch?** **YES — `SAFE FOR NEON TEST BRANCH`.**
- **Incorrect `BIGSERIAL` conversions:** **None (`0`).**
- **Incorrect `setval()` statements:** **None (`0`).**
- **Blockers preventing Neon Test Branch execution:** **None.** *(Real PostgreSQL execution itself remains pending until run on an isolated empty Neon Test Branch via `TEST_DATABASE_URL`.)*
