import asyncpg
import pytest

from tests.conftest import TEST_URLS


async def test_health_reports_all_pools_ok(client):
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["pools"] == {"app": "ok", "backoffice": "ok", "worker": "ok", "reporting": "ok", "auditor": "ok"}
    assert response.headers["X-Request-ID"]


@pytest.mark.parametrize(
    "key",
    ["DATABASE_URL_APP", "DATABASE_URL_BACKOFFICE", "DATABASE_URL_WORKER", "DATABASE_URL_REPORTING", "DATABASE_URL_AUDITOR"],
)
async def test_each_login_user_connects(key):
    dsn = TEST_URLS[key].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        assert await conn.fetchval("SELECT 1") == 1
    finally:
        await conn.close()


async def test_app_login_cannot_insert_payments():
    dsn = TEST_URLS["DATABASE_URL_APP"].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute(
                "INSERT INTO lb.payments (bidder_id, method, amount, confirmed_at, ledger_transaction_id) "
                "VALUES (gen_random_uuid(), 'mpesa', 1, now(), gen_random_uuid())"
            )
    finally:
        await conn.close()


async def test_reference_seed_is_idempotent():
    dsn = TEST_URLS["DATABASE_URL_OWNER"].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        before = await conn.fetchrow("SELECT (SELECT count(*) FROM lb.roles) AS roles, (SELECT count(*) FROM lb.settings_versions) AS settings")
        sql = (__import__("pathlib").Path(__file__).resolve().parent.parent / "db" / "seed" / "01_reference.sql").read_text(encoding="utf-8")
        await conn.execute(sql)
        after = await conn.fetchrow("SELECT (SELECT count(*) FROM lb.roles) AS roles, (SELECT count(*) FROM lb.settings_versions) AS settings")
        assert dict(before) == dict(after)
    finally:
        await conn.close()
