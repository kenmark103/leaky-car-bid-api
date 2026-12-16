import asyncio
import contextlib
import json
import logging
from decimal import Decimal

from sqlalchemy import text

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.db import tx
from app.core.deps import TxHandle
from app.integrations.mpesa import get_mpesa
from app.modules.live import repo
from app.modules.notifications import service as notifications_service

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
    summary: dict = {"opened": [], "closed": [], "finished": [], "refunds": [], "payment_dispatches": [], "unknown_payment_dispatches": 0, "payment_reconciliations": [], "overdue_instalments": 0, "statement_delivery_queue": 0, "notifications": {}, "audit_sealed": None, "outbox_published": 0, "errors": []}

    try:
        summary["statement_delivery_queue"] = await _call(_statement_delivery_queue)
    except Exception as exc:
        logger.exception("statement delivery queue failed")
        summary["errors"].append({"job": "statement_delivery_queue", "error": str(exc)})

    try:
        summary["unknown_payment_dispatches"] = await _call(_mark_stuck_payment_dispatches, get_settings().PAYMENT_DISPATCH_STUCK_SECONDS)
    except Exception as exc:
        logger.exception("marking stuck payment dispatches failed")
        summary["errors"].append({"job": "payment_dispatch_reconcile", "error": str(exc)})

    for intent_id in await _payment_dispatch_ids():
        try:
            outcome = await _dispatch_payment_intent(intent_id)
            if outcome:
                summary["payment_dispatches"].append({"intent_id": intent_id, "status": outcome})
        except Exception as exc:
            logger.exception("payment dispatch %s failed", intent_id)
            summary["errors"].append({"job": "payment_dispatch", "id": intent_id, "error": str(exc)})

    for intent_id in await _unknown_payment_ids():
        try:
            outcome = await _reconcile_unknown_payment(intent_id)
            if outcome:
                summary["payment_reconciliations"].append({"intent_id": intent_id, "status": outcome})
        except Exception as exc:
            logger.exception("payment reconciliation %s failed", intent_id)
            summary["errors"].append({"job": "payment_reconciliation", "id": intent_id, "error": str(exc)})

    try:
        summary["overdue_instalments"] = await _call(_mark_overdue_instalments)
    except Exception as exc:
        logger.exception("marking overdue instalments failed")
        summary["errors"].append({"job": "overdue_instalments", "error": str(exc)})

    for auction_id in await _ids(PUBLISHED_AUCTIONS_SQL):
        try:
            result = await _call(repo.open_auction, auction_id)
            if result == "live":
                summary["opened"].append(auction_id)
        except Exception as exc:
            logger.exception("opening auction %s failed", auction_id)
            summary["errors"].append({"job": "open_auction", "id": auction_id, "error": str(exc)})

    for lot_id in await _ids(OPEN_LOTS_SQL):
        try:
            sale_id = await _call(repo.close_lot, lot_id)
            summary["closed"].append({"lot_id": lot_id, "sale_id": sale_id})
        except Exception as exc:
            logger.exception("closing lot %s failed", lot_id)
            summary["errors"].append({"job": "close_lot", "id": lot_id, "error": str(exc)})

    for auction_id in await _ids(FINISHABLE_AUCTIONS_SQL):
        try:
            result = await _call(repo.finish_auction, auction_id)
            if result == "closed":
                summary["finished"].append(auction_id)
        except Exception as exc:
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
        except Exception as exc:
            logger.exception("refund %s failed", refund_id)
            summary["errors"].append({"job": "refund", "id": refund_id, "error": str(exc)})

    try:
        summary["notifications"] = await _call(_notification_job)
        summary["audit_sealed"] = await _call(_seal_audit)
        summary["outbox_published"] = await _call(_publish_outbox)
    except Exception as exc:
        logger.exception("audit/outbox worker failed")
        summary["errors"].append({"job": "audit_outbox", "error": str(exc)})

    return summary

async def _refund_ids() -> list[str]:
    return await _ids("SELECT id FROM lb.refunds WHERE status = 'initiated' AND due_by >= clock_timestamp() ORDER BY due_by, id LIMIT 50")

async def _start_refund(handle, refund_id):
    return str((await handle.conn.execute(text("SELECT lb.start_refund_payout(CAST(:id AS uuid))"), {"id": refund_id})).scalar_one())

async def _record_refund(handle, attempt_id, result, code):
    await handle.conn.execute(text("SELECT lb.record_payout_result(CAST(:id AS uuid), :result, :code, true)"), {"id": attempt_id, "result": result, "code": code})

async def _mark_overdue_instalments(handle):
    return int((await handle.conn.execute(text("SELECT lb.mark_overdue_sale_instalments()"))).scalar_one())


async def _statement_delivery_queue(handle):
    rows = (await handle.conn.execute(text("SELECT id FROM lb.statement_delivery_outbox WHERE status IN ('pending', 'failed') AND attempts < 5 ORDER BY queued_at, id LIMIT 100 FOR UPDATE SKIP LOCKED"))).scalars().all()
    for row_id in rows:
        await handle.conn.execute(text("UPDATE lb.statement_delivery_outbox SET attempts = attempts + 1 WHERE id = :id"), {"id": row_id})
    return len(rows)


async def _payment_dispatch_ids() -> list[str]:
    return await _ids("SELECT o.payment_intent_id FROM lb.payment_dispatch_outbox o JOIN lb.payment_intents i ON i.id = o.payment_intent_id WHERE o.claimed_at IS NULL AND i.status = 'created' ORDER BY o.created_at, o.payment_intent_id LIMIT 50")


async def _claim_payment_dispatch(handle, intent_id):
    return bool((await handle.conn.execute(text("SELECT lb.claim_payment_dispatch(CAST(:id AS uuid))"), {"id": intent_id})).scalar_one())


async def _payment_intent_for_worker(intent_id: str) -> dict:
    ctx = RequestContext(actor_type="system")
    async with tx("worker", ctx) as conn:
        row = (await conn.execute(text("SELECT id, method, msisdn_e164, amount, reference, callback_token FROM lb.payment_intents WHERE id = CAST(:id AS uuid)"), {"id": intent_id})).mappings().one()
        return dict(row)


async def _save_payment_dispatch(handle, intent_id, status, reason=None, checkout=None, merchant=None):
    if checkout:
        await handle.conn.execute(text("SELECT lb.api_register_stk_checkout(CAST(:intent AS uuid), :merchant, :checkout)"), {"intent": intent_id, "merchant": merchant, "checkout": checkout})
    await handle.conn.execute(text("UPDATE lb.payment_intents SET status = :status, failure_reason = :reason WHERE id = CAST(:id AS uuid) AND status = 'dispatching'"), {"id": intent_id, "status": status, "reason": reason})


async def _mark_stuck_payment_dispatches(handle, seconds):
    return int((await handle.conn.execute(text("SELECT lb.mark_stuck_payment_dispatches(make_interval(secs => :seconds))"), {"seconds": seconds})).scalar_one())


async def _dispatch_payment_intent(intent_id: str) -> str | None:
    if not await _call(_claim_payment_dispatch, intent_id):
        return None
    intent = await _payment_intent_for_worker(intent_id)
    if intent["method"] == "paybill":
        await _call(_save_payment_dispatch, intent_id, "pending")
        return "pending"
    try:
        response = await get_mpesa().stk_push(
            msisdn=str(intent["msisdn_e164"]), amount=Decimal(str(intent["amount"])),
            reference=intent["reference"], description=f"LeakeyBid payment {intent['reference']}",
            callback_token=str(intent["callback_token"]),
        )
    except Exception as exc:  # provider timeout/uncertain errors must never auto-resend
        await _call(_save_payment_dispatch, intent_id, "unknown", str(exc))
        return "unknown"
    code = str(response.get("response_code", ""))
    checkout = response.get("checkout_request_id")
    if code not in ("", "0"):
        await _call(_save_payment_dispatch, intent_id, "failed", response.get("customer_message") or response.get("response_description") or "Provider rejected payment")
        return "failed"
    if not checkout:
        await _call(_save_payment_dispatch, intent_id, "unknown", "Provider accepted dispatch without a checkout request ID")
        return "unknown"
    await _call(_save_payment_dispatch, intent_id, "pending", checkout=checkout, merchant=response.get("merchant_request_id"))
    return "pending"


async def _unknown_payment_ids() -> list[str]:
    return await _ids("SELECT id FROM lb.payment_intents WHERE status = 'unknown' AND method = 'mpesa_stk' ORDER BY updated_at, id LIMIT 50")


async def _unknown_payment_details(intent_id: str) -> dict:
    ctx = RequestContext(actor_type="system")
    async with tx("worker", ctx) as conn:
        row = (await conn.execute(text("SELECT i.id, i.amount, i.msisdn_e164, i.reference, t.checkout_request_id FROM lb.payment_intents i JOIN lb.mpesa_transactions t ON t.payment_intent_id = i.id WHERE i.id = CAST(:id AS uuid) AND t.checkout_request_id IS NOT NULL ORDER BY t.created_at DESC LIMIT 1"), {"id": intent_id})).mappings().first()
        return dict(row) if row else {}


async def _confirm_query_payment(handle, intent_id, receipt, checkout, msisdn, amount, raw):
    await handle.conn.execute(text("SELECT lb.confirm_mpesa(CAST(:intent AS uuid), :receipt, :checkout, :msisdn, CAST(:amount AS numeric), CAST(:raw AS jsonb))"), {"intent": intent_id, "receipt": receipt, "checkout": checkout, "msisdn": msisdn, "amount": amount, "raw": raw})


async def _reconcile_unknown_payment(intent_id: str) -> str | None:
    details = await _unknown_payment_details(intent_id)
    if not details:
        return None
    response = await get_mpesa().stk_query(checkout_request_id=str(details["checkout_request_id"]))
    status = str(response.get("status") or response.get("result") or "pending").lower()
    if status in {"pending", "processing", "unknown"}:
        return "unknown"
    if status in {"failed", "cancelled", "rejected"}:
        await _call(_save_payment_dispatch, intent_id, "failed", response.get("result_description") or "Provider rejected payment")
        return "failed"
    receipt = response.get("receipt") or response.get("mpesa_receipt")
    if status in {"succeeded", "success", "paid"} and receipt:
        await _call(_confirm_query_payment, intent_id, str(receipt), str(details["checkout_request_id"]), str(response.get("msisdn") or details["msisdn_e164"]), response.get("amount", details["amount"]), json.dumps(response))
        return "succeeded"
    return "unknown"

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

async def _notification_job(handle):
    reminders = await notifications_service.enqueue_due_reminders(handle)
    delivered = await notifications_service.deliver_queued(handle)
    return {"reminders": reminders, "delivered": delivered}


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
        except Exception:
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
