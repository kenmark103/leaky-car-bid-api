from app.core.errors import DomainError

from . import repo


async def list_for_consignor(handle, consignor_id): return {"items": await repo.list_for_consignor(handle, consignor_id), "next_cursor": None}
async def get(handle, statement_id):
    row = await repo.get(handle, statement_id)
    if not row: raise DomainError(404, "not_found", "Statement not found")
    return row
async def preview(handle, consignor_id, payload): return await get(handle, await repo.create_preview(handle, consignor_id, payload.auction_id, payload.message))
async def check(handle, statement_id):
    row = await repo.check(handle, statement_id)
    if not row: raise DomainError(409, "invalid_state", "Only a draft statement can be checked")
    return row
async def send(handle, statement_id, payload):
    row = await repo.send(handle, statement_id, payload.model_dump())
    if not row: raise DomainError(409, "invalid_state", "Only a checked statement can be sent")
    return row
