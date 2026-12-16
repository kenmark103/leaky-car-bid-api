-- Phase 5: verified-identity onboarding.  This is deliberately a small
-- SECURITY DEFINER boundary: the app role never receives broad bidder writes.
ALTER TABLE lb.bidders ALTER COLUMN full_name DROP NOT NULL;
ALTER TABLE lb.bidders ALTER COLUMN id_type DROP NOT NULL;
ALTER TABLE lb.bidders ALTER COLUMN id_number_enc DROP NOT NULL;
ALTER TABLE lb.bidders ALTER COLUMN id_number_hash DROP NOT NULL;
ALTER TABLE lb.bidders ALTER COLUMN id_last4 DROP NOT NULL;

ALTER TABLE lb.documents DROP CONSTRAINT IF EXISTS documents_kind_check;
ALTER TABLE lb.documents ADD CONSTRAINT documents_kind_check CHECK (kind IN (
  'valuation_report', 'inspection_report', 'instruction_letter', 'bank_slip',
  'agreement', 'sale_confirmation', 'bill_of_sale', 'release_letter',
  'statement', 'terms', 'spreadsheet', 'data_export', 'national_id',
  'passport', 'incorporation_certificate', 'company_evidence', 'other'
));

CREATE TABLE IF NOT EXISTS lb.bidder_onboarding (
  bidder_id uuid PRIMARY KEY REFERENCES lb.bidders(id) ON DELETE CASCADE,
  step text NOT NULL DEFAULT 'profile' CHECK (step IN ('profile', 'individual_evidence', 'company_evidence', 'terms', 'complete')),
  displayed_terms_version_id uuid REFERENCES lb.terms_versions(id),
  company_name text,
  kra_pin text,
  registration_no text,
  authorised_person_role text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  row_version integer NOT NULL DEFAULT 1
);

CREATE OR REPLACE FUNCTION lb.api_onboard_bidder(
  p_issuer text, p_subject text, p_mobile text, p_kind text,
  p_full_name text DEFAULT NULL, p_email citext DEFAULT NULL,
  p_id_type text DEFAULT NULL, p_id_number_enc bytea DEFAULT NULL,
  p_id_number_hash text DEFAULT NULL, p_id_last4 text DEFAULT NULL,
  p_id_country text DEFAULT NULL, p_company_name text DEFAULT NULL,
  p_kra_pin text DEFAULT NULL, p_registration_no text DEFAULT NULL,
  p_authorised_person_role text DEFAULT NULL,
  p_displayed_terms uuid DEFAULT NULL, p_accept_terms uuid DEFAULT NULL
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE v_id uuid; v_terms lb.terms_versions; v_number integer;
BEGIN
  IF p_issuer IS NULL OR p_subject IS NULL OR p_mobile IS NULL THEN
    RAISE EXCEPTION 'verified bidder identity is required' USING ERRCODE = 'P0001';
  END IF;
  IF p_kind NOT IN ('individual', 'company') THEN
    RAISE EXCEPTION 'invalid bidder kind' USING ERRCODE = 'P0001';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext('leakeybid:bidder-number'));
  SELECT id INTO v_id FROM lb.bidders WHERE oidc_issuer = p_issuer AND oidc_subject = p_subject FOR UPDATE;
  IF v_id IS NULL THEN
    SELECT coalesce(max(bidder_number), 0) + 1 INTO v_number FROM lb.bidders;
    INSERT INTO lb.bidders (bidder_number, kind, full_name, email, mobile_e164,
      mobile_verified_at, id_type, id_number_enc, id_number_hash, id_last4,
      id_country, status, oidc_issuer, oidc_subject)
    VALUES (v_number, p_kind, p_full_name, p_email, p_mobile, now(), p_id_type,
      p_id_number_enc, p_id_number_hash, p_id_last4, p_id_country, 'active', p_issuer, p_subject)
    RETURNING id INTO v_id;
  ELSE
    UPDATE lb.bidders SET kind = p_kind, full_name = coalesce(p_full_name, full_name),
      email = coalesce(p_email, email), mobile_e164 = p_mobile, mobile_verified_at = now(),
      id_type = coalesce(p_id_type, id_type), id_number_enc = coalesce(p_id_number_enc, id_number_enc),
      id_number_hash = coalesce(p_id_number_hash, id_number_hash), id_last4 = coalesce(p_id_last4, id_last4),
      id_country = coalesce(p_id_country, id_country)
    WHERE id = v_id;
  END IF;
  INSERT INTO lb.bidder_onboarding (bidder_id, step, displayed_terms_version_id, company_name, kra_pin, registration_no, authorised_person_role)
  VALUES (v_id, CASE WHEN p_accept_terms IS NULL THEN 'profile' ELSE 'complete' END,
    p_displayed_terms, p_company_name, p_kra_pin, p_registration_no, p_authorised_person_role)
  ON CONFLICT (bidder_id) DO UPDATE SET displayed_terms_version_id = coalesce(EXCLUDED.displayed_terms_version_id, lb.bidder_onboarding.displayed_terms_version_id),
    company_name = coalesce(EXCLUDED.company_name, lb.bidder_onboarding.company_name),
    kra_pin = coalesce(EXCLUDED.kra_pin, lb.bidder_onboarding.kra_pin),
    registration_no = coalesce(EXCLUDED.registration_no, lb.bidder_onboarding.registration_no),
    authorised_person_role = coalesce(EXCLUDED.authorised_person_role, lb.bidder_onboarding.authorised_person_role),
    updated_at = now(), row_version = lb.bidder_onboarding.row_version + 1;
  IF p_kind = 'company' AND p_company_name IS NOT NULL AND p_kra_pin IS NOT NULL THEN
    INSERT INTO lb.bidder_companies (bidder_id, company_name, kra_pin, registration_no, authorised_person_role)
    VALUES (v_id, p_company_name, p_kra_pin, p_registration_no, p_authorised_person_role)
    ON CONFLICT (bidder_id) DO UPDATE SET company_name = coalesce(EXCLUDED.company_name, lb.bidder_companies.company_name),
      kra_pin = coalesce(EXCLUDED.kra_pin, lb.bidder_companies.kra_pin), registration_no = coalesce(EXCLUDED.registration_no, lb.bidder_companies.registration_no),
      authorised_person_role = coalesce(EXCLUDED.authorised_person_role, lb.bidder_companies.authorised_person_role);
  END IF;
  IF p_accept_terms IS NOT NULL THEN
    SELECT * INTO v_terms FROM lb.terms_versions WHERE id = p_accept_terms FOR UPDATE;
    IF v_terms.id IS NULL OR v_terms.status <> 'published' OR (v_terms.effective_from IS NOT NULL AND v_terms.effective_from > current_date) THEN
      RAISE EXCEPTION 'terms version is not published' USING ERRCODE = 'P0001';
    END IF;
    IF p_displayed_terms IS NULL OR p_displayed_terms <> p_accept_terms THEN
      RAISE EXCEPTION 'terms changed; refresh and review the current version' USING ERRCODE = 'P0001';
    END IF;
    IF EXISTS (SELECT 1 FROM lb.terms_versions WHERE status = 'published' AND (effective_from IS NULL OR effective_from <= current_date) AND version_no > v_terms.version_no) THEN
      RAISE EXCEPTION 'terms changed; refresh and review the current version' USING ERRCODE = 'P0001';
    END IF;
    INSERT INTO lb.terms_acceptances (bidder_id, terms_version_id, accepted_at) VALUES (v_id, p_accept_terms, now()) ON CONFLICT (bidder_id, terms_version_id) DO NOTHING;
    UPDATE lb.bidder_onboarding SET step = 'complete', updated_at = now() WHERE bidder_id = v_id;
  END IF;
  RETURN v_id;
END $$;

GRANT EXECUTE ON FUNCTION lb.api_onboard_bidder(text, text, text, text, text, citext, text, bytea, text, text, text, text, text, text, text, uuid, uuid) TO leakeybid_app;
GRANT SELECT, INSERT, UPDATE ON lb.bidder_onboarding TO leakeybid_app;

CREATE OR REPLACE FUNCTION lb.api_insert_bidder_document(
  p_owner uuid, p_kind text, p_visibility text, p_storage_key text,
  p_filename text, p_mime_type text, p_size bigint, p_sha256 text,
  p_supersedes uuid DEFAULT NULL, p_signed boolean DEFAULT false
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE v_id uuid;
BEGIN
  IF p_owner::text <> nullif(current_setting('app.actor_id', true), '') OR p_visibility <> 'owner' THEN
    RAISE EXCEPTION 'bidder document ownership refused' USING ERRCODE = 'P0001';
  END IF;
  INSERT INTO lb.documents (owner_type, owner_id, kind, visibility, storage_key, filename, mime_type, size_bytes, sha256, supersedes_id, signed)
  VALUES ('bidder', p_owner, p_kind, 'owner', p_storage_key, p_filename, p_mime_type, p_size, p_sha256, p_supersedes, p_signed)
  RETURNING id INTO v_id;
  RETURN v_id;
END $$;
GRANT EXECUTE ON FUNCTION lb.api_insert_bidder_document(uuid, text, text, text, text, text, bigint, text, uuid, boolean) TO leakeybid_app;
