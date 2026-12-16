-- Task 18: commit-first provider dispatch.  The dispatch row is created in the
-- same transaction as the intent and is claimed before any provider call.
ALTER TABLE lb.payment_intents DROP CONSTRAINT IF EXISTS payment_intents_status_check;
UPDATE lb.payment_intents SET status = 'pending' WHERE status IN ('sent', 'waiting_pin', 'checking');
ALTER TABLE lb.payment_intents ADD CONSTRAINT payment_intents_status_check
  CHECK (status IN ('created', 'dispatching', 'pending', 'succeeded', 'failed', 'unknown', 'expired', 'cancelled'));
ALTER TABLE lb.payment_intents ADD COLUMN IF NOT EXISTS callback_token text;
ALTER TABLE lb.payment_intents ADD COLUMN IF NOT EXISTS dispatching_at timestamptz;
UPDATE lb.payment_intents SET callback_token = encode(public.gen_random_bytes(24), 'hex') WHERE callback_token IS NULL;
ALTER TABLE lb.payment_intents ALTER COLUMN callback_token SET DEFAULT encode(public.gen_random_bytes(24), 'hex');
ALTER TABLE lb.payment_intents ALTER COLUMN callback_token SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS payment_intents_callback_token_uq ON lb.payment_intents (callback_token);

CREATE TABLE IF NOT EXISTS lb.payment_dispatch_outbox (
  payment_intent_id uuid PRIMARY KEY REFERENCES lb.payment_intents(id),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  claimed_at timestamptz,
  attempts integer NOT NULL DEFAULT 0
);
REVOKE ALL ON TABLE lb.payment_dispatch_outbox FROM PUBLIC;
GRANT SELECT, UPDATE ON TABLE lb.payment_dispatch_outbox TO leakeybid_worker;

CREATE OR REPLACE FUNCTION lb.enqueue_payment_dispatch() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF NEW.method IN ('mpesa_stk', 'paybill') THEN
    INSERT INTO lb.payment_dispatch_outbox (payment_intent_id) VALUES (NEW.id) ON CONFLICT DO NOTHING;
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS payment_intent_dispatch_outbox ON lb.payment_intents;
CREATE TRIGGER payment_intent_dispatch_outbox AFTER INSERT ON lb.payment_intents
  FOR EACH ROW EXECUTE FUNCTION lb.enqueue_payment_dispatch();

-- Backfill intents created before this extension was applied.
INSERT INTO lb.payment_dispatch_outbox (payment_intent_id)
SELECT id FROM lb.payment_intents WHERE method IN ('mpesa_stk', 'paybill')
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION lb.claim_payment_dispatch(p_intent uuid) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE changed integer;
BEGIN
  UPDATE lb.payment_intents i
     SET status = 'dispatching', dispatching_at = clock_timestamp()
   WHERE i.id = p_intent AND i.status = 'created'
     AND i.method IN ('mpesa_stk', 'paybill');
  GET DIAGNOSTICS changed = ROW_COUNT;
  IF changed = 1 THEN
    UPDATE lb.payment_dispatch_outbox SET claimed_at = clock_timestamp(), attempts = attempts + 1
     WHERE payment_intent_id = p_intent AND claimed_at IS NULL;
    RETURN true;
  END IF;
  RETURN false;
END $$;

CREATE OR REPLACE FUNCTION lb.mark_stuck_payment_dispatches(p_age interval) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE changed integer;
BEGIN
  UPDATE lb.payment_intents SET status = 'unknown', failure_reason = 'provider dispatch was interrupted; reconciliation required'
   WHERE status = 'dispatching' AND dispatching_at <= clock_timestamp() - p_age;
  GET DIAGNOSTICS changed = ROW_COUNT;
  RETURN changed;
END $$;

CREATE OR REPLACE FUNCTION lb.prevent_unknown_payment_obligation() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF NEW.status IN ('created', 'dispatching', 'pending') AND (
       (NEW.deposit_id IS NOT NULL AND EXISTS (SELECT 1 FROM lb.payment_intents x WHERE x.deposit_id = NEW.deposit_id AND x.status = 'unknown'))
       OR (NEW.sale_id IS NOT NULL AND EXISTS (SELECT 1 FROM lb.payment_intents x WHERE x.sale_id = NEW.sale_id AND x.purpose = NEW.purpose AND x.status = 'unknown'))
     ) THEN
    RAISE EXCEPTION 'an earlier payment attempt for this obligation has an unknown provider outcome; reconcile it first' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS payment_intent_unknown_guard ON lb.payment_intents;
CREATE TRIGGER payment_intent_unknown_guard BEFORE INSERT ON lb.payment_intents
  FOR EACH ROW EXECUTE FUNCTION lb.prevent_unknown_payment_obligation();

-- Paybill confirmation has the same ledger/idempotency semantics as STK but
-- records the provider transaction as c2b_paybill and binds the account ref.
CREATE OR REPLACE FUNCTION lb.confirm_paybill(p_intent uuid, p_receipt text, p_msisdn text, p_amount numeric, p_account_reference text, p_raw jsonb DEFAULT '{}')
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE tx uuid; pay uuid; i lb.payment_intents; j uuid; inst uuid;
BEGIN
  INSERT INTO lb.mpesa_transactions (payment_intent_id, kind, mpesa_receipt, msisdn_e164, amount, account_reference, result_code, result_desc, transaction_time, raw, received_at)
  VALUES (p_intent, 'c2b_paybill', p_receipt, p_msisdn, p_amount, p_account_reference, 0, 'Paybill payment received.', clock_timestamp(), p_raw, clock_timestamp())
  ON CONFLICT DO NOTHING RETURNING id INTO tx;
  IF tx IS NULL THEN SELECT id INTO tx FROM lb.mpesa_transactions WHERE mpesa_receipt = p_receipt LIMIT 1; END IF;
  SELECT * INTO i FROM lb.payment_intents WHERE id = p_intent FOR UPDATE;
  IF i.reference <> p_account_reference THEN RAISE EXCEPTION 'Paybill account reference does not match payment intent'; END IF;
  SELECT id INTO pay FROM lb.payments WHERE mpesa_transaction_id = tx;
  IF FOUND THEN RETURN pay; END IF;
  IF i.amount <> p_amount THEN RAISE EXCEPTION 'M-Pesa paid % but % was requested', p_amount, i.amount; END IF;
  pay := gen_random_uuid();
  j := lb.post_journal('payment_received:' || p_receipt, 'payment_received', 'payment', pay,
       jsonb_build_array(jsonb_build_object('account', '1000', 'debit', p_amount, 'credit', 0), jsonb_build_object('account', '2050', 'debit', 0, 'credit', p_amount)));
  INSERT INTO lb.payments (id, bidder_id, payment_intent_id, method, amount, source_msisdn_e164, mpesa_transaction_id, confirmed_at, ledger_transaction_id)
  VALUES (pay, i.bidder_id, p_intent, 'mpesa', p_amount, p_msisdn, tx, clock_timestamp(), j);
  UPDATE lb.payment_intents SET status = 'succeeded' WHERE id = p_intent;
  IF i.purpose = 'deposit' THEN
    PERFORM lb.allocate('fund_deposit:' || pay, 'payment', pay, NULL, 'deposit', i.deposit_id, NULL, NULL, NULL, p_amount);
  ELSE
    SELECT id INTO inst FROM lb.sale_instalments WHERE sale_id = i.sale_id AND kind = CASE i.purpose WHEN 'first_payment' THEN 'first' ELSE 'balance' END;
    PERFORM lb.allocate('pay_instalment:' || pay, 'payment', pay, NULL, 'instalment', NULL, inst, NULL, NULL, p_amount);
  END IF;
  RETURN pay;
END $$;

REVOKE ALL ON FUNCTION lb.claim_payment_dispatch(uuid), lb.mark_stuck_payment_dispatches(interval), lb.confirm_paybill(uuid, text, text, numeric, text, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lb.claim_payment_dispatch(uuid), lb.mark_stuck_payment_dispatches(interval), lb.confirm_paybill(uuid, text, text, numeric, text, jsonb) TO leakeybid_worker;
GRANT EXECUTE ON FUNCTION lb.confirm_paybill(uuid, text, text, numeric, text, jsonb) TO leakeybid_worker;
