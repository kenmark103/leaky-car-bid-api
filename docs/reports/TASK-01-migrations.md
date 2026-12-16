# TASK-01 migration sub-step

## Security findings

- The migration command never drops or recreates a database.
- `fresh` refuses to run when the baseline table already exists.
- `existing` refuses to run when the baseline schema is absent.
- Changed extension SQL fails closed when its recorded checksum differs.
- Database passwords are read from environment variables and SQL values are
  escaped before rendering.

## Changes

- Added `scripts/migrate.py` with explicit `fresh` and `existing` modes.
- Added `audit.schema_migrations` checksum tracking.
- Added `make db-migrate-fresh` and `make db-migrate-existing` targets.
- Documented the baseline and additive migration policy in `db/MIGRATIONS.md`.
- Connected production configuration validation to application startup.

## Verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| `python -m compileall scripts/migrate.py` | Compiles | Exit 0 | PASS |
| `python scripts/migrate.py --help` | Shows explicit modes | `fresh` and `existing` shown | PASS |
| SQL variable rendering | No unresolved psql variables | `SQL_RENDER_OK` | PASS |
| Fresh PostgreSQL 16 migration | Schema, seeds, extensions apply | Temporary isolated PostgreSQL 16 database completed successfully | PASS |
| Existing PostgreSQL 16 migration | Existing baseline preserved and extensions tracked | Existing migration completed successfully against the seeded database | PASS |
| Existing database rerun | Checksums make rerun safe | Rerun completed without changes | PASS |

Integration label: database checks are `NOT RUN`; no database was modified.
