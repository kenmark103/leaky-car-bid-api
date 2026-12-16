import json

from sqlalchemy import text

from app.integrations.sms import get_sms


async def enqueue_booking_notification(handle, booking_id: str, template_code: str) -> dict | None:
    row = (await handle.conn.execute(text("""
        INSERT INTO lb.notifications (recipient_type, recipient_id, channel, template_code, payload, to_address, status, queued_at, related_type, related_id)
        SELECT 'bidder', b.bidder_id, t.channel,
               t.code, jsonb_build_object('starts_at', to_char(b.starts_at AT TIME ZONE 'Africa/Nairobi', 'YYYY-MM-DD HH24:MI')),
               u.mobile_e164, 'queued', clock_timestamp(), 'viewing_booking', b.id
        FROM lb.viewing_bookings b
        JOIN lb.bidders u ON u.id = b.bidder_id
        JOIN lb.notification_templates t ON t.code = :template
        WHERE b.id = CAST(:booking_id AS uuid)
          AND NOT EXISTS (SELECT 1 FROM lb.notifications n WHERE n.related_type = 'viewing_booking' AND n.related_id = b.id AND n.template_code = t.code)
        RETURNING id, related_id, template_code, status
    """), {"booking_id": booking_id, "template": template_code})).mappings().first()
    return dict(row) if row else None


async def deliver_queued(handle, limit: int = 100) -> int:
    rows = (await handle.conn.execute(text("""
        SELECT n.id, n.to_address, n.payload, t.body
        FROM lb.notifications n JOIN lb.notification_templates t ON t.code = n.template_code
        WHERE n.status IN ('queued', 'failed') AND n.attempts < 5
        ORDER BY n.queued_at, n.id LIMIT :limit
        FOR UPDATE OF n SKIP LOCKED
    """), {"limit": limit})).mappings().all()
    delivered = 0
    for row in rows:
        message = row["body"]
        for key, value in (row["payload"] or {}).items():
            message = message.replace("{{" + key + "}}", str(value))
        try:
            provider_id = await get_sms().send(row["to_address"], message)
            await handle.conn.execute(text("UPDATE lb.notifications SET status = 'delivered', provider_message_id = :provider_id, sent_at = clock_timestamp(), delivered_at = clock_timestamp(), attempts = attempts + 1, error = NULL WHERE id = :id"), {"id": row["id"], "provider_id": provider_id})
            delivered += 1
        except Exception as exc:
            await handle.conn.execute(text("UPDATE lb.notifications SET status = 'failed', attempts = attempts + 1, error = :error WHERE id = :id"), {"id": row["id"], "error": str(exc)[:500]})
    return delivered


async def enqueue_due_reminders(handle) -> int:
    rows = (await handle.conn.execute(text("""
        SELECT b.id FROM lb.viewing_bookings b
        WHERE b.status = 'booked' AND b.reminder_sent_at IS NULL
          AND b.starts_at BETWEEN clock_timestamp() AND clock_timestamp() + interval '24 hours'
    """))).scalars().all()
    count = 0
    for booking_id in rows:
        if await enqueue_booking_notification(handle, str(booking_id), "booking.reminder"):
            await handle.conn.execute(text("UPDATE lb.viewing_bookings SET reminder_sent_at = clock_timestamp() WHERE id = :id AND reminder_sent_at IS NULL"), {"id": booking_id})
            count += 1
    return count
