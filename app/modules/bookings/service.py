from app.core.errors import DomainError
from . import repo
async def create(handle, bidder, payload, channel="web"): return await repo.book(handle, bidder, payload.model_dump(), channel)
async def mine(handle, bidder): return {"items": await repo.list_mine(handle, bidder), "next_cursor": None}
async def cancel(handle, booking_id, payload):
    row = await repo.cancel(handle, booking_id, payload.reason)
    if not row: raise DomainError(404, "not_found", "Active booking not found")
    return row
async def remind(handle, booking_id):
    row = await repo.mark_reminder(handle, booking_id)
    if not row: raise DomainError(409, "invalid_state", "Booking is not eligible for a reminder")
    return row

