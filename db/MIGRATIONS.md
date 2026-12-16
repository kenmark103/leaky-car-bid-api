# Database migration policy

The current database is a PostgreSQL 16 baseline represented by
`LeakeyBid_schema.sql`. The migration runner is `scripts/migrate.py`.

- `--mode fresh` requires an empty database, applies the baseline schema, seeds,
  and additive SQL extensions.
- `--mode existing` refuses a database without the baseline tables, preserves all
  data, and applies only unrecorded files under `db/extensions/`.
- Applied extension checksums are stored in `audit.schema_migrations`.
- A changed migration file fails closed instead of being silently reapplied.
- The runner never drops or recreates a database. `db/seed/reset.sh` remains a
  development-only destructive reset command and is not used by CI migration
  checks.

When a future schema change is required, add a new numbered, additive SQL file
under `db/extensions/` and test both fresh and existing modes before merging.
