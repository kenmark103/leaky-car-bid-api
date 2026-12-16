-- Tasks 13-15: retry-safe booking moves, clerk actions, and notification delivery.
CREATE TABLE IF NOT EXISTS lb.booking_idempotency (
  scope text NOT NULL,
  idempotency_key text NOT NULL,
  request_hash char(64) NOT NULL,
  booking_id uuid NOT NULL REFERENCES lb.viewing_bookings(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (scope, idempotency_key)
);

REVOKE ALL ON TABLE lb.booking_idempotency FROM PUBLIC;
GRANT SELECT, INSERT ON TABLE lb.booking_idempotency TO leakeybid_app, leakeybid_backoffice;

ALTER TABLE lb.viewing_bookings ADD COLUMN IF NOT EXISTS video_join_link text;
GRANT UPDATE (status, clerk_id, cancelled_at, cancel_reason, reminder_sent_at, video_platform, video_join_link, starts_at, ends_at, row_version) ON lb.viewing_bookings TO leakeybid_backoffice;

CREATE INDEX IF NOT EXISTS notifications_retry_queue
  ON lb.notifications (status, queued_at, id)
  WHERE status IN ('queued', 'failed');

INSERT INTO lb.notification_templates (code, channel, subject, body)
VALUES
  ('booking.confirmed', 'sms', 'Viewing confirmed', 'Your LeakeyBid viewing is confirmed for {{starts_at}}.'),
  ('booking.reminder', 'sms', 'Viewing reminder', 'Reminder: your LeakeyBid viewing starts at {{starts_at}}.')
ON CONFLICT (code) DO NOTHING;

DROP TRIGGER IF EXISTS viewing_booking_outbox ON lb.viewing_bookings;
CREATE TRIGGER viewing_booking_outbox AFTER INSERT OR UPDATE ON lb.viewing_bookings
  FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();
