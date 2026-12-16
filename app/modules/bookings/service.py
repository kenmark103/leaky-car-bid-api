import hashlib
import json

from sqlalchemy import text

from app.core.deps import accessible_yard_ids, assert_yard_access
from app.core.errors import DomainError
from app.modules.notifications import service as notifications_service

from . import repo


async def _assert_staff_booking_scope(handle, payload):
    """Bind staff-created bookings to the yard of every referenced listing."""
    if not getattr(handle, "staff", None):
        return
    await assert_yard_access(handle, payload.yard_id)
    listing_ids = list(dict.fromkeys(payload.listing_ids or []))
    if not listing_ids:
        return
    rows = (await handle.conn.execute(
        text(
            "SELECT id, yard_id FROM lb.listings "
            "WHERE id = ANY(CAST(:listing_ids AS uuid[]))"
        ),
        {"listing_ids": listing_ids},
    )).mappings().all()
    if len(rows) != len(listing_ids) or any(str(row["yard_id"]) != str(payload.yard_id) for row in rows):
        raise DomainError(403, "forbidden", "A booking listing belongs to another yard")

async def create(handle, bidder, payload, channel="web", key: str | None = None):
    await _assert_staff_booking_scope(handle, payload)
    data = payload.model_dump()
    if key:
        scope = f"booking:create:{bidder}"
        request_hash = hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
        previous = await repo.get_idempotency(handle, scope, key)
        if previous:
            if previous["request_hash"] != request_hash:
                raise DomainError(409, "idempotency_conflict", "Idempotency-Key was already used for a different booking")
            return {"booking_id": str(previous["booking_id"]), "booked": True, "replayed": True}
        result = await repo.book(handle, bidder, data, channel)
        if result.get("booked") and result.get("booking_id"):
            if data.get("video_platform"):
                await repo.set_video_details(handle, str(result["booking_id"]), data["video_platform"])
            await repo.put_idempotency(handle, scope, key, request_hash, str(result["booking_id"]))
            await notifications_service.enqueue_booking_notification(handle, str(result["booking_id"]), "booking.confirmed")
        return result

async def mine(handle, bidder): return {"items": await repo.list_mine(handle, bidder), "next_cursor": None}
async def admin_list(handle): return {"items": await repo.list_admin(handle, await accessible_yard_ids(handle)), "next_cursor": None}
async def cancel(handle, booking_id, payload):
    booking = await repo.get_booking(handle, booking_id)
    if booking is None: raise DomainError(404, "not_found", "Booking not found")
    await assert_yard_access(handle, str(booking["yard_id"]))
    row = await repo.cancel(handle, booking_id, payload.reason)
    if not row: raise DomainError(404, "not_found", "Active booking not found")
    return row

async def bidder_cancel(handle, bidder_id, booking_id, payload):
    booking = await repo.get_booking(handle, booking_id)
    if booking is None or str(booking["bidder_id"]) != str(bidder_id):
        raise DomainError(404, "not_found", "Booking not found")
    return await repo.cancel(handle, booking_id, payload.reason)

async def move(handle, booking_id, payload):
    booking = await repo.get_booking(handle, booking_id)
    if booking is None:
        raise DomainError(404, "not_found", "Booking not found")
    if getattr(handle, "bidder", None) and str(booking["bidder_id"]) != str(handle.bidder["id"]):
        raise DomainError(404, "not_found", "Booking not found")
    if getattr(handle, "staff", None):
        await assert_yard_access(handle, str(booking["yard_id"]))
    row = await repo.move(handle, booking_id, payload.yard_id, payload.starts_at, payload.row_version)
    if not row:
        raise DomainError(409, "stale_version", "Booking is full, unavailable, or was changed; reload and retry")
    return row

async def clerk_action(handle, booking_id, action_name, payload):
    booking = await repo.get_booking(handle, booking_id)
    if booking is None:
        raise DomainError(404, "not_found", "Booking not found")
    await assert_yard_access(handle, str(booking["yard_id"]))
    row = await repo.action(handle, booking_id, action_name, handle.ctx.actor_id, payload.row_version)
    if not row:
        raise DomainError(409, "stale_version", "Booking state or version changed; reload and retry")
    return row

async def undo_no_show(handle, booking_id, payload):
    booking = await repo.get_booking(handle, booking_id)
    if booking is None:
        raise DomainError(404, "not_found", "Booking not found")
    await assert_yard_access(handle, str(booking["yard_id"]))
    row = await repo.undo_no_show(handle, booking_id, handle.ctx.actor_id, payload.row_version)
    if not row:
        raise DomainError(409, "stale_version", "Only a no-show booking can be restored with its current version")
    return row

async def assign(handle, booking_id, payload):
    booking = await repo.get_booking(handle, booking_id)
    if booking is None:
        raise DomainError(404, "not_found", "Booking not found")
    await assert_yard_access(handle, str(booking["yard_id"]))
    row = await repo.assign(handle, booking_id, payload.clerk_id, payload.row_version)
    if not row:
        raise DomainError(409, "stale_version", "Booking state or version changed; reload and retry")
    return row

async def availability(handle, yard_id, from_at, to_at, kind):
    if to_at <= from_at:
        raise DomainError(422, "invalid_value", "to_at must be after from_at")
    return {"items": await repo.availability(handle, yard_id, from_at, to_at, kind), "next_cursor": None}
async def remind(handle, booking_id):
    booking = await repo.get_booking(handle, booking_id)
    if booking is None: raise DomainError(404, "not_found", "Booking not found")
    await assert_yard_access(handle, str(booking["yard_id"]))
    row = await repo.mark_reminder(handle, booking_id)
    if not row: raise DomainError(409, "invalid_state", "Booking is not eligible for a reminder")
    return row

