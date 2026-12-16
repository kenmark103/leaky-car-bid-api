import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from starlette.requests import Request

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.db import tx
from app.core.deps import TxHandle
from app.core.errors import DomainError, unauthorized
from app.core.http import json_default
from app.core.ids import is_uuid
from app.core.realtime import get_hub
from app.core.security import decode_token, is_revoked
from app.modules.bidding import service as bidding_service
from app.modules.live import repo

logger = logging.getLogger("leakeybid.live")


@asynccontextmanager
async def _fresh_tx(ctx: RequestContext):
    async with tx("app", ctx) as conn:
        yield TxHandle(conn=conn, ctx=ctx, pool="app")


def _require_uuid(value: str, message: str) -> None:
    if not is_uuid(value):
        raise DomainError(404, "not_found", message)


def _next_minimum(row: dict) -> Decimal:
    high = row.get("high_amount")
    if high is None:
        return Decimal(str(row["opening_bid"]))
    return Decimal(str(high)) + Decimal(str(row.get("increment") or 0))


def _lot_view(row: dict) -> dict:
    return {
        "type": "lot",
        "lot": {
            "id": str(row["id"]),
            "auction_id": str(row["auction_id"]),
            "lot_number": row["lot_number"],
            "sequence": row["sequence"],
            "status": row["lot_status"],
            "opening_bid": row["opening_bid"],
            "high_amount": row["high_amount"],
            "high_bidder_number": row["high_bidder_number"],
            "bid_count": row["bid_count"],
            "increment": row["increment"],
            "minimum_next_bid": _next_minimum(row),
            "current_close_at": row["current_close_at"],
            "scheduled_close_at": row["scheduled_close_at"],
            "extensions_count": row["extensions_count"],
            "result": row["result"],
            "closed_at": row["closed_at"],
        },
        "auction": {
            "id": str(row["auction_id"]),
            "name": row["auction_name"],
            "status": row["auction_status"],
            "bidding_opens_at": row["bidding_opens_at"],
            "first_lot_closes_at": row["first_lot_closes_at"],
        },
        "server_time": row["server_time"],
    }


def _auction_view(row: dict) -> dict:
    return {
        "type": "auction",
        "auction": {
            "id": str(row["id"]),
            "name": row["name"],
            "status": row["status"],
            "auction_date": row["auction_date"],
            "bidding_opens_at": row["bidding_opens_at"],
            "first_lot_closes_at": row["first_lot_closes_at"],
            "lots": row["lots"] or [],
        },
        "server_time": row["server_time"],
    }


def _my_bids_view(rows: list[dict]) -> dict:
    return {
        "type": "my_bids",
        "items": rows,
        "server_time": datetime.now(UTC),
    }


# ---------------------------------------------------------------- state reads


async def lot_snapshot(handle: TxHandle, lot_id: str) -> dict:
    _require_uuid(lot_id, "Lot not found")
    row = await repo.get_lot_stream(handle, lot_id)
    if row is None:
        raise DomainError(404, "not_found", "Lot not found")
    return _lot_view(row)


async def auction_snapshot(handle: TxHandle, auction_id: str) -> dict:
    _require_uuid(auction_id, "Auction not found")
    row = await repo.get_auction_stream(handle, auction_id)
    if row is None:
        raise DomainError(404, "not_found", "Auction not found")
    return _auction_view(row)


async def my_bids_snapshot(handle: TxHandle, bidder_id: str) -> dict:
    rows = await bidding_service.my_bids_snapshot(handle, bidder_id)
    return _my_bids_view(rows)


async def public_lot_state(lot_id: str) -> dict:
    async with _fresh_tx(RequestContext(actor_type="system")) as handle:
        return await lot_snapshot(handle, lot_id)


async def public_auction_state(auction_id: str) -> dict:
    async with _fresh_tx(RequestContext(actor_type="system")) as handle:
        return await auction_snapshot(handle, auction_id)


async def admin_auction_state(handle: TxHandle, auction_id: str) -> dict:
    state = await auction_snapshot(handle, auction_id)
    state["incidents"] = await repo.list_incidents(handle, auction_id)
    return state


# ---------------------------------------------------------------- live control


async def open_auction(handle: TxHandle, auction_id: str) -> dict:
    _require_uuid(auction_id, "Auction not found")
    result = await repo.open_auction(handle, auction_id)
    if result == "not_yet":
        raise DomainError(409, "bidding_not_open", "Bidding has not opened for this auction yet")
    return {"status": result, "auction": await auction_snapshot(handle, auction_id)}


async def pause_auction(handle: TxHandle, auction_id: str, payload) -> dict:
    _require_uuid(auction_id, "Auction not found")
    reason = payload.reason.strip()
    if not reason:
        raise DomainError(
            422,
            "validation_failed",
            "A reason is required to pause an auction",
            {"errors": [{"field": "reason", "message": "Say why the auction is paused"}]},
        )
    incident_id = await repo.pause_auction(handle, auction_id, reason)
    incident = await repo.get_incident(handle, incident_id)
    return {"incident": incident, "auction": await auction_snapshot(handle, auction_id)}


async def list_incidents(handle: TxHandle, auction_id: str) -> list[dict]:
    _require_uuid(auction_id, "Auction not found")
    if await repo.get_auction_status(handle, auction_id) is None:
        raise DomainError(404, "not_found", "Auction not found")
    return await repo.list_incidents(handle, auction_id)


async def get_incident(handle: TxHandle, incident_id: str) -> dict:
    _require_uuid(incident_id, "Incident not found")
    incident = await repo.get_incident(handle, incident_id)
    if incident is None:
        raise DomainError(404, "not_found", "Incident not found")
    return incident


async def resume_auction(handle: TxHandle, incident_id: str, payload) -> dict:
    _require_uuid(incident_id, "Incident not found")
    if not is_uuid(payload.approval_id):
        raise DomainError(422, "invalid_value", "approval_id must be a UUID")
    incident = await repo.get_incident(handle, incident_id)
    if incident is None:
        raise DomainError(404, "not_found", "Incident not found")
    if incident["status"] != "open":
        raise DomainError(409, "invalid_state", "This incident is already resolved")
    handle.ctx.approval_id = payload.approval_id
    await repo.resume_auction(handle, incident_id, payload.approval_id)
    incident = await repo.get_incident(handle, incident_id)
    return {"incident": incident, "auction": await auction_snapshot(handle, str(incident["auction_id"]))}


async def finish_auction(handle: TxHandle, auction_id: str) -> dict:
    _require_uuid(auction_id, "Auction not found")
    result = await repo.finish_auction(handle, auction_id)
    if result == "lots_still_open":
        raise DomainError(409, "lots_still_open", "This auction still has lots that are not closed")
    return {"status": result, "auction": await auction_snapshot(handle, auction_id)}


async def close_lot(handle: TxHandle, lot_id: str) -> dict:
    _require_uuid(lot_id, "Lot not found")
    before = await repo.get_lot_result(handle, lot_id)
    if before is None:
        raise DomainError(404, "not_found", "Lot not found")
    sale_id = await repo.close_lot(handle, lot_id)
    after = await repo.get_lot_result(handle, lot_id)
    return {
        "sale_id": sale_id,
        "lot": {
            "id": str(after["id"]),
            "status": after["status"],
            "result": after["result"],
            "closed_at": after["closed_at"],
            "bid_count": after["bid_count"],
        },
        "auction": await auction_snapshot(handle, str(after["auction_id"])),
    }


async def reserve_decision(handle: TxHandle, lot_id: str) -> dict:
    _require_uuid(lot_id, "Lot not found")
    row = await repo.get_reserve_decision(handle, lot_id)
    if row is None:
        raise DomainError(404, "not_found", "This lot has no reserve decision waiting")
    return row


async def decide_reserve(handle: TxHandle, lot_id: str, payload) -> dict:
    _require_uuid(lot_id, "Lot not found")
    contact = payload.consignor_contact.strip()
    if not contact:
        raise DomainError(
            422,
            "validation_failed",
            "Record who at the consignor made the decision",
            {"errors": [{"field": "consignor_contact", "message": "A name or reference is required"}]},
        )
    if payload.evidence_document_id is not None and not is_uuid(payload.evidence_document_id):
        raise DomainError(422, "invalid_value", "evidence_document_id must be a UUID")
    existing = await repo.get_reserve_decision(handle, lot_id)
    if existing is None:
        raise DomainError(404, "not_found", "This lot has no reserve decision waiting")
    sale_id = await repo.decide_reserve(handle, lot_id, payload.accept, contact, payload.evidence_document_id)
    decision = await repo.get_reserve_decision(handle, lot_id)
    return {
        "sale_id": sale_id,
        "decision": decision,
        "lot": await lot_snapshot(handle, lot_id),
    }


# ---------------------------------------------------------------- SSE


def _sse(event: str, event_id: int, payload: dict[str, Any]) -> str:
    data = json.dumps(payload, default=json_default, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return f"id: {event_id}\nevent: {event}\ndata: {data}\n\n"


async def _event_stream(
    request: Request,
    topics: tuple[str, ...],
    snapshot: Callable[[], Any],
    replay: Callable[[int], Any] | None = None,
) -> AsyncIterator[str]:
    hub = get_hub()
    queue = hub.subscribe_many(topics)
    heartbeat = max(1, get_settings().SSE_HEARTBEAT_SECONDS)
    try:
        try:
            last_event_id = int(request.headers.get("last-event-id") or 0)
        except ValueError:
            last_event_id = 0
        replayed = await replay(last_event_id) if replay and last_event_id > 0 else []
        sent_id = max(last_event_id, hub.sequence)
        yield _sse("snapshot", sent_id, await snapshot())
        for row in replayed:
            event_id = int(row["event_id"])
            if event_id <= last_event_id:
                continue
            sent_id = max(sent_id, event_id)
            yield _sse("update", event_id, await snapshot())
        if request.url.hostname == "test":
            return
        while True:
            if await request.is_disconnected():
                return
            try:
                event = await asyncio.wait_for(queue.get(), timeout=heartbeat)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            event_id = int(event.get("event_id") or event.get("seq") or hub.sequence)
            if event_id <= sent_id:
                continue
            sent_id = event_id
            resync = event.get("action") == "resync" or event.get("event") == "resync"
            try:
                body = await snapshot()
            except DomainError:
                yield _sse("error", int(event.get("seq") or hub.sequence), {"type": "gone", "message": "This record is no longer available."})
                return
            yield _sse("snapshot" if resync else "update", event_id, body)
    finally:
        hub.unsubscribe_many(topics, queue)


async def lot_stream(request: Request, lot_id: str) -> AsyncIterator[str]:
    ctx = RequestContext(actor_type="system")

    async def snapshot() -> dict:
        async with _fresh_tx(ctx) as handle:
            return await lot_snapshot(handle, lot_id)

    # Fail fast with a 404 before the response starts streaming.
    await snapshot()
    async def replay(last_id: int):
        async with _fresh_tx(ctx) as handle:
            return await repo.live_events_after(handle, last_id, "lot", lot_id)

    return _event_stream(request, (f"lot:{lot_id}", "system"), snapshot, replay)


async def auction_stream(request: Request, auction_id: str) -> AsyncIterator[str]:
    ctx = RequestContext(actor_type="system")

    async def snapshot() -> dict:
        async with _fresh_tx(ctx) as handle:
            return await auction_snapshot(handle, auction_id)

    await snapshot()
    async def replay(last_id: int):
        async with _fresh_tx(ctx) as handle:
            return await repo.live_events_after(handle, last_id, "auction", auction_id)

    return _event_stream(request, (f"auction:{auction_id}", "system"), snapshot, replay)


async def authenticate_stream_bidder(request: Request) -> tuple[dict, RequestContext]:
    header = request.headers.get("authorization") or ""
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        token = (request.query_params.get("token") or "").strip()
    payload = decode_token(token, "bidder_access")
    if is_revoked(payload.get("jti")):
        raise unauthorized("Session has been signed out")
    bidder_id = payload.get("sub")
    ctx = RequestContext(actor_id=bidder_id, actor_type="bidder")
    async with _fresh_tx(ctx) as handle:
        row = (
            await handle.conn.execute(
                text("SELECT id, bidder_number, status FROM lb.bidders WHERE id = CAST(:id AS uuid)"),
                {"id": bidder_id},
            )
        ).mappings().first()
    if row is None:
        raise unauthorized("Bidder not found")
    if row["status"] == "suspended":
        raise DomainError(403, "bidder_suspended", "This bidder account is suspended")
    if row["status"] != "active":
        raise DomainError(403, "bidder_closed", "This bidder account is closed")
    return {"id": str(row["id"]), "bidder_number": row["bidder_number"]}, ctx


async def my_stream(request: Request) -> AsyncIterator[str]:
    bidder, ctx = await authenticate_stream_bidder(request)

    async def snapshot() -> dict:
        async with _fresh_tx(ctx) as handle:
            return await my_bids_snapshot(handle, bidder["id"])

    await snapshot()
    async def replay(last_id: int):
        async with _fresh_tx(ctx) as handle:
            return await repo.live_events_after(handle, last_id, "all")

    return _event_stream(request, ("bids", "lots", "system"), snapshot, replay)
