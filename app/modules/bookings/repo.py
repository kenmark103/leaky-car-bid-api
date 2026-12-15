from sqlalchemy import text
from app.core.deps import TxHandle
async def book(handle, bidder, data, channel="web"):
    row = (await handle.conn.execute(text("SELECT booking_id, booked, reason FROM lb.book_viewing(CAST(:bidder AS uuid), CAST(:yard AS uuid), :kind, :starts_at, CAST(:listings AS uuid[]), :channel)"), {"bidder": bidder, "channel": channel, "listings": data["listing_ids"], **data})).mappings().one()
    return dict(row)
async def list_mine(handle, bidder):
    rows = (await handle.conn.execute(text("SELECT id, yard_id, kind, starts_at, ends_at, status, channel, created_at FROM lb.viewing_bookings WHERE bidder_id = CAST(:bidder AS uuid) ORDER BY starts_at DESC"), {"bidder": bidder})).mappings().all()
    return [dict(x) for x in rows]

async def cancel(handle, booking_id: str, reason: str | None) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.viewing_bookings SET status = 'cancelled' WHERE id = CAST(:id AS uuid) AND status IN ('booked','checked_in') RETURNING id, yard_id, status, starts_at, ends_at"), {"id": booking_id})).mappings().first()
    return dict(row) if row else None

async def mark_reminder(handle, booking_id: str) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.viewing_bookings SET reminder_sent_at = clock_timestamp() WHERE id = CAST(:id AS uuid) AND status = 'booked' AND reminder_sent_at IS NULL RETURNING id, reminder_sent_at"), {"id": booking_id})).mappings().first()
    return dict(row) if row else None

