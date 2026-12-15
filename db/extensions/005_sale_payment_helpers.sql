-- Sale instalment payment intents use the same provider/callback flow as deposits.
CREATE OR REPLACE FUNCTION lb.api_create_sale_payment_intent(
  p_bidder uuid, p_sale uuid, p_instalment uuid, p_method text, p_key text, p_msisdn text DEFAULT NULL
) RETURNS TABLE (payment_intent_id uuid, reference text, amount numeric, replayed boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE existing lb.payment_intents; s lb.sales; i lb.sale_instalments; b lb.bidders; a lb.auctions;
        v_amount numeric; v_reference text; v_method text; v_purpose text;
BEGIN
  IF p_key IS NULL OR btrim(p_key) = '' THEN
    RAISE EXCEPTION 'idempotency key is required' USING ERRCODE = 'P0001';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext('lb_payment_intent'), hashtext(p_key));
  SELECT * INTO existing FROM lb.payment_intents WHERE idempotency_key = p_key;
  IF FOUND THEN
    IF existing.bidder_id <> p_bidder OR existing.sale_id IS DISTINCT FROM p_sale
       OR existing.method <> (CASE WHEN p_method = 'mpesa' THEN 'mpesa_stk' ELSE p_method END) THEN
      RAISE EXCEPTION 'idempotency key % was already used for a different payment', p_key USING ERRCODE = 'P0001';
    END IF;
    payment_intent_id := existing.id; reference := existing.reference; amount := existing.amount; replayed := true; RETURN NEXT; RETURN;
  END IF;
  SELECT * INTO s FROM lb.sales WHERE id = p_sale AND bidder_id = p_bidder FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'sale not found' USING ERRCODE = 'P0001'; END IF;
  SELECT * INTO i FROM lb.sale_instalments WHERE id = p_instalment AND sale_id = p_sale FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'instalment not found' USING ERRCODE = 'P0001'; END IF;
  IF i.status NOT IN ('open', 'overdue') THEN RAISE EXCEPTION 'instalment is % and cannot be paid', i.status USING ERRCODE = 'P0001'; END IF;
  v_amount := i.amount_due - lb.instalment_paid(i.id);
  IF v_amount <= 0 THEN RAISE EXCEPTION 'instalment is already paid' USING ERRCODE = 'P0001'; END IF;
  IF p_method NOT IN ('mpesa', 'bank') THEN RAISE EXCEPTION 'invalid payment method' USING ERRCODE = 'P0001'; END IF;
  v_method := CASE p_method WHEN 'mpesa' THEN 'mpesa_stk' ELSE 'bank' END;
  v_purpose := CASE i.kind WHEN 'first' THEN 'first_payment' ELSE 'balance' END;
  SELECT * INTO b FROM lb.bidders WHERE id = p_bidder;
  SELECT a.* INTO a FROM lb.auctions a JOIN lb.lots l ON l.auction_id = a.id WHERE l.id = (SELECT lot_id FROM lb.sales WHERE id = p_sale);
  v_reference := lb.api_payment_reference(b.bidder_number, a.auction_date);
  INSERT INTO lb.payment_intents (bidder_id, purpose, sale_id, amount, method, msisdn_e164, reference, status, expires_at, idempotency_key)
  VALUES (p_bidder, v_purpose, p_sale, v_amount, v_method, CASE WHEN p_method = 'mpesa' THEN p_msisdn ELSE NULL END,
          v_reference, 'created', i.due_at, p_key)
  RETURNING id INTO payment_intent_id;
  reference := v_reference; amount := v_amount; replayed := false; RETURN NEXT;
END $$;

REVOKE ALL ON FUNCTION lb.api_create_sale_payment_intent(uuid, uuid, uuid, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lb.api_create_sale_payment_intent(uuid, uuid, uuid, text, text, text) TO leakeybid_app;
