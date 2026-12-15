import asyncio
import os
import re
from pathlib import Path

import asyncpg
import httpx
import pytest

from app.core.config import get_settings

ROOT = Path(__file__).resolve().parent.parent
DB_DIR = ROOT / "db"


def _load_test_env() -> None:
    env_file = ROOT / ".env.test"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_test_env()


def _with_test_db(url: str, test_name: str) -> str:
    base, _, _ = url.rpartition("/")
    return f"{base}/{test_name}"


_settings = get_settings()
TEST_DB_NAME = f"{_settings.LB_DB_NAME}_test"
TEST_URLS = {
    "DATABASE_URL_APP": _with_test_db(_settings.DATABASE_URL_APP, TEST_DB_NAME),
    "DATABASE_URL_BACKOFFICE": _with_test_db(_settings.DATABASE_URL_BACKOFFICE, TEST_DB_NAME),
    "DATABASE_URL_WORKER": _with_test_db(_settings.DATABASE_URL_WORKER, TEST_DB_NAME),
    "DATABASE_URL_REPORTING": _with_test_db(_settings.DATABASE_URL_REPORTING, TEST_DB_NAME),
    "DATABASE_URL_AUDITOR": _with_test_db(_settings.DATABASE_URL_AUDITOR, TEST_DB_NAME),
    "DATABASE_URL_OWNER": _with_test_db(_settings.DATABASE_URL_OWNER, TEST_DB_NAME),
}
for _key, _value in TEST_URLS.items():
    os.environ[_key] = _value
get_settings.cache_clear()
TEST_OWNER_DSN = TEST_URLS["DATABASE_URL_OWNER"].replace("postgresql+asyncpg://", "postgresql://")
MAINT_DSN = TEST_OWNER_DSN.rsplit("/", 1)[0] + "/postgres"

SEED_VARS = {
    "lb_app_password": os.environ.get("LB_APP_DB_PASSWORD", "leakeybid_app_dev_pw"),
    "lb_backoffice_password": os.environ.get("LB_BACKOFFICE_DB_PASSWORD", "leakeybid_backoffice_dev_pw"),
    "lb_worker_password": os.environ.get("LB_WORKER_DB_PASSWORD", "leakeybid_worker_dev_pw"),
    "lb_reporting_password": os.environ.get("LB_REPORTING_DB_PASSWORD", "leakeybid_reporting_dev_pw"),
    "lb_auditor_password": os.environ.get("LB_AUDITOR_DB_PASSWORD", "leakeybid_auditor_dev_pw"),
}


def _render_sql(sql: str) -> str:
    def repl(match):
        key = match.group(1)
        return "'" + SEED_VARS[key].replace("'", "''") + "'"

    sql = re.sub(r":'([a-z_]+)'", repl, sql)
    return "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("\\"))


async def _create_test_db() -> None:
    conn = await asyncpg.connect(MAINT_DSN)
    try:
        await conn.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = $1 AND pid <> pg_backend_pid()",
            TEST_DB_NAME,
        )
        await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"')
        await conn.execute(f'CREATE DATABASE "{TEST_DB_NAME}" TEMPLATE template0')
    finally:
        await conn.close()
    conn = await asyncpg.connect(TEST_OWNER_DSN)
    try:
        files = [DB_DIR / "LeakeyBid_schema.sql"]
        files.append(DB_DIR / "seed" / "00_logins.sql")
        files.extend(sorted((DB_DIR / "seed").glob("0[1-9]_*.sql")))
        files.extend(sorted((DB_DIR / "extensions").glob("*.sql")))
        files.extend(sorted((DB_DIR / "views").glob("*.sql")))
        for file in files:
            sql = _render_sql(file.read_text(encoding="utf-8"))
            await conn.execute(sql)
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def prepared_database():
    asyncio.run(_create_test_db())
    yield


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def client(prepared_database):
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
