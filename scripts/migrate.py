"""Apply the LeakeyBid baseline or additive database migrations.

This command never drops a database. ``fresh`` requires an empty database;
``existing`` requires the baseline schema and applies only unrecorded additive
SQL files from db/extensions.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import re
from pathlib import Path

import asyncpg


ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "db"
SCHEMA = DB / "LeakeyBid_schema.sql"
LOGINS = DB / "seed" / "00_logins.sql"
SEEDS = sorted((DB / "seed").glob("0[1-9]_*.sql"))
EXTENSIONS = sorted((DB / "extensions").glob("*.sql"))
PLACEHOLDER = re.compile(r":'([a-z_]+)'")


def database_url() -> str:
    value = os.environ.get("DATABASE_URL_OWNER", "").strip()
    if not value:
        raise RuntimeError("DATABASE_URL_OWNER is required")
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


def render_sql(path: Path) -> str:
    values = {
        "lb_app_password": os.environ.get("LB_APP_DB_PASSWORD", ""),
        "lb_backoffice_password": os.environ.get("LB_BACKOFFICE_DB_PASSWORD", ""),
        "lb_worker_password": os.environ.get("LB_WORKER_DB_PASSWORD", ""),
        "lb_reporting_password": os.environ.get("LB_REPORTING_DB_PASSWORD", ""),
        "lb_auditor_password": os.environ.get("LB_AUDITOR_DB_PASSWORD", ""),
    }

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise RuntimeError(f"Unsupported SQL variable {key} in {path}")
        return "'" + values[key].replace("'", "''") + "'"

    sql = PLACEHOLDER.sub(replace, path.read_text(encoding="utf-8"))
    return "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("\\"))


async def ensure_migration_table(conn: asyncpg.Connection) -> None:
    await conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit.schema_migrations (
            version text PRIMARY KEY,
            checksum text NOT NULL,
            applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
        """
    )


async def apply_file(conn: asyncpg.Connection, path: Path) -> None:
    version = path.relative_to(DB).as_posix()
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    row = await conn.fetchrow(
        "SELECT checksum FROM audit.schema_migrations WHERE version = $1", version
    )
    if row:
        if row["checksum"] != checksum:
            raise RuntimeError(f"Recorded migration changed: {version}")
        return
    await conn.execute(render_sql(path))
    await conn.execute(
        "INSERT INTO audit.schema_migrations (version, checksum) VALUES ($1, $2)",
        version,
        checksum,
    )


async def migrate(mode: str) -> None:
    conn = await asyncpg.connect(database_url())
    try:
        exists = await conn.fetchval("SELECT to_regclass('lb.staff_users')")
        if mode == "fresh":
            if exists is not None:
                raise RuntimeError("fresh mode requires an empty database")
            await conn.execute(SCHEMA.read_text(encoding="utf-8"))
            await ensure_migration_table(conn)
            await conn.execute(render_sql(LOGINS))
            for seed in SEEDS:
                await conn.execute(render_sql(seed))
            for extension in EXTENSIONS:
                await apply_file(conn, extension)
            await conn.execute(
                "INSERT INTO audit.schema_migrations (version, checksum) VALUES ($1, $2)",
                "baseline/LeakeyBid_schema.sql",
                hashlib.sha256(SCHEMA.read_bytes()).hexdigest(),
            )
        else:
            if exists is None:
                raise RuntimeError("existing mode requires the baseline schema")
            await ensure_migration_table(conn)
            await conn.execute(render_sql(LOGINS))
            for extension in EXTENSIONS:
                await apply_file(conn, extension)
    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("fresh", "existing"), required=True)
    args = parser.parse_args()
    asyncio.run(migrate(args.mode))
    print(f"database migration complete: {args.mode}")


if __name__ == "__main__":
    main()
