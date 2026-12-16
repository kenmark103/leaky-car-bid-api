from app.core.errors import DomainError

from . import repo


async def create(handle, payload, key):
    refund_id = await repo.create(handle, payload.deposit_id, key)
    row = await repo.get(handle, refund_id)
    if not row:
        raise DomainError(500, "refund_not_created", "Refund was created but could not be read back")
    return row
async def start(handle, refund, key): return {"attempt_id": await repo.start(handle, refund, key)}
async def record(handle, attempt, payload): await repo.result(handle, attempt, payload.model_dump()); return {"status": "recorded"}
async def get(handle, refund):
    row = await repo.get(handle, refund)
    if not row: raise DomainError(404, "not_found", "Refund not found")
    return row

