import hashlib
import json

from sqlalchemy import text

from app.core.deps import TxHandle


async def book(handle, bidder, data, channel="web"):
    row = (await handle.conn.execute(text("SELECT booking_id, booked, reason FROM lb.book_viewing(CAST(:bidder AS uuid), CAST(:yard AS uuid), :kind, :starts_at, CAST(:listings AS uuid[]), :channel)"), {"bidder": bidder, "channel": channel, "listings": data["listing_ids"], **data})).mappings().one()
    return dict(row)

async def get_idempotency(handle, scope: str, key: str) -> dict | None:
    row = (await handle.conn.execute(text("SELECT request_hash, booking_id FROM lb.booking_idempotency WHERE scope = :scope AND idempotency_key = :key"), {"scope": scope, "key": key})).mappings().first()
    return dict(row) if row else None

async def put_idempotency(handle, scope: str, key: str, request_hash: str, booking_id: str) -> None:
    await handle.conn.execute(text("INSERT INTO lb.booking_idempotency (scope, idempotency_key, request_hash, booking_id) VALUES (:scope, :key, :request_hash, CAST(:booking_id AS uuid))"), {"scope": scope, "key": key, "request_hash": request_hash, "booking_id": booking_id})

async def detail(handle, booking_id: str) -> dict | None:
    row = (await handle.conn.execute(text("SELECT id, yard_id, bidder_id, kind, video_platform, video_join_link, starts_at, ends_at, status, channel, clerk_id, cancel_reason, reminder_sent_at, row_version, created_at FROM lb.viewing_bookings WHERE id = CAST(:id AS uuid)"), {"id": booking_id})).mappings().first()
    return dict(row) if row else None

async def set_video_details(handle, booking_id: str, platform: str | None) -> None:
    await handle.conn.execute(text("UPDATE lb.viewing_bookings SET video_platform = :platform WHERE id = CAST(:id AS uuid)"), {"id": booking_id, "platform": platform})

async def availability(handle, yard_id: str, from_at, to_at, kind: str) -> list[dict]:
    rows = (await handle.conn.execute(text("""
        SELECT slots.starts_at, slots.ends_at,
               CASE WHEN coalesce(count(b.id), 0) < CASE WHEN :kind = 'video_tour' THEN r.video_clerks ELSE r.people_per_visit END THEN true ELSE false END AS available,
               coalesce(count(b.id), 0)::int AS booked,
               CASE WHEN :kind = 'video_tour' THEN r.video_clerks ELSE r.people_per_visit END AS capacity
        FROM lb.yard_booking_rules r
        CROSS JOIN LATERAL generate_series(:from_at::timestamptz, :to_at::timestamptz - make_interval(mins => CASE WHEN :kind = 'video_tour' THEN r.video_minutes ELSE r.visit_minutes END), make_interval(mins => CASE WHEN :kind = 'video_tour' THEN r.video_minutes ELSE r.visit_minutes END)) slots(starts_at)
        CROSS JOIN LATERAL (SELECT slots.starts_at + make_interval(mins => CASE WHEN :kind = 'video_tour' THEN r.video_minutes ELSE r.visit_minutes END) AS ends_at) ends
        LEFT JOIN lb.viewing_bookings b ON b.yard_id = r.yard_id AND b.kind = :kind AND b.starts_at = slots.starts_at AND b.status IN ('booked', 'checked_in')
        WHERE r.yard_id = CAST(:yard_id AS uuid)
        GROUP BY slots.starts_at, ends.ends_at, r.video_clerks, r.people_per_visit, r.video_minutes, r.visit_minutes
        ORDER BY slots.starts_at
    """), {"yard_id": yard_id, "from_at": from_at, "to_at": to_at, "kind": kind})).mappings().all()
    return [dict(row) for row in rows]

async def move(handle, booking_id: str, yard_id: str, starts_at, row_version: int) -> dict | None:
    row = (await handle.conn.execute(text("""
        UPDATE lb.viewing_bookings b SET starts_at = :starts_at,
          ends_at = :starts_at + (b.ends_at - b.starts_at), row_version = b.row_version + 1,
          status = 'booked', moved_from_id = b.id
        WHERE b.id = CAST(:id AS uuid) AND b.yard_id = CAST(:yard_id AS uuid)
          AND b.status IN ('booked', 'checked_in') AND b.row_version = :row_version
          AND NOT EXISTS (SELECT 1 FROM lb.viewing_bookings x WHERE x.bidder_id = b.bidder_id AND x.starts_at = :starts_at AND x.status IN ('booked','checked_in') AND x.id <> b.id)
          AND (SELECT count(*) FROM lb.viewing_bookings x WHERE x.yard_id = b.yard_id AND x.kind = b.kind AND x.starts_at = :starts_at AND x.status IN ('booked','checked_in') AND x.id <> b.id) < (SELECT CASE WHEN b.kind = 'video_tour' THEN video_clerks ELSE people_per_visit END FROM lb.yard_booking_rules WHERE yard_id = b.yard_id)
        RETURNING b.id
    """), {"id": booking_id, "yard_id": yard_id, "starts_at": starts_at, "row_version": row_version})).mappings().first()
    return await detail(handle, booking_id) if row else None
async def list_mine(handle, bidder):
    rows = (await handle.conn.execute(text("SELECT id, yard_id, kind, starts_at, ends_at, status, channel, created_at FROM lb.viewing_bookings WHERE bidder_id = CAST(:bidder AS uuid) ORDER BY starts_at DESC"), {"bidder": bidder})).mappings().all()
    return [dict(x) for x in rows]

async def get_booking(handle, booking_id: str) -> dict | None:
    row = (await handle.conn.execute(text(
        "SELECT id, yard_id, bidder_id, status, starts_at, ends_at FROM lb.viewing_bookings WHERE id = CAST(:id AS uuid)"
    ), {"id": booking_id})).mappings().first()
    return dict(row) if row else None

async def list_admin(handle, yard_ids: list[str] | None) -> list[dict]:
    where = "TRUE"
    params = {}
    if yard_ids is not None:
        where = "yard_id = ANY(CAST(:yards AS uuid[]))"
        params["yards"] = yard_ids
    rows = (await handle.conn.execute(text(
        "SELECT id, yard_id, bidder_id, kind, starts_at, ends_at, status, channel, clerk_id, created_at "
        f"FROM lb.viewing_bookings WHERE {where} ORDER BY starts_at DESC"
    ), params)).mappings().all()
    return [dict(x) for x in rows]

async def cancel(handle, booking_id: str, reason: str | None) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.viewing_bookings SET status = 'cancelled', cancelled_at = clock_timestamp(), cancel_reason = :reason, row_version = row_version + 1 WHERE id = CAST(:id AS uuid) AND status IN ('booked','checked_in') RETURNING id, yard_id, status, starts_at, ends_at, row_version"), {"id": booking_id, "reason": reason})).mappings().first()
    return await detail(handle, booking_id) if row else None

async def action(handle, booking_id: str, action_name: str, actor_id: str, row_version: int) -> dict | None:
    target = {"check_in": "checked_in", "complete": "attended", "no_show": "no_show"}[action_name]
    allowed = {"check_in": "booked", "complete": "checked_in", "no_show": "booked"}[action_name]
    row = (await handle.conn.execute(text("UPDATE lb.viewing_bookings SET status = :target, clerk_id = :actor, row_version = row_version + 1 WHERE id = CAST(:id AS uuid) AND status = :allowed AND row_version = :row_version RETURNING id, yard_id, status, clerk_id, row_version, starts_at, ends_at"), {"id": booking_id, "target": target, "allowed": allowed, "actor": actor_id, "row_version": row_version})).mappings().first()
    return dict(row) if row else None

async def undo_no_show(handle, booking_id: str, actor_id: str, row_version: int) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.viewing_bookings SET status = 'booked', clerk_id = :actor, row_version = row_version + 1 WHERE id = CAST(:id AS uuid) AND status = 'no_show' AND row_version = :row_version RETURNING id, yard_id, status, clerk_id, row_version, starts_at, ends_at"), {"id": booking_id, "actor": actor_id, "row_version": row_version})).mappings().first()
    return dict(row) if row else None

async def assign(handle, booking_id: str, clerk_id: str, row_version: int) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.viewing_bookings SET clerk_id = CAST(:clerk_id AS uuid), row_version = row_version + 1 WHERE id = CAST(:id AS uuid) AND status IN ('booked','checked_in') AND row_version = :row_version RETURNING id, yard_id, clerk_id, status, row_version"), {"id": booking_id, "clerk_id": clerk_id, "row_version": row_version})).mappings().first()
    return dict(row) if row else None

async def mark_reminder(handle, booking_id: str) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.viewing_bookings SET reminder_sent_at = clock_timestamp() WHERE id = CAST(:id AS uuid) AND status = 'booked' AND reminder_sent_at IS NULL RETURNING id, reminder_sent_at"), {"id": booking_id})).mappings().first()
    return dict(row) if row else None

