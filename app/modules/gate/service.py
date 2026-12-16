import secrets

from app.core.deps import assert_yard_access, bind_actor
from app.core.errors import DomainError
from app.core.security import sha256_hex

from . import repo


def _validate_collector(data: dict) -> None:
    number = str(data.get("collector_id_number") or "").strip()
    last4 = str(data.get("collector_id_last4") or "").strip().upper()
    if number and last4 and number[-4:].upper() != last4:
        raise DomainError(422, "validation_failed", "collector_id_last4 must match the supplied collector ID")


async def issue(handle, payload):
    data = payload.model_dump()
    _validate_collector(data)
    result = await repo.issue(handle, data)
    row = await repo.get_pass(handle, result["id"])
    return {**row, "token": result["token"]} if row else result
async def scan(handle, payload):
    data = payload.model_dump()
    data["token_hash"] = sha256_hex(data.pop("token"))
    collector_id = data.pop("collector_id_number", None)
    data["id_hash"] = sha256_hex(collector_id.strip().upper()) if collector_id else None
    data["device"] = data.pop("device_id")
    data["plate"] = data.pop("plate_seen")
    return await repo.use(handle, data)
async def passes(handle, bidder_id=None): return {"items": await repo.list_passes(handle, bidder_id), "next_cursor": None}

async def cancel(handle, pass_id, payload):
    existing = await repo.get_pass(handle, pass_id)
    if existing:
        await assert_yard_access(handle, str(existing["yard_id"]))
    row = await repo.cancel(handle, pass_id, payload.reason)
    if not row: raise DomainError(404, "not_found", "Active gate pass not found")
    return row

async def qr(handle, pass_id):
    row = await repo.get_pass(handle, pass_id)
    if not row: raise DomainError(404, "not_found", "Gate pass not found")
    return {"id": str(row["id"]), "code": row["code"], "payload": f"LEAKEYBID:{row['code']}"}

async def reissue(handle, pass_id, payload):
    _validate_collector(payload.model_dump())
    old = await repo.get_pass(handle, pass_id)
    if not old: raise DomainError(404, "not_found", "Gate pass not found")
    if old["status"] != "active": raise DomainError(409, "invalid_state", "Only an active gate pass can be reissued")
    handle.ctx.approval_id = payload.approval_id
    await bind_actor(handle)
    token = secrets.token_urlsafe(32)
    return await repo.reissue(handle, old, payload.model_dump(), token, "GP-" + secrets.token_hex(2).upper())

