-- Payment / deposit helpers owned by the schema owner.
-- The senior schema grants the app pool INSERT on deposits/payment_intents/bank_transfers and
-- column-limited UPDATE on payment_intents, but the multi-row idempotent flows (deposit + intent
-- together, retry with a new intent, callback checkout mapping, API-side idempotency records)
-- need to run as one atomic unit. These helpers keep the rules in the database.

CREATE TABLE IF NOT EXISTS lb.api_stk_checkouts (
  checkout_request_id text NOT NULL,
  merchant_request_id text,
  payment_intent_id uuid NOT NULL REFERENCES lb.payment_intents(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (checkout_request_id)
);

CREATE TABLE IF NOT EXISTS lb.api_idempotency (
  scope text NOT NULL,
  key text NOT NULL,
  resource_id uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (scope, key)
);

REVOKE ALL ON TABLE lb.api_stk_checkouts, lb.api_idempotency FROM PUBLIC;

-- Payment references: LB-<bidder_number>-<MMDD>-D, with -2, -3 ... when the base is already taken.
CREATE OR REPLACE FUNCTION lb.api_payment_reference(p_bidder_number integer, p_auction_date date) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE
  base text;
  cand text;
  n integer := 1;
BEGIN
  base := 'LB-' || p_bidder_number::text || '-' || to_char(p_auction_date, 'MMDD') || '-D';
  PERFORM pg_advisory_xact_lock(hashtext('lb_payment_ref'), hashtext(base));
  LOOP
    cand := CASE WHEN n = 1 THEN base ELSE base || '-' || n::text END;
    EXIT WHEN NOT EXISTS (SELECT 1 FROM lb.payment_intents WHERE reference = cand);
    n := n + 1;
    IF n > 10000 THEN
      RAISE EXCEPTION 'could not allocate a payment reference for %', base USING ERRCODE = 'P0001';
    END IF;
  END LOOP;
  RETURN cand;
END $$;

-- Create a deposit and its first payment intent. Idempotent on p_key.
CREATE OR REPLACE FUNCTION lb.api_create_deposit(
  p_bidder uuid, p_auction uuid, p_tier uuid, p_method text, p_key text, p_msisdn text DEFAULT NULL
) RETURNS TABLE (deposit_id uuid, payment_intent_id uuid, reference text, replayed boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE
  existing lb.payment_intents;
  v_bidder lb.bidders;
  v_auction lb.auctions;
  v_tier lb.deposit_tiers;
  v_deposit lb.deposits;
  v_deposit_id uuid;
  v_intent_id uuid;
  v_reference text;
  v_intent_method text;
  v_msisdn text;
  v_deadline timestamptz;
BEGIN
  IF p_key IS NULL OR btrim(p_key) = '' THEN
    RAISE EXCEPTION 'idempotency key is required' USING ERRCODE = 'P0001';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext('lb_payment_intent'), hashtext(p_key));
  SELECT * INTO existing FROM lb.payment_intents WHERE idempotency_key = p_key;
  IF FOUND THEN
    IF existing.bidder_id <> p_bidder OR existing.purpose <> 'deposit' OR existing.deposit_id IS NULL THEN
      RAISE EXCEPTION 'idempotency key % was already used for a different payment', p_key USING ERRCODE = 'P0001';
    END IF;
    SELECT * INTO v_deposit FROM lb.deposits WHERE id = existing.deposit_id;
    IF v_deposit.id IS NULL OR v_deposit.bidder_id <> p_bidder OR v_deposit.auction_id <> p_auction
       OR v_deposit.tier_id IS DISTINCT FROM p_tier OR v_deposit.method <> p_method THEN
      RAISE EXCEPTION 'idempotency key % was already used for a different payment', p_key USING ERRCODE = 'P0001';
    END IF;
    deposit_id := v_deposit.id;
    payment_intent_id := existing.id;
    reference := existing.reference;
    replayed := true;
    RETURN NEXT;
    RETURN;
  END IF;

  SELECT * INTO v_bidder FROM lb.bidders WHERE id = p_bidder;
  IF NOT FOUND THEN RAISE EXCEPTION 'bidder not found' USING ERRCODE = 'P0001'; END IF;
  SELECT * INTO v_auction FROM lb.auctions WHERE id = p_auction;
  IF NOT FOUND THEN RAISE EXCEPTION 'auction not found' USING ERRCODE = 'P0001'; END IF;
  IF v_auction.status NOT IN ('published', 'live', 'paused') THEN
    RAISE EXCEPTION 'auction is % and cannot take deposits', v_auction.status USING ERRCODE = 'P0001';
  END IF;
  SELECT * INTO v_tier FROM lb.deposit_tiers WHERE id = p_tier;
  IF NOT FOUND THEN RAISE EXCEPTION 'deposit tier not found' USING ERRCODE = 'P0001'; END IF;
  IF v_tier.settings_version_id IS DISTINCT FROM v_auction.settings_version_id THEN
    RAISE EXCEPTION 'deposit tier does not apply to this auction' USING ERRCODE = 'P0001';
  END IF;
  IF v_tier.deposit_amount IS NULL OR v_tier.deposit_amount <= 0 THEN
    RAISE EXCEPTION 'deposit amount is not set' USING ERRCODE = 'P0001';
  END IF;
  IF p_method IS NULL OR p_method NOT IN ('mpesa', 'bank') THEN
    RAISE EXCEPTION 'invalid payment method' USING ERRCODE = 'P0001';
  END IF;
  IF NOT (p_method = ANY (coalesce(v_tier.methods, '{}'::text[]))) THEN
    RAISE EXCEPTION 'payment method % is not accepted for this tier', p_method USING ERRCODE = 'P0001';
  END IF;
  v_deadline := CASE p_method WHEN 'mpesa' THEN v_auction.mpesa_deposit_deadline ELSE v_auction.bank_deposit_deadline END;
  IF v_deadline IS NOT NULL AND now() > v_deadline THEN
    RAISE EXCEPTION 'the % deposit deadline has passed',
      CASE p_method WHEN 'mpesa' THEN 'M-Pesa' ELSE 'bank' END USING ERRCODE = 'P0001';
  END IF;
  IF p_method = 'mpesa' THEN
    IF p_msisdn IS NULL OR btrim(p_msisdn) = '' THEN
      RAISE EXCEPTION 'an M-Pesa mobile number is required' USING ERRCODE = 'P0001';
    END IF;
    v_msisdn := btrim(p_msisdn);
    IF v_msisdn !~ '^\+[1-9][0-9]{7,14}$' THEN
      RAISE EXCEPTION 'mobile number must be in international E.164 format' USING ERRCODE = 'P0001';
    END IF;
  ELSE
    v_msisdn := NULL;
  END IF;

  v_reference := lb.api_payment_reference(v_bidder.bidder_number, v_auction.auction_date);
  v_intent_method := CASE p_method WHEN 'mpesa' THEN 'mpesa_stk' ELSE 'bank' END;

  INSERT INTO lb.deposits (bidder_id, auction_id, tier_id, amount, lots_covered, method, status)
  VALUES (p_bidder, p_auction, p_tier, v_tier.deposit_amount, v_auction.lots_per_deposit, p_method,
          CASE p_method WHEN 'mpesa' THEN 'pending' ELSE 'awaiting_finance' END)
  RETURNING id INTO v_deposit_id;

  INSERT INTO lb.payment_intents
    (bidder_id, purpose, deposit_id, amount, method, msisdn_e164, reference, status, expires_at, idempotency_key)
  VALUES (p_bidder, 'deposit', v_deposit_id, v_tier.deposit_amount, v_intent_method, v_msisdn, v_reference, 'created', v_deadline, p_key)
  RETURNING id INTO v_intent_id;

  UPDATE lb.deposits SET payment_intent_id = v_intent_id WHERE id = v_deposit_id;

  deposit_id := v_deposit_id;
  payment_intent_id := v_intent_id;
  reference := v_reference;
  replayed := false;
  RETURN NEXT;
END $$;

-- Retry M-Pesa on a pending M-Pesa deposit: never changes old intents, points the deposit at the new one.
CREATE OR REPLACE FUNCTION lb.api_create_deposit_mpesa_intent(
  p_bidder uuid, p_deposit uuid, p_key text, p_msisdn text
) RETURNS TABLE (payment_intent_id uuid, reference text, replayed boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE
  existing lb.payment_intents;
  v_deposit lb.deposits;
  v_auction lb.auctions;
  v_bidder_number integer;
  v_intent_id uuid;
  v_reference text;
  v_msisdn text;
BEGIN
  IF p_key IS NULL OR btrim(p_key) = '' THEN
    RAISE EXCEPTION 'idempotency key is required' USING ERRCODE = 'P0001';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext('lb_payment_intent'), hashtext(p_key));
  SELECT * INTO existing FROM lb.payment_intents WHERE idempotency_key = p_key;
  IF FOUND THEN
    IF existing.bidder_id <> p_bidder OR existing.purpose <> 'deposit' OR existing.method <> 'mpesa_stk'
       OR existing.deposit_id IS DISTINCT FROM p_deposit THEN
      RAISE EXCEPTION 'idempotency key % was already used for a different payment', p_key USING ERRCODE = 'P0001';
    END IF;
    payment_intent_id := existing.id;
    reference := existing.reference;
    replayed := true;
    RETURN NEXT;
    RETURN;
  END IF;

  SELECT * INTO v_deposit FROM lb.deposits WHERE id = p_deposit AND bidder_id = p_bidder FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'deposit not found' USING ERRCODE = 'P0001'; END IF;
  IF v_deposit.method <> 'mpesa' THEN
    RAISE EXCEPTION 'this deposit is not an M-Pesa deposit' USING ERRCODE = 'P0001';
  END IF;
  IF v_deposit.status <> 'pending' THEN
    RAISE EXCEPTION 'deposit is % and cannot be paid again', v_deposit.status USING ERRCODE = 'P0001';
  END IF;
  SELECT * INTO v_auction FROM lb.auctions WHERE id = v_deposit.auction_id FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'auction not found' USING ERRCODE = 'P0001'; END IF;
  IF v_auction.status NOT IN ('published', 'live', 'paused') THEN
    RAISE EXCEPTION 'auction is % and cannot take deposits', v_auction.status USING ERRCODE = 'P0001';
  END IF;
  IF v_auction.mpesa_deposit_deadline IS NOT NULL AND now() > v_auction.mpesa_deposit_deadline THEN
    RAISE EXCEPTION 'the M-Pesa deposit deadline has passed' USING ERRCODE = 'P0001';
  END IF;
  IF p_msisdn IS NULL OR btrim(p_msisdn) = '' THEN
    RAISE EXCEPTION 'an M-Pesa mobile number is required' USING ERRCODE = 'P0001';
  END IF;
  v_msisdn := btrim(p_msisdn);
  IF v_msisdn !~ '^\+[1-9][0-9]{7,14}$' THEN
    RAISE EXCEPTION 'mobile number must be in international E.164 format' USING ERRCODE = 'P0001';
  END IF;
  SELECT bidder_number INTO v_bidder_number FROM lb.bidders WHERE id = p_bidder;
  IF NOT FOUND THEN RAISE EXCEPTION 'bidder not found' USING ERRCODE = 'P0001'; END IF;

  v_reference := lb.api_payment_reference(v_bidder_number, v_auction.auction_date);
  BEGIN
    INSERT INTO lb.payment_intents
      (bidder_id, purpose, deposit_id, amount, method, msisdn_e164, reference, status, expires_at, idempotency_key)
    VALUES (p_bidder, 'deposit', p_deposit, v_deposit.amount, 'mpesa_stk', v_msisdn, v_reference, 'created',
            v_auction.mpesa_deposit_deadline, p_key)
    RETURNING id INTO v_intent_id;
  EXCEPTION WHEN unique_violation THEN
    RAISE EXCEPTION 'idempotency key % was already used for a different payment', p_key USING ERRCODE = 'P0001';
  END;

  UPDATE lb.deposits SET payment_intent_id = v_intent_id WHERE id = p_deposit;

  payment_intent_id := v_intent_id;
  reference := v_reference;
  replayed := false;
  RETURN NEXT;
END $$;

-- Map STK checkout ids to intents; the provider callback only carries CheckoutRequestID.
CREATE OR REPLACE FUNCTION lb.api_register_stk_checkout(p_intent uuid, p_merchant text, p_checkout text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF p_checkout IS NULL OR btrim(p_checkout) = '' THEN
    RAISE EXCEPTION 'checkout_request_id is required' USING ERRCODE = 'P0001';
  END IF;
  INSERT INTO lb.api_stk_checkouts (checkout_request_id, merchant_request_id, payment_intent_id)
  VALUES (p_checkout, p_merchant, p_intent)
  ON CONFLICT (checkout_request_id) DO NOTHING;
END $$;

CREATE OR REPLACE FUNCTION lb.api_stk_intent(p_checkout text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
  SELECT payment_intent_id FROM lb.api_stk_checkouts WHERE checkout_request_id = p_checkout
$$;

-- Small API idempotency store for endpoints that write more than one row (bank claims, matching).
CREATE OR REPLACE FUNCTION lb.api_idem_lock(p_scope text, p_key text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext('lb_api_idem'), hashtext(coalesce(p_scope, '') || E'\n' || coalesce(p_key, '')));
END $$;

CREATE OR REPLACE FUNCTION lb.api_idem_get(p_scope text, p_key text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
  SELECT resource_id FROM lb.api_idempotency WHERE scope = p_scope AND key = p_key
$$;

CREATE OR REPLACE FUNCTION lb.api_idem_put(p_scope text, p_key text, p_resource uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  INSERT INTO lb.api_idempotency (scope, key, resource_id) VALUES (p_scope, p_key, p_resource)
  ON CONFLICT (scope, key) DO NOTHING;
END $$;

REVOKE ALL ON FUNCTION lb.api_payment_reference(integer, date) FROM PUBLIC;
REVOKE ALL ON FUNCTION lb.api_create_deposit(uuid, uuid, uuid, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION lb.api_create_deposit_mpesa_intent(uuid, uuid, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION lb.api_register_stk_checkout(uuid, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION lb.api_stk_intent(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION lb.api_idem_lock(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION lb.api_idem_get(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION lb.api_idem_put(text, text, uuid) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION lb.api_create_deposit(uuid, uuid, uuid, text, text, text) TO leakeybid_app;
GRANT EXECUTE ON FUNCTION lb.api_create_deposit_mpesa_intent(uuid, uuid, text, text) TO leakeybid_app;
GRANT EXECUTE ON FUNCTION lb.api_register_stk_checkout(uuid, text, text) TO leakeybid_app;
GRANT EXECUTE ON FUNCTION lb.api_stk_intent(text) TO leakeybid_worker, leakeybid_backoffice;
GRANT SELECT ON lb.api_stk_checkouts TO leakeybid_backoffice;
GRANT SELECT ON lb.mpesa_transactions TO leakeybid_app;
GRANT EXECUTE ON FUNCTION lb.api_idem_lock(text, text), lb.api_idem_get(text, text), lb.api_idem_put(text, text, uuid)
  TO leakeybid_app, leakeybid_backoffice;
