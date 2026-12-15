import secrets
from sqlalchemy import text
from app.core.deps import TxHandle
from app.core.security import sha256_hex

async def issue(handle: TxHandle, data: dict) -> dict:
    token = secrets.token_urlsafe(32)
    code = "GP-" + secrets.token_hex(2).upper()
    token_hash = sha256_hex(token)
    id_hash = sha256_hex(data["collector_id_number"].strip().upper())
    row = (await handle.conn.execute(text("SELECT lb.issue_gate_pass(CAST(:sale AS uuid), :code, :token_hash, :collector, :last4, :id_hash, CAST(:yard AS uuid), :days) AS id"), {**data, "code": code, "token_hash": token_hash, "id_hash": id_hash, "days": 3})).mappings().one()
    return {"id": str(row["id"]), "code": code, "token": token, "valid_days": 3}

async def use(handle: TxHandle, data: dict) -> dict:
    result = (await handle.conn.execute(text("SELECT lb.use_gate_pass(:token_hash, CAST(:yard AS uuid), :device, :id_hash, :plate) AS result"), data)).scalar_one()
    return {"result": result, "released": result == "valid"}

async def list_passes(handle: TxHandle, bidder_id: str | None = None) -> list[dict]:
    where = "s.bidder_id = CAST(:bidder AS uuid)" if bidder_id else "TRUE"
    params = {"bidder": bidder_id} if bidder_id else {}
    rows = (await handle.conn.execute(text(f"SELECT g.id, g.sale_id, g.code, g.valid_from, g.valid_until, g.yard_id, g.status, g.issued_at FROM lb.gate_passes g JOIN lb.sales s ON s.id = g.sale_id WHERE {where} ORDER BY g.issued_at DESC"), params)).mappings().all()
    return [dict(r) for r in rows]

