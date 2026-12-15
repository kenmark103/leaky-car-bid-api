from app.core.security import sha256_hex
from . import repo

async def issue(handle, payload): return await repo.issue(handle, payload.model_dump())
async def scan(handle, payload):
    data = payload.model_dump()
    data["token_hash"] = sha256_hex(data.pop("token"))
    collector_id = data.pop("collector_id_number", None)
    data["id_hash"] = sha256_hex(collector_id.strip().upper()) if collector_id else None
    data["device"] = data.pop("device_id")
    data["plate"] = data.pop("plate_seen")
    return await repo.use(handle, data)
async def passes(handle, bidder_id=None): return {"items": await repo.list_passes(handle, bidder_id), "next_cursor": None}

