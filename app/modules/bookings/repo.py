from sqlalchemy import text
from app.core.deps import TxHandle
async def book(handle, bidder, data):
    row = (await handle.conn.execute(text("SELECT booking_id, booked, reason FROM lb.book_viewing(CAST(:bidder AS uuid), CAST(:yard AS uuid), :kind, :starts_at, CAST(:listings AS uuid[]), :channel)"), {"bidder": bidder, "channel": "web", "listings": data["listing_ids"], **data})).mappings().one()
    return dict(row)
async def list_mine(handle, bidder):
    rows = (await handle.conn.execute(text("SELECT id, yard_id, kind, starts_at, ends_at, status, channel, created_at FROM lb.viewing_bookings WHERE bidder_id = CAST(:bidder AS uuid) ORDER BY starts_at DESC"), {"bidder": bidder})).mappings().all()
    return [dict(x) for x in rows]

