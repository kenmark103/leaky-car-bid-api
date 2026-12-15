-- API helper functions owned by the schema owner and granted to the pool that needs them.
-- These exist only where the senior schema's column-limited grants make a documented flow impossible.

CREATE OR REPLACE FUNCTION lb.api_correct_bidder(
  p_bidder uuid,
  p_full_name text DEFAULT NULL,
  p_email citext DEFAULT NULL,
  p_mobile text DEFAULT NULL,
  p_id_type text DEFAULT NULL,
  p_id_number_enc bytea DEFAULT NULL,
  p_id_number_hash text DEFAULT NULL,
  p_id_last4 text DEFAULT NULL,
  p_id_country text DEFAULT NULL,
  p_company_name text DEFAULT NULL,
  p_kra_pin text DEFAULT NULL,
  p_registration_no text DEFAULT NULL
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE v uuid;
BEGIN
  UPDATE lb.bidders SET
    full_name = coalesce(p_full_name, full_name),
    email = coalesce(p_email, email),
    mobile_e164 = coalesce(p_mobile, mobile_e164),
    id_type = coalesce(p_id_type, id_type),
    id_number_enc = coalesce(p_id_number_enc, id_number_enc),
    id_number_hash = coalesce(p_id_number_hash, id_number_hash),
    id_last4 = coalesce(p_id_last4, id_last4),
    id_country = coalesce(p_id_country, id_country)
  WHERE id = p_bidder RETURNING id INTO v;
  IF v IS NULL THEN RAISE EXCEPTION 'bidder not found' USING ERRCODE = 'P0001'; END IF;
  IF p_company_name IS NOT NULL OR p_kra_pin IS NOT NULL OR p_registration_no IS NOT NULL THEN
    UPDATE lb.bidder_companies SET
      company_name = coalesce(p_company_name, company_name),
      kra_pin = coalesce(p_kra_pin, kra_pin),
      registration_no = coalesce(p_registration_no, registration_no)
    WHERE bidder_id = p_bidder;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'this bidder has no company record' USING ERRCODE = 'P0001';
    END IF;
  END IF;
  RETURN v;
END $$;

CREATE OR REPLACE FUNCTION lb.api_anonymise_bidder(p_bidder uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
BEGIN
  PERFORM lb.anonymise_bidder(p_bidder);
END $$;

CREATE OR REPLACE FUNCTION lb.api_otp_context(p_id uuid)
RETURNS TABLE (mobile_e164 text, bidder_id uuid, purpose text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
  SELECT mobile_e164, bidder_id, purpose FROM lb.otp_challenges WHERE id = p_id
$$;

GRANT EXECUTE ON FUNCTION lb.api_correct_bidder(uuid, text, citext, text, text, bytea, text, text, text, text, text, text) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_anonymise_bidder(uuid) TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.api_otp_context(uuid) TO leakeybid_app;
