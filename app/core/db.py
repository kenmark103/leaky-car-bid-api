from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings
from app.core.context import RequestContext

_engines: dict[str, AsyncEngine] = {}

POOL_URL_ATTR = {
    "app": "DATABASE_URL_APP",
    "backoffice": "DATABASE_URL_BACKOFFICE",
    "worker": "DATABASE_URL_WORKER",
    "reporting": "DATABASE_URL_REPORTING",
    "auditor": "DATABASE_URL_AUDITOR",
}


def get_engine(pool: str) -> AsyncEngine:
    if pool not in _engines:
        settings = get_settings()
        url = getattr(settings, POOL_URL_ATTR[pool])
        _engines[pool] = create_async_engine(url, pool_pre_ping=True, pool_size=8, max_overflow=12)
    return _engines[pool]


async def dispose_engines() -> None:
    for engine in _engines.values():
        await engine.dispose()
    _engines.clear()


def asyncpg_dsn(pool: str) -> str:
    url = get_engine(pool).url.render_as_string(hide_password=False)
    return url.replace("postgresql+asyncpg://", "postgresql://")


def dsn_to_asyncpg(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


@asynccontextmanager
async def tx(pool: str, ctx: RequestContext):
    engine = get_engine(pool)
    async with engine.connect() as conn:
        trans = await conn.begin()
        try:
            for key, value in ctx.gucs():
                await conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": key, "v": value})
            yield conn
            await trans.commit()
        except BaseException:
            await trans.rollback()
            raise


async def ping_pool(pool: str) -> bool:
    async with get_engine(pool).connect() as conn:
        await conn.execute(text("SELECT 1"))
    return True
