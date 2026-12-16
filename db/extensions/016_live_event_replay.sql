-- Task 21: durable, ordered, resumable live-event feed.
CREATE TABLE IF NOT EXISTS lb.live_events (
  event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  topic text NOT NULL,
  lot_id uuid,
  auction_id uuid,
  event_type text NOT NULL,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

REVOKE ALL ON TABLE lb.live_events FROM PUBLIC;
GRANT SELECT ON TABLE lb.live_events TO leakeybid_app, leakeybid_backoffice, leakeybid_worker;
CREATE INDEX IF NOT EXISTS live_events_lot_cursor ON lb.live_events (lot_id, event_id);
CREATE INDEX IF NOT EXISTS live_events_auction_cursor ON lb.live_events (auction_id, event_id);

CREATE OR REPLACE FUNCTION lb.notify_realtime() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE
  payload jsonb;
  event_id bigint;
  event_type text;
BEGIN
  IF TG_TABLE_NAME = 'bids' THEN
    SELECT jsonb_build_object(
             'table', 'bids', 'action', TG_OP, 'id', NEW.id,
             'lot_id', NEW.lot_id, 'auction_id', l.auction_id, 'status', NEW.status)
      INTO payload FROM lb.lots l WHERE l.id = NEW.lot_id;
    event_type := CASE WHEN NEW.status = 'accepted' THEN 'bid.accepted' ELSE 'bid.rejected' END;
  ELSIF TG_TABLE_NAME = 'lots' THEN
    IF TG_OP = 'UPDATE'
       AND NEW.status IS NOT DISTINCT FROM OLD.status
       AND NEW.current_close_at IS NOT DISTINCT FROM OLD.current_close_at
       AND NEW.high_bid_id IS NOT DISTINCT FROM OLD.high_bid_id
       AND NEW.result IS NOT DISTINCT FROM OLD.result THEN
      RETURN NULL;
    END IF;
    payload := jsonb_build_object(
                 'table', 'lots', 'action', TG_OP, 'id', NEW.id,
                 'auction_id', NEW.auction_id, 'status', NEW.status, 'result', NEW.result);
    event_type := 'lot.changed';
  ELSIF TG_TABLE_NAME = 'incidents' THEN
    payload := jsonb_build_object(
                 'table', 'incidents', 'action', TG_OP, 'id', NEW.id,
                 'auction_id', NEW.auction_id, 'status', NEW.status);
    event_type := 'incident.changed';
  END IF;

  IF payload IS NOT NULL THEN
    INSERT INTO lb.live_events (topic, lot_id, auction_id, event_type, payload)
    VALUES (TG_TABLE_NAME, (payload ->> 'lot_id')::uuid, (payload ->> 'auction_id')::uuid, event_type, payload)
    RETURNING live_events.event_id INTO event_id;
    PERFORM pg_notify('lb_events', jsonb_build_object('event_id', event_id, 'topic', TG_TABLE_NAME, 'payload', payload)::text);
  END IF;
  RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS realtime_bid ON lb.bids;
CREATE TRIGGER realtime_bid AFTER INSERT OR UPDATE ON lb.bids
  FOR EACH ROW EXECUTE FUNCTION lb.notify_realtime();
DROP TRIGGER IF EXISTS realtime_lot ON lb.lots;
CREATE TRIGGER realtime_lot AFTER INSERT OR UPDATE ON lb.lots
  FOR EACH ROW EXECUTE FUNCTION lb.notify_realtime();
DROP TRIGGER IF EXISTS realtime_incident ON lb.incidents;
CREATE TRIGGER realtime_incident AFTER INSERT OR UPDATE ON lb.incidents
  FOR EACH ROW EXECUTE FUNCTION lb.notify_realtime();

COMMENT ON TABLE lb.live_events IS
  'Durable public live-event cursor; payload contains identifiers and state only, never bidder private data.';
