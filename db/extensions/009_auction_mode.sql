-- Task 08: 1A showroom auctions are visible to the marketplace but are not
-- eligible for the online scheduler, deposits, or bids.
ALTER TABLE lb.auctions
  -- Existing auctions were created by the online engine before mode existed.
  -- New 1A creation goes through the API, whose default is onsite.
  ADD COLUMN IF NOT EXISTS mode text NOT NULL DEFAULT 'online';

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'auctions_mode_check' AND conrelid = 'lb.auctions'::regclass
  ) THEN
    ALTER TABLE lb.auctions
      ADD CONSTRAINT auctions_mode_check CHECK (mode IN ('onsite', 'online'));
  END IF;
END $$;

CREATE OR REPLACE FUNCTION lb.reject_onsite_online_open()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.mode <> 'online' AND NEW.status = 'live' AND OLD.status IS DISTINCT FROM NEW.status THEN
    RAISE EXCEPTION 'onsite auction cannot open in the online engine' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS onsite_online_open_guard ON lb.auctions;
CREATE TRIGGER onsite_online_open_guard
  BEFORE UPDATE OF status ON lb.auctions
  FOR EACH ROW EXECUTE FUNCTION lb.reject_onsite_online_open();

CREATE OR REPLACE FUNCTION lb.reject_onsite_online_deposit()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM lb.auctions WHERE id = NEW.auction_id AND mode <> 'online') THEN
    RAISE EXCEPTION 'deposits are not available for onsite auctions' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS onsite_deposit_guard ON lb.deposits;
CREATE TRIGGER onsite_deposit_guard
  BEFORE INSERT ON lb.deposits
  FOR EACH ROW EXECUTE FUNCTION lb.reject_onsite_online_deposit();

CREATE OR REPLACE FUNCTION lb.reject_onsite_online_bid()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM lb.lots l JOIN lb.auctions a ON a.id = l.auction_id
    WHERE l.id = NEW.lot_id AND a.mode <> 'online'
  ) THEN
    RAISE EXCEPTION 'online bidding is disabled for onsite auction' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS onsite_bid_guard ON lb.bids;
CREATE TRIGGER onsite_bid_guard
  BEFORE INSERT ON lb.bids
  FOR EACH ROW EXECUTE FUNCTION lb.reject_onsite_online_bid();

GRANT EXECUTE ON FUNCTION lb.reject_onsite_online_open(), lb.reject_onsite_online_deposit(), lb.reject_onsite_online_bid()
  TO leakeybid_app, leakeybid_worker, leakeybid_backoffice;
