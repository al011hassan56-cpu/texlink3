# TEXLINK — Database Migration Baseline Report

- **Timestamp (UTC):** `20261227_090153`
- **Git HEAD:** `8bf04a7` (untracked `src/` and `texlink/` left untouched)
- **`.gitignore` Safety Audit:** Verified exclusions for `.env`, `.env.*`, `*.db`, `*.db-wal`, `*.db-shm`, `*.sqlite`, `*.sqlite3`, `texlink.db`, `backups/`, `exports/`, `postgres_data.sql`, `*.pem`, `*.key`.

## Original Database (`texlink.db`) — Read-Only Baseline
| Metric | Value |
| --- | --- |
| Size | `1,253,376` bytes |
| SHA-256 | `A25994D8A6B0B69DFE181BF1D72CF4FCCAE5C2DE1817654C5432690E3F3A795E` |
| `PRAGMA integrity_check` | `ok` |
| `PRAGMA foreign_key_check` | `0` issues |
| Duplicate `LOWER(email)` | `0` |
| Malformed `*_json` values | `0` |
| Tables | `108` |
| Total rows | `220` |
| Applied migrations | `10` (`001`–`010`) |

## Isolated Staging Database (SQLite Online Backup API)
- **Path:** `backups/staging_pg_20261227_090153/texlink_staging.db` (inside `.gitignore`)
- **Size:** `1,253,376` bytes
- **SHA-256:** `BAECE5F96CA284042963CB1CD0A754747D218FC2D4EA5B9AB603DCC9468AA8A6` *(normalized page image from SQLite backup API; identical logical contents verified)*
- **`PRAGMA integrity_check`:** `ok`
- **`PRAGMA foreign_key_check`:** `0` issues

All subsequent migration, export, and validation operations run strictly against the staging copy — never against `texlink.db`.
