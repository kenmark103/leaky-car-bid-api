import asyncio
import contextlib
import logging
from decimal import Decimal

from sqlalchemy import text

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.db import tx
from app.core.deps import TxHandle
from app.modules.live import repo
from app.integrations.mpesa import get_mpesa

logger = logging.getLogger("leakeybid.worker")

PUBLISHED_AUCTIONS_SQL = (
    "SELECT id FROM lb.auctions WHERE status = 'published' AND bidding_opens_at <= clock_timestamp() "
    "ORDER BY bidding_opens_at, id LIMIT 20"
)
OPEN_LOTS_SQL = (
    "SELECT id FROM lb.lots WHERE status = 'open' AND current_close_at <= clock_timestamp() "
    "ORDER BY current_close_at, id LIMIT 200"
)
FINISHABLE_AUCTIONS_SQL = (
    "SELECT a.id FROM lb.auctions a WHERE a.status = 'live' "
    "AND NOT EXISTS (SELECT 1 FROM lb.lots l WHERE l.auction_id = a.id AND l.status IN ('scheduled', 'open', 'paused')) "
    "ORDER BY a.id LIMIT 50"
)


async def _call(fn, *args):
    ctx = RequestContext(actor_type="system")
    async with tx("worker", ctx) as conn:
        return await fn(TxHandle(conn=conn, ctx=ctx, pool="worker"), *args)


async def _ids(sql: str) -> list[str]:
    ctx = RequestContext(actor_type="system")
    async with tx("worker", ctx) as conn:
        rows = (await conn.execute(text(sql))).scalars().all()
    return [str(row) for row in rows]


async def run_once() -> dict:
    """One pass of the scheduled live-auction jobs.

    Each item gets its own transaction so one bad row never rolls back the batch
    and lot locks are released before the next close.
    """
    summary: dict = {"opened": [], "closed": [], "finished": [], "refunds": [], "audit_sealed": None, "outbox_published": 0, "errors": []}

    for auction_id in await _ids(PUBLISHED_AUCTIONS_SQL):
        try:
            result = await _call(repo.open_auction, auction_id)
            if result == "live":
                summary["opened"].append(auction_id)
        except Exception as exc:  # noqa: BLE001 - keep the worker running
            logger.exception("opening auction %s failed", auction_id)
            summary["errors"].append({"job": "open_auction", "id": auction_id, "error": str(exc)})

    for lot_id in await _ids(OPEN_LOTS_SQL):
        try:
            sale_id = await _call(repo.close_lot, lot_id)
            summary["closed"].append({"lot_id": lot_id, "sale_id": sale_id})
        except Exception as exc:  # noqa: BLE001
            logger.exception("closing lot %s failed", lot_id)
            summary["errors"].append({"job": "close_lot", "id": lot_id, "error": str(exc)})

    for auction_id in await _ids(FINISHABLE_AUCTIONS_SQL):
        try:
            result = await _call(repo.finish_auction, auction_id)
            if result == "closed":
                summary["finished"].append(auction_id)
        except Exception as exc:  # noqa: BLE001
            logger.exception("finishing auction %s failed", auction_id)
            summary["errors"].append({"job": "finish_auction", "id": auction_id, "error": str(exc)})

    for refund_id in await _refund_ids():
        try:
            attempt_id = await _call(_start_refund, refund_id)
            details = await _refund_details(refund_id)
            response = await get_mpesa().b2c_payout(
                msisdn=details["msisdn"], amount=Decimal(str(details["amount"])),
                reference=f"REFUND-{refund_id}", remarks="LeakeyBid refund",
            )
            await _call(_record_refund, attempt_id, "success", response.get("response_code"))
            summary["refunds"].append(refund_id)
        except Exception as exc:  # noqa: BLE001
            logger.exception("refund %s failed", refund_id)
            summary["errors"].append({"job": "refund", "id": refund_id, "error": str(exc)})

    try:
        summary["audit_sealed"] = await _call(_seal_audit)
        summary["outbox_published"] = await _call(_publish_outbox)
    except Exception as exc:  # noqa: BLE001
        logger.exception("audit/outbox worker failed")
        summary["errors"].append({"job": "audit_outbox", "error": str(exc)})

    return summary

async def _refund_ids() -> list[str]:
    return await _ids("SELECT id FROM lb.refunds WHERE status = 'initiated' AND due_by >= clock_timestamp() ORDER BY due_by, id LIMIT 50")

async def _start_refund(handle, refund_id):
    return str((await handle.conn.execute(text("SELECT lb.start_refund_payout(CAST(:id AS uuid))"), {"id": refund_id})).scalar_one())

async def _record_refund(handle, attempt_id, result, code):
    await handle.conn.execute(text("SELECT lb.record_payout_result(CAST(:id AS uuid), :result, :code, true)"), {"id": attempt_id, "result": result, "code": code})

async def _refund_details(refund_id: str) -> dict:
    ctx = RequestContext(actor_type="system")
    async with tx("worker", ctx) as conn:
        row = (await conn.execute(text("SELECT r.amount, p.source_msisdn_e164 AS msisdn FROM lb.refunds r JOIN lb.payments p ON p.id = r.original_payment_id WHERE r.id = CAST(:id AS uuid)"), {"id": refund_id})).mappings().one()
        return {"amount": row["amount"], "msisdn": row["msisdn"]}

async def _seal_audit(handle):
    value = (await handle.conn.execute(text("SELECT audit.seal_batch()"))).scalar()
    return int(value) if value is not None else None

async def _publish_outbox(handle):
    value = (await handle.conn.execute(text("WITH pending AS (SELECT id FROM audit.outbox_events WHERE published_at IS NULL ORDER BY id LIMIT 100) UPDATE audit.outbox_events o SET published_at = clock_timestamp(), attempts = o.attempts + 1 FROM pending WHERE o.id = pending.id RETURNING o.id"))).all()
    return len(value)


_task: asyncio.Task | None = None


async def _loop() -> None:
    interval = max(1, get_settings().WORKER_INTERVAL_SECONDS)
    while True:
        try:
            summary = await run_once()
            if any(summary[key] for key in ("opened", "closed", "finished", "refunds", "audit_sealed", "outbox_published", "errors")):
                logger.info("worker pass: %s", summary)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("worker pass failed")
        await asyncio.sleep(interval)


def start_scheduler() -> asyncio.Task:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop(), name="leakeybid-worker")
    return _task


async def stop_scheduler() -> None:
    global _task
    task = _task
    _task = None
    if task is not None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
