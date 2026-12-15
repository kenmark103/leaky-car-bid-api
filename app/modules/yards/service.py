from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.yards import repo


async def public_list(handle: TxHandle, page: PageParams, q: str | None) -> dict:
    return await repo.list_yards(handle, page, True, q)


async def public_get(handle: TxHandle, yard_id: str) -> dict:
    if not is_uuid(yard_id):
        raise DomainError(404, "not_found", "Yard not found")
    yard = await repo.get_yard(handle, yard_id)
    if yard is None or yard["status"] != "active":
        raise DomainError(404, "not_found", "Yard not found")
    yard["hours"] = await repo.list_hours(handle, yard_id)
    yard["booking_rules"] = await repo.get_rules(handle, yard_id)
    closures = await repo.list_closures(handle, PageParams(limit=100, offset=0), yard_id, None, None, include_all_yards=True)
    yard["closures"] = closures["items"]
    return yard


def _require_yard(yard: dict | None) -> dict:
    if yard is None:
        raise DomainError(404, "not_found", "Yard not found")
    return yard


async def admin_list(handle: TxHandle, page: PageParams, q: str | None) -> dict:
    return await repo.list_yards(handle, page, False, q)


async def admin_get(handle: TxHandle, yard_id: str) -> dict:
    if not is_uuid(yard_id):
        raise DomainError(404, "not_found", "Yard not found")
    yard = _require_yard(await repo.get_yard(handle, yard_id))
    yard["hours"] = await repo.list_hours(handle, yard_id)
    yard["booking_rules"] = await repo.get_rules(handle, yard_id)
    return yard


async def admin_create(handle: TxHandle, payload) -> dict:
    data = payload.model_dump()
    data["code"] = data["code"].strip().upper()
    return await repo.insert_yard(handle, data)


async def admin_update(handle: TxHandle, yard_id: str, payload) -> dict:
    await admin_get(handle, yard_id)
    data = payload.model_dump()
    if data.get("code"):
        data["code"] = data["code"].strip().upper()
    row = await repo.update_yard(handle, yard_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Yard was changed by someone else; reload and retry")
    return row


async def set_hours(handle: TxHandle, yard_id: str, payload) -> dict:
    await admin_get(handle, yard_id)
    for day in payload.days:
        data = day.model_dump()
        existing = await repo.get_hours_day(handle, yard_id, day.weekday)
        if existing is None:
            if day.row_version is not None:
                raise DomainError(409, "stale_version", "Yard hours were changed by someone else; reload and retry")
            await repo.insert_hours(handle, yard_id, data)
        else:
            version = day.row_version if day.row_version is not None else existing["row_version"]
            if day.row_version is not None and day.row_version != existing["row_version"]:
                raise DomainError(409, "stale_version", "Yard hours were changed by someone else; reload and retry")
            updated = await repo.update_hours(handle, yard_id, data, version)
            if updated is None:
                raise DomainError(409, "stale_version", "Yard hours were changed by someone else; reload and retry")
    return await repo.list_hours(handle, yard_id)


async def set_rules(handle: TxHandle, yard_id: str, payload) -> dict:
    await admin_get(handle, yard_id)
    data = payload.model_dump(exclude={"row_version"})
    existing = await repo.get_rules(handle, yard_id)
    if existing is None:
        if payload.row_version is not None:
            raise DomainError(409, "stale_version", "Booking rules were changed by someone else; reload and retry")
        return await repo.insert_rules(handle, yard_id, data)
    if payload.row_version is not None and payload.row_version != existing["row_version"]:
        raise DomainError(409, "stale_version", "Booking rules were changed by someone else; reload and retry")
    updated = await repo.update_rules(handle, yard_id, data, existing["row_version"])
    if updated is None:
        raise DomainError(409, "stale_version", "Booking rules were changed by someone else; reload and retry")
    return updated


async def list_closures(handle: TxHandle, page: PageParams, yard_id: str | None, date_from, date_to) -> dict:
    if yard_id and not is_uuid(yard_id):
        raise DomainError(404, "not_found", "Yard not found")
    return await repo.list_closures(handle, page, yard_id, date_from, date_to, include_all_yards=bool(yard_id))


async def create_closure(handle: TxHandle, payload) -> dict:
    if payload.yard_id is not None:
        if not is_uuid(payload.yard_id) or await repo.get_yard(handle, payload.yard_id) is None:
            raise DomainError(422, "invalid_reference", "Yard does not exist")
    return await repo.insert_closure(handle, {"yard_id": payload.yard_id, "date": payload.date, "reason": payload.reason})


async def update_closure(handle: TxHandle, closure_id: str, payload) -> dict:
    if not is_uuid(closure_id) or await repo.get_closure(handle, closure_id) is None:
        raise DomainError(404, "not_found", "Yard closure not found")
    row = await repo.update_closure(handle, closure_id, payload.model_dump())
    if row is None:
        raise DomainError(409, "stale_version", "Yard closure was changed by someone else; reload and retry")
    return row

async def todays_bookings(handle: TxHandle, yard_id: str) -> dict:
    if not is_uuid(yard_id): raise DomainError(404, "not_found", "Yard not found")
    if await repo.get_yard(handle, yard_id) is None: raise DomainError(404, "not_found", "Yard not found")
    return {"items": await repo.todays_bookings(handle, yard_id), "next_cursor": None}
