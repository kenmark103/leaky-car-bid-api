from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.catalogue import repo


async def list_makes(handle: TxHandle, page: PageParams, q: str | None) -> dict:
    return await repo.list_makes(handle, page, q)


async def list_models(handle: TxHandle, page: PageParams, make_id: int | None, q: str | None) -> dict:
    return await repo.list_models(handle, page, make_id, q)


async def list_vehicles(handle: TxHandle, page: PageParams, make_id: int | None, model_id: int | None, q: str | None) -> dict:
    return await repo.list_vehicles(handle, page, make_id, model_id, q)


async def get_vehicle(handle: TxHandle, vehicle_id: str) -> dict:
    if not is_uuid(vehicle_id):
        raise DomainError(404, "not_found", "Vehicle not found")
    row = await repo.get_vehicle(handle, vehicle_id)
    if row is None:
        raise DomainError(404, "not_found", "Vehicle not found")
    return row


async def create_make(handle: TxHandle, payload) -> dict:
    make_id = payload.id or await repo.next_make_id(handle)
    return await repo.insert_make(handle, make_id, payload.name)


async def update_make(handle: TxHandle, make_id: int, payload) -> dict:
    existing = await repo.get_make(handle, make_id)
    if existing is None:
        raise DomainError(404, "not_found", "Make not found")
    row = await repo.update_make(handle, make_id, payload.name, payload.row_version)
    if row is None:
        raise DomainError(409, "stale_version", "Make was changed by someone else; reload and retry")
    return row


async def create_model(handle: TxHandle, payload) -> dict:
    if await repo.get_make(handle, payload.make_id) is None:
        raise DomainError(422, "invalid_reference", "Make does not exist")
    model_id = payload.id or await repo.next_model_id(handle)
    return await repo.insert_model(handle, model_id, payload.make_id, payload.name, payload.body_type)


async def update_model(handle: TxHandle, model_id: int, payload) -> dict:
    existing = await repo.get_model(handle, model_id)
    if existing is None:
        raise DomainError(404, "not_found", "Model not found")
    row = await repo.update_model(handle, model_id, payload.name, payload.body_type, payload.row_version)
    if row is None:
        raise DomainError(409, "stale_version", "Model was changed by someone else; reload and retry")
    return row


async def create_vehicle(handle: TxHandle, payload) -> dict:
    data = payload.model_dump()
    if await repo.get_make(handle, data["make_id"]) is None:
        raise DomainError(422, "invalid_reference", "Make does not exist")
    model = await repo.get_model(handle, data["model_id"])
    if model is None or model["make_id"] != data["make_id"]:
        raise DomainError(422, "invalid_reference", "Model does not belong to the make")
    data["chassis_number"] = data["chassis_number"].strip().upper()
    return await repo.insert_vehicle(handle, data)


async def update_vehicle(handle: TxHandle, vehicle_id: str, payload) -> dict:
    if not is_uuid(vehicle_id):
        raise DomainError(404, "not_found", "Vehicle not found")
    existing = await repo.get_vehicle(handle, vehicle_id)
    if existing is None:
        raise DomainError(404, "not_found", "Vehicle not found")
    data = payload.model_dump()
    if data.get("chassis_number"):
        data["chassis_number"] = data["chassis_number"].strip().upper()
    make_id = data.get("make_id") or existing["make_id"]
    model_id = data.get("model_id") or existing["model_id"]
    model = await repo.get_model(handle, model_id)
    if model is None or model["make_id"] != make_id:
        raise DomainError(422, "invalid_reference", "Model does not belong to the make")
    row = await repo.update_vehicle(handle, vehicle_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Vehicle was changed by someone else; reload and retry")
    return row
