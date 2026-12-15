from sqlalchemy import text

from app.core.deps import TxHandle, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.settings import repo


async def current(handle: TxHandle) -> dict:
    row = await repo.current_settings(handle)
    if row is None:
        raise DomainError(404, "not_found", "No settings version is in force")
    return row


async def list_versions(handle: TxHandle, page: PageParams, status: str | None) -> dict:
    return await repo.list_versions(handle, page, status)


async def get_version(handle: TxHandle, version_id: str) -> dict:
    if not is_uuid(version_id):
        raise DomainError(404, "not_found", "Settings version not found")
    row = await repo.get_version(handle, version_id)
    if row is None:
        raise DomainError(404, "not_found", "Settings version not found")
    return row


async def create_version(handle: TxHandle, payload) -> dict:
    max_no = (await handle.conn.execute(text("SELECT coalesce(max(version_no), 0) FROM lb.settings_versions"))).scalar()
    data = payload.model_dump()
    return await repo.insert_version(handle, int(max_no) + 1, data)


async def update_version(handle: TxHandle, version_id: str, payload) -> dict:
    existing = await get_version(handle, version_id)
    if existing["status"] != "draft":
        raise DomainError(409, "settings_locked", "Only a draft settings version can be edited")
    data = payload.model_dump()
    row = await repo.update_version(handle, version_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Settings version was changed by someone else; reload and retry")
    return await get_version(handle, version_id)


async def publish_version(handle: TxHandle, version_id: str, payload) -> dict:
    await get_version(handle, version_id)
    if not is_uuid(payload.approval_id):
        raise DomainError(422, "invalid_value", "approval_id must be a UUID")
    handle.ctx.approval_id = payload.approval_id
    if payload.reason:
        handle.ctx.reason = payload.reason
    await bind_actor(handle)
    row = await repo.publish_version(handle, version_id, payload.approval_id)
    if row is None:
        raise DomainError(409, "settings_locked", "Only a draft settings version can be published")
    return await repo.current_settings(handle)


async def create_tier(handle: TxHandle, version_id: str, payload) -> dict:
    existing = await get_version(handle, version_id)
    if existing["status"] != "draft":
        raise DomainError(409, "settings_locked", "Deposit tiers change only while the settings version is a draft")
    data = payload.model_dump()
    data["methods"] = _validate_methods(payload.methods)
    return await repo.insert_tier(handle, version_id, data)


async def update_tier(handle: TxHandle, version_id: str, tier_id: str, payload) -> dict:
    if not is_uuid(tier_id):
        raise DomainError(404, "not_found", "Deposit tier not found")
    tier = await repo.get_tier(handle, tier_id)
    if tier is None or str(tier["settings_version_id"]) != version_id:
        raise DomainError(404, "not_found", "Deposit tier not found")
    data = payload.model_dump()
    if payload.methods is not None:
        data["methods"] = _validate_methods(payload.methods)
    row = await repo.update_tier(handle, tier_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Deposit tier was changed by someone else; reload and retry")
    return row


async def create_band(handle: TxHandle, version_id: str, payload) -> dict:
    existing = await get_version(handle, version_id)
    if existing["status"] != "draft":
        raise DomainError(409, "settings_locked", "Increment bands change only while the settings version is a draft")
    if payload.to_amount is not None and payload.to_amount <= payload.from_amount:
        raise DomainError(422, "invalid_value", "to_amount must be greater than from_amount")
    return await repo.insert_band(handle, version_id, payload.model_dump())


async def update_band(handle: TxHandle, version_id: str, band_id: str, payload) -> dict:
    if not is_uuid(band_id):
        raise DomainError(404, "not_found", "Increment band not found")
    band = await repo.get_band(handle, band_id)
    if band is None or str(band["settings_version_id"]) != version_id:
        raise DomainError(404, "not_found", "Increment band not found")
    row = await repo.update_band(handle, band_id, payload.model_dump())
    if row is None:
        raise DomainError(409, "stale_version", "Increment band was changed by someone else; reload and retry")
    if row["to_amount"] is not None and row["to_amount"] <= row["from_amount"]:
        raise DomainError(422, "invalid_value", "to_amount must be greater than from_amount")
    return row


def _validate_methods(methods: list[str]) -> list[str]:
    cleaned = list(dict.fromkeys(methods))
    if not cleaned or any(m not in ("mpesa", "bank") for m in cleaned):
        raise DomainError(422, "invalid_value", "methods must contain mpesa and/or bank")
    return cleaned
