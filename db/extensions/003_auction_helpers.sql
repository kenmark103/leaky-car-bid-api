-- Auction lifecycle helpers. The senior schema grants backoffice only column-limited
-- UPDATE on auctions/lots, which does not include status transitions, current_close_at
-- or settings_version_id freezing; these functions run as owner and keep the rules here.

CREATE OR REPLACE FUNCTION lb.api_publish_auction(p_auction uuid) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE a lb.auctions; sv uuid; li record;
BEGIN
  SELECT * INTO a FROM lb.auctions WHERE id = p_auction FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'auction not found' USING ERRCODE = 'P0001'; END IF;
  IF a.status <> 'draft' THEN RAISE EXCEPTION 'only a draft auction can be published' USING ERRCODE = 'P0001'; END IF;
  IF NOT EXISTS (SELECT 1 FROM lb.lots WHERE auction_id = p_auction AND status = 'scheduled') THEN
    RAISE EXCEPTION 'an auction needs at least one scheduled lot before publishing' USING ERRCODE = 'P0001';
  END IF;
  SELECT id INTO sv FROM lb.settings_versions WHERE status = 'in_force'
   ORDER BY effective_from DESC NULLS LAST, version_no DESC LIMIT 1;
  IF sv IS NULL THEN RAISE EXCEPTION 'no settings version is in force' USING ERRCODE = 'P0001'; END IF;
  UPDATE lb.auctions SET status = 'published', settings_version_id = sv,
         published_at = clock_timestamp(), published_by = audit.actor() WHERE id = p_auction;
  FOR li IN SELECT l.id AS listing_id, l.valuation_amount
              FROM lb.lots lot JOIN lb.listings l ON l.id = lot.listing_id
             WHERE lot.auction_id = p_auction AND lot.status = 'scheduled' AND l.deposit_tier_id IS NULL
  LOOP
    UPDATE lb.listings SET deposit_tier_id = (
      SELECT dt.id FROM lb.deposit_tiers dt
       WHERE dt.settings_version_id = sv
         AND (dt.valuation_max IS NULL OR coalesce(li.valuation_amount, 0) <= dt.valuation_max)
       ORDER BY dt.tier_no LIMIT 1)
     WHERE id = li.listing_id AND deposit_tier_id IS NULL;
  END LOOP;
  RETURN p_auction;
END $$;

CREATE OR REPLACE FUNCTION lb.api_update_lot(
  p_lot uuid, p_lot_number text, p_sequence integer, p_opening_bid numeric,
  p_scheduled_close_at timestamptz, p_row_version integer DEFAULT NULL
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE l lb.lots; a lb.auctions;
BEGIN
  SELECT * INTO l FROM lb.lots WHERE id = p_lot FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'lot not found' USING ERRCODE = 'P0001'; END IF;
  IF p_row_version IS NOT NULL AND l.row_version <> p_row_version THEN
    RAISE EXCEPTION 'lot was changed by someone else' USING ERRCODE = 'P0001';
  END IF;
  SELECT * INTO a FROM lb.auctions WHERE id = l.auction_id FOR UPDATE;
  IF a.status NOT IN ('draft', 'published') THEN
    RAISE EXCEPTION 'lots can only be edited before the auction starts' USING ERRCODE = 'P0001';
  END IF;
  IF l.status <> 'scheduled' THEN
    RAISE EXCEPTION 'only a scheduled lot can be edited' USING ERRCODE = 'P0001';
  END IF;
  IF p_lot_number IS NULL OR btrim(p_lot_number) = '' THEN
    RAISE EXCEPTION 'lot number is required' USING ERRCODE = 'P0001';
  END IF;
  IF p_sequence IS NULL OR p_sequence < 1 THEN
    RAISE EXCEPTION 'sequence must be one or more' USING ERRCODE = 'P0001';
  END IF;
  IF p_opening_bid IS NULL OR p_opening_bid <= 0 THEN
    RAISE EXCEPTION 'opening bid must be greater than zero' USING ERRCODE = 'P0001';
  END IF;
  IF p_scheduled_close_at IS NULL THEN
    RAISE EXCEPTION 'scheduled close time is required' USING ERRCODE = 'P0001';
  END IF;
  UPDATE lb.lots SET lot_number = btrim(p_lot_number), sequence = p_sequence, opening_bid = p_opening_bid,
         scheduled_close_at = p_scheduled_close_at, current_close_at = p_scheduled_close_at
   WHERE id = p_lot;
  RETURN p_lot;
END $$;

CREATE OR REPLACE FUNCTION lb.api_reschedule_lots(p_auction uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE a lb.auctions;
BEGIN
  SELECT * INTO a FROM lb.auctions WHERE id = p_auction FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'auction not found' USING ERRCODE = 'P0001'; END IF;
  IF a.status NOT IN ('draft', 'published') THEN
    RAISE EXCEPTION 'lots can only be rescheduled before the auction starts' USING ERRCODE = 'P0001';
  END IF;
  UPDATE lb.lots
     SET scheduled_close_at = a.first_lot_closes_at + make_interval(secs => (sequence - 1) * a.lot_gap_seconds),
         current_close_at = a.first_lot_closes_at + make_interval(secs => (sequence - 1) * a.lot_gap_seconds)
   WHERE auction_id = p_auction AND status = 'scheduled';
END $$;

CREATE OR REPLACE FUNCTION lb.api_reorder_lots(p_auction uuid, p_lot_ids text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE a lb.auctions; ids uuid[]; n integer; active_count integer; distinct_count integer; lid uuid; pos integer := 0;
BEGIN
  SELECT * INTO a FROM lb.auctions WHERE id = p_auction FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'auction not found' USING ERRCODE = 'P0001'; END IF;
  IF a.status NOT IN ('draft', 'published') THEN
    RAISE EXCEPTION 'lots can only be reordered before the auction starts' USING ERRCODE = 'P0001';
  END IF;
  ids := CASE WHEN p_lot_ids IS NULL OR btrim(p_lot_ids) = '' THEN '{}'::uuid[]
              ELSE string_to_array(p_lot_ids, ',')::uuid[] END;
  SELECT count(*), count(DISTINCT x) INTO n, distinct_count FROM unnest(ids) x;
  IF n = 0 OR n <> distinct_count THEN
    RAISE EXCEPTION 'lot_ids need each lot once' USING ERRCODE = 'P0001';
  END IF;
  SELECT count(*) INTO active_count FROM lb.lots WHERE auction_id = p_auction AND status = 'scheduled';
  IF n <> active_count THEN
    RAISE EXCEPTION 'lot_ids need every scheduled lot in the auction' USING ERRCODE = 'P0001';
  END IF;
  IF EXISTS (SELECT 1 FROM unnest(ids) x WHERE NOT EXISTS (
      SELECT 1 FROM lb.lots l WHERE l.id = x AND l.auction_id = p_auction AND l.status = 'scheduled')) THEN
    RAISE EXCEPTION 'lot_ids need to belong to this auction' USING ERRCODE = 'P0001';
  END IF;
  -- Move every lot out of the way first so the unique (auction_id, sequence) constraint
  -- cannot clash while positions are being swapped.
  FOREACH lid IN ARRAY ids LOOP
    pos := pos + 1;
    UPDATE lb.lots SET sequence = 1000000 + pos WHERE id = lid;
  END LOOP;
  pos := 0;
  FOREACH lid IN ARRAY ids LOOP
    pos := pos + 1;
    UPDATE lb.lots
       SET sequence = pos,
           scheduled_close_at = a.first_lot_closes_at + make_interval(secs => (pos - 1) * a.lot_gap_seconds),
           current_close_at = a.first_lot_closes_at + make_interval(secs => (pos - 1) * a.lot_gap_seconds)
     WHERE id = lid;
  END LOOP;
END $$;

CREATE OR REPLACE FUNCTION lb.api_withdraw_lot(p_lot uuid, p_reason text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE l lb.lots; at_ timestamptz := clock_timestamp();
BEGIN
  SELECT * INTO l FROM lb.lots WHERE id = p_lot FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'lot not found' USING ERRCODE = 'P0001'; END IF;
  IF l.status NOT IN ('scheduled', 'open', 'paused') THEN
    RAISE EXCEPTION 'only an active lot can be withdrawn' USING ERRCODE = 'P0001';
  END IF;
  IF p_reason IS NULL OR btrim(p_reason) = '' THEN
    RAISE EXCEPTION 'a reason is required to withdraw a lot' USING ERRCODE = 'P0001';
  END IF;
  UPDATE lb.lots SET status = 'withdrawn', result = 'withdrawn', withdrawn_at = at_, withdrawn_by = audit.actor(),
         withdraw_reason = btrim(p_reason) WHERE id = p_lot;
  UPDATE lb.deposit_lot_holds SET state = 'released', released_at = at_, release_reason = 'lot_withdrawn'
   WHERE lot_id = p_lot AND state = 'leading' AND released_at IS NULL;
  UPDATE lb.incident_lots SET outcome = 'withdrawn', outcome_at = at_, outcome_by = audit.actor()
   WHERE lot_id = p_lot AND outcome IS NULL;
  UPDATE lb.listings SET status = 'published'
   WHERE id = l.listing_id AND status = 'in_auction'
     AND NOT EXISTS (SELECT 1 FROM lb.lots l2 WHERE l2.listing_id = l.listing_id AND l2.id <> p_lot
                       AND l2.status IN ('scheduled', 'open', 'paused'));
  RETURN p_lot;
END $$;

CREATE OR REPLACE FUNCTION lb.api_cancel_auction(p_auction uuid, p_reason text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE a lb.auctions; at_ timestamptz := clock_timestamp(); li record;
BEGIN
  SELECT * INTO a FROM lb.auctions WHERE id = p_auction FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'auction not found' USING ERRCODE = 'P0001'; END IF;
  IF a.status IN ('closed', 'cancelled') THEN
    RAISE EXCEPTION 'auction is already %', a.status USING ERRCODE = 'P0001';
  END IF;
  UPDATE lb.auctions SET status = 'cancelled', cancelled_at = at_, cancelled_by = audit.actor(),
         cancel_reason = coalesce(nullif(btrim(p_reason), ''), 'cancelled') WHERE id = p_auction;
  FOR li IN SELECT listing_id FROM lb.lots WHERE auction_id = p_auction AND status IN ('scheduled', 'open', 'paused') LOOP
    UPDATE lb.listings SET status = 'published'
     WHERE id = li.listing_id AND status = 'in_auction'
       AND NOT EXISTS (SELECT 1 FROM lb.lots l2 WHERE l2.listing_id = li.listing_id AND l2.auction_id <> p_auction
                         AND l2.status IN ('scheduled', 'open', 'paused'));
  END LOOP;
  UPDATE lb.deposit_lot_holds SET state = 'released', released_at = at_, release_reason = 'auction_cancelled'
   WHERE state = 'leading' AND released_at IS NULL
     AND lot_id IN (SELECT id FROM lb.lots WHERE auction_id = p_auction);
  UPDATE lb.lots SET status = 'cancelled', result = 'cancelled'
   WHERE auction_id = p_auction AND status IN ('scheduled', 'open', 'paused');
  RETURN p_auction;
END $$;

CREATE OR REPLACE FUNCTION lb.api_open_auction(p_auction uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE a lb.auctions; at_ timestamptz := clock_timestamp(); li record;
BEGIN
  SELECT * INTO a FROM lb.auctions WHERE id = p_auction FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'auction not found' USING ERRCODE = 'P0001'; END IF;
  IF a.status = 'live' THEN RETURN 'live'; END IF;
  IF a.status <> 'published' THEN RAISE EXCEPTION 'auction is % and cannot open', a.status USING ERRCODE = 'P0001'; END IF;
  IF at_ < a.bidding_opens_at THEN RETURN 'not_yet'; END IF;
  UPDATE lb.auctions SET status = 'live' WHERE id = p_auction;
  FOR li IN SELECT l.id AS lot_id, l.listing_id FROM lb.lots l WHERE l.auction_id = p_auction AND l.status = 'scheduled' FOR UPDATE LOOP
    UPDATE lb.lots SET status = 'open', reserve_snapshot = (SELECT li2.reserve_amount FROM lb.listings li2 WHERE li2.id = li.listing_id)
     WHERE id = li.lot_id;
    UPDATE lb.listings SET status = 'in_auction' WHERE id = li.listing_id AND status = 'published';
    IF FOUND THEN
      INSERT INTO lb.listing_status_events (listing_id, from_status, to_status, actor_type, actor_id, reason, occurred_at)
      VALUES (li.listing_id, 'published', 'in_auction', 'system', audit.actor(), 'auction opened', at_);
    END IF;
  END LOOP;
  RETURN 'live';
END $$;

GRANT EXECUTE ON FUNCTION lb.api_publish_auction(uuid) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_update_lot(uuid, text, integer, numeric, timestamptz, integer) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_reschedule_lots(uuid) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_reorder_lots(uuid, text) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_withdraw_lot(uuid, text) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_cancel_auction(uuid, text) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_open_auction(uuid) TO leakeybid_backoffice, leakeybid_worker;
-- live control: the staff API may close a lot or finish an auction by hand; the
-- worker already has these (schema grants) and remains the normal caller.
GRANT EXECUTE ON FUNCTION lb.close_lot(uuid), lb.finish_auction(uuid) TO leakeybid_backoffice;
-- bidders may see whether their below-reserve bid is still waiting for the
-- consignor; never the consignor contact, evidence or other bidders' rows.
GRANT SELECT (lot_id, decision, accepted_amount, recorded_at) ON lb.reserve_decisions TO leakeybid_app;

-- Public auction screens show the yards assigned to an auction.
GRANT SELECT ON lb.auction_yards TO leakeybid_app;
