-- Real-time events for SSE (BLUEPRINT section 9).
-- This file is separate from the senior schema on purpose: it adds AFTER INSERT/UPDATE
-- triggers to lb.bids, lb.lots and lb.incidents. Payloads carry ids and status only
-- (no bidder names, phones, amounts or other bidder data) and stay well under 8000 bytes.
-- Listen on channel lb_events; core/realtime.py re-reads current state through the app pool.

CREATE OR REPLACE FUNCTION lb.notify_realtime() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE
  payload jsonb;
BEGIN
  IF TG_TABLE_NAME = 'bids' THEN
    SELECT jsonb_build_object(
             'table', 'bids',
             'action', TG_OP,
             'id', NEW.id,
             'lot_id', NEW.lot_id,
             'auction_id', l.auction_id,
             'status', NEW.status)
      INTO payload
      FROM lb.lots l WHERE l.id = NEW.lot_id;
  ELSIF TG_TABLE_NAME = 'lots' THEN
    IF TG_OP = 'UPDATE'
       AND NEW.status IS NOT DISTINCT FROM OLD.status
       AND NEW.current_close_at IS NOT DISTINCT FROM OLD.current_close_at
       AND NEW.high_bid_id IS NOT DISTINCT FROM OLD.high_bid_id
       AND NEW.result IS NOT DISTINCT FROM OLD.result THEN
      RETURN NULL;
    END IF;
    payload := jsonb_build_object(
                 'table', 'lots',
                 'action', TG_OP,
                 'id', NEW.id,
                 'auction_id', NEW.auction_id,
                 'status', NEW.status,
                 'result', NEW.result);
  ELSIF TG_TABLE_NAME = 'incidents' THEN
    payload := jsonb_build_object(
                 'table', 'incidents',
                 'action', TG_OP,
                 'id', NEW.id,
                 'auction_id', NEW.auction_id,
                 'status', NEW.status);
  END IF;

  IF payload IS NOT NULL THEN
    PERFORM pg_notify('lb_events', payload::text);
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

COMMENT ON FUNCTION lb.notify_realtime() IS
  'SSE fan-out: pg_notify(lb_events) with ids/status only; added by the API, not the senior schema.';
