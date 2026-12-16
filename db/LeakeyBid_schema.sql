-- LeakeyBid · PostgreSQL 16 schema v2 (after the schema review). Amounts in KES as numeric(14,2).
-- Run as the owner role. Tables, keys and checks are generated from the ERD model; the rules that protect money,
-- bidding fairness and vehicle release follow at the end and are covered by tests/acceptance_tests.py.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE SCHEMA IF NOT EXISTS lb;
CREATE SCHEMA IF NOT EXISTS audit;
SET search_path = lb, audit, public;

-- ======================================================================
-- Module: Identity and access
-- ======================================================================
CREATE TABLE lb.staff_users (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  full_name                      text NOT NULL,
  email                          citext NOT NULL UNIQUE,
  mobile_e164                    text NOT NULL,
  status                         text NOT NULL CHECK (status IN ('invited', 'active', 'deactivated')),
  mfa_enabled                    boolean NOT NULL DEFAULT false,
  mfa_secret_enc                 bytea,
  invited_by                     uuid,
  invited_at                     timestamptz,
  invite_token_hash              text UNIQUE,
  invite_expires_at              timestamptz,
  activated_at                   timestamptz,
  access_ends_at                 timestamptz,
  deactivate_at                  timestamptz,
  deactivated_at                 timestamptz,
  deactivated_by                 uuid,
  deactivation_reason            text,
  last_active_at                 timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  oidc_issuer                    text,
  oidc_subject                   text,
  PRIMARY KEY (id)
);

CREATE UNIQUE INDEX uq_staff_users_oidc_identity
  ON lb.staff_users (oidc_issuer, oidc_subject)
  WHERE oidc_issuer IS NOT NULL AND oidc_subject IS NOT NULL;

CREATE TABLE lb.staff_sessions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  staff_id                       uuid NOT NULL,
  ip                             inet,
  user_agent                     text,
  started_at                     timestamptz NOT NULL,
  last_seen_at                   timestamptz,
  revoked_at                     timestamptz,
  revoked_by                     uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.staff_yards (
  staff_id                       uuid NOT NULL,
  yard_id                        uuid NOT NULL,
  assigned_at                    timestamptz NOT NULL,
  assigned_by                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  PRIMARY KEY (staff_id, yard_id)
);

CREATE TABLE lb.roles (
  id                             smallint NOT NULL,
  code                           text NOT NULL UNIQUE,
  name                           text NOT NULL,
  description                    text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.staff_roles (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  staff_id                       uuid NOT NULL,
  role_id                        smallint NOT NULL,
  reason                         text,
  granted_by                     uuid,
  granted_at                     timestamptz NOT NULL,
  approval_id                    uuid,
  revoked_at                     timestamptz,
  revoked_by                     uuid,
  revoke_reason                  text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.role_permissions (
  role_id                        smallint NOT NULL,
  permission_id                  smallint NOT NULL,
  granted_at                     timestamptz NOT NULL,
  granted_by                     uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE lb.permissions (
  id                             smallint NOT NULL,
  code                           text NOT NULL UNIQUE,
  description                    text,
  needs_second_approver          boolean NOT NULL DEFAULT false,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.bidders (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_number                  integer NOT NULL UNIQUE,
  kind                           text NOT NULL CHECK (kind IN ('individual', 'company')),
  full_name                      text NOT NULL,
  email                          citext UNIQUE,
  mobile_e164                    text NOT NULL UNIQUE,
  mobile_verified_at             timestamptz,
  id_type                        text NOT NULL CHECK (id_type IN ('national_id', 'passport')),
  id_number_enc                  bytea NOT NULL,
  id_number_hash                 text NOT NULL UNIQUE,
  id_last4                       char(4) NOT NULL,
  id_country                     char(2),
  status                         text NOT NULL CHECK (status IN ('active', 'suspended', 'closed')),
  suspended_at                   timestamptz,
  suspended_by                   uuid,
  suspension_reason              text,
  closed_at                      timestamptz,
  close_reason                   text,
  anonymised_at                  timestamptz,
  last_sign_in_at                timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  oidc_issuer                    text,
  oidc_subject                   text,
  PRIMARY KEY (id)
);

CREATE UNIQUE INDEX uq_bidders_oidc_identity
  ON lb.bidders (oidc_issuer, oidc_subject)
  WHERE oidc_issuer IS NOT NULL AND oidc_subject IS NOT NULL;

CREATE TABLE lb.bidder_companies (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL UNIQUE,
  company_name                   text NOT NULL,
  kra_pin                        text NOT NULL UNIQUE,
  registration_no                text,
  incorporation_document_id      uuid,
  authorised_person_role         text,
  verified_at                    timestamptz,
  verified_by                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.bidder_devices (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL,
  device_hash                    text NOT NULL,
  user_agent                     text,
  first_seen_at                  timestamptz NOT NULL,
  last_seen_at                   timestamptz,
  trusted_at                     timestamptz,
  revoked_at                     timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.otp_challenges (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  mobile_e164                    text NOT NULL,
  bidder_id                      uuid,
  purpose                        text NOT NULL CHECK (purpose IN ('register', 'new_device', 'change_mobile')),
  code_hash                      text NOT NULL,
  sent_at                        timestamptz NOT NULL,
  expires_at                     timestamptz NOT NULL,
  attempts                       smallint NOT NULL DEFAULT 0,
  consumed_at                    timestamptz,
  ip                             inet,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.data_requests (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL,
  type                           text NOT NULL CHECK (type IN ('access', 'correct', 'delete', 'close')),
  received_at                    timestamptz NOT NULL,
  channel                        text,
  details                        text,
  status                         text NOT NULL CHECK (status IN ('open', 'done', 'refused')),
  handled_by                     uuid,
  completed_at                   timestamptz,
  outcome_note                   text,
  export_document_id             uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

-- ======================================================================
-- Module: Vehicle inventory
-- ======================================================================
CREATE TABLE lb.makes (
  id                             smallint NOT NULL,
  name                           text NOT NULL UNIQUE,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.models (
  id                             integer NOT NULL,
  make_id                        smallint NOT NULL,
  name                           text NOT NULL,
  body_type                      text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.vehicles (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  chassis_number                 text NOT NULL UNIQUE,
  registration_number            text,
  make_id                        smallint NOT NULL,
  model_id                       integer NOT NULL,
  year_of_manufacture            smallint,
  first_registration_year        smallint,
  body_type                      text,
  doors                          smallint,
  seats                          smallint,
  engine_cc                      integer,
  fuel                           text CHECK (fuel IN ('petrol', 'diesel', 'hybrid', 'electric', 'other')),
  transmission                   text CHECK (transmission IN ('automatic', 'manual')),
  drive                          text CHECK (drive IN ('2wd', '4wd', 'awd')),
  steering                       text CHECK (steering IN ('right', 'left')),
  colour                         text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.shot_types (
  code                           text NOT NULL,
  label                          text NOT NULL,
  required                       boolean NOT NULL DEFAULT false,
  sort_order                     smallint NOT NULL,
  body_types                     text[],
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (code)
);

CREATE TABLE lb.condition_items (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  listing_id                     uuid NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('warning', 'missing', 'feature')),
  text                           text NOT NULL,
  sort_order                     smallint,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.listings (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  vehicle_id                     uuid NOT NULL,
  consignor_id                   uuid NOT NULL,
  consignor_reference            text,
  yard_id                        uuid NOT NULL,
  status                         text NOT NULL CHECK (status IN ('draft', 'in_review', 'published', 'in_auction', 'sold', 're_auction', 'withdrawn')),
  planned_auction_id             uuid,
  sale_reason                    text CHECK (sale_reason IN ('repossession', 'insurance_write_off', 'disposal')),
  runs                           text CHECK (runs IN ('starts_drives', 'starts_not_drives', 'no_start', 'not_tested')),
  keys_count                     smallint,
  logbook_status                 text,
  mileage_km                     integer,
  mileage_verified               boolean NOT NULL DEFAULT false,
  notes_public                   text,
  valuation_amount               numeric(14,2) CHECK (valuation_amount >= 0),
  reserve_amount                 numeric(14,2) CHECK (reserve_amount >= 0),
  price_guide_min                numeric(14,2) CHECK (price_guide_min >= 0),
  price_guide_max                numeric(14,2) CHECK (price_guide_max >= 0),
  deposit_tier_id                uuid,
  open_for_viewings              boolean NOT NULL DEFAULT false,
  import_row_id                  uuid,
  submitted_at                   timestamptz,
  submitted_by                   uuid,
  reviewed_at                    timestamptz,
  reviewed_by                    uuid,
  review_outcome                 text CHECK (review_outcome IN ('approved', 'sent_back')),
  review_note                    text,
  missing_shots_approval_id      uuid,
  published_at                   timestamptz,
  published_by                   uuid,
  withdrawn_at                   timestamptz,
  withdrawn_by                   uuid,
  withdraw_reason                text CHECK (withdraw_reason IN ('consignor_withdrew', 'owner_paid', 'wrong_details', 'damaged_or_missing')),
  withdraw_note                  text,
  withdraw_document_id           uuid,
  discarded_at                   timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.listing_status_events (
  id                             bigint GENERATED ALWAYS AS IDENTITY NOT NULL,
  listing_id                     uuid NOT NULL,
  from_status                    text,
  to_status                      text NOT NULL,
  actor_type                     text NOT NULL CHECK (actor_type IN ('staff', 'bidder', 'system')),
  actor_id                       uuid,
  reason                         text,
  occurred_at                    timestamptz NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.reserve_changes (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  listing_id                     uuid NOT NULL,
  old_amount                     numeric(14,2) NOT NULL CHECK (old_amount >= 0),
  new_amount                     numeric(14,2) NOT NULL CHECK (new_amount > 0),
  reason                         text NOT NULL,
  document_id                    uuid,
  approval_id                    uuid,
  status                         text NOT NULL CHECK (status IN ('pending', 'applied', 'rejected', 'withdrawn')),
  applied_at                     timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.media (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  listing_id                     uuid NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('photo', 'video')),
  shot_type_code                 text,
  damage_point_id                uuid,
  storage_key                    text NOT NULL UNIQUE,
  original_filename              text,
  mime_type                      text NOT NULL,
  size_bytes                     bigint NOT NULL,
  width                          integer,
  height                         integer,
  duration_s                     smallint,
  sha256                         char(64) NOT NULL,
  exif_stripped                  boolean NOT NULL DEFAULT false,
  watermarked                    boolean NOT NULL DEFAULT false,
  sort_order                     smallint,
  captured_by                    uuid,
  captured_at                    timestamptz,
  uploaded_at                    timestamptz,
  status                         text NOT NULL CHECK (status IN ('on_device', 'uploaded', 'processed', 'rejected')),
  rejected_reason                text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.damage_points (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  listing_id                     uuid NOT NULL,
  number                         smallint NOT NULL,
  view                           text NOT NULL CHECK (view IN ('top', 'front', 'rear', 'left', 'right')),
  x_pct                          numeric(5,2) NOT NULL,
  y_pct                          numeric(5,2) NOT NULL,
  label                          text NOT NULL,
  note                           text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.documents (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  owner_type                     text NOT NULL,
  owner_id                       uuid NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('valuation_report', 'inspection_report', 'instruction_letter', 'bank_slip', 'agreement', 'sale_confirmation', 'bill_of_sale', 'release_letter', 'statement', 'terms', 'spreadsheet', 'data_export', 'other')),
  visibility                     text NOT NULL CHECK (visibility IN ('public', 'staff', 'owner')),
  storage_key                    text NOT NULL UNIQUE,
  filename                       text NOT NULL,
  mime_type                      text NOT NULL,
  size_bytes                     bigint NOT NULL,
  sha256                         char(64) NOT NULL,
  signed                         boolean NOT NULL DEFAULT false,
  signed_at                      timestamptz,
  supersedes_id                  uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.import_batches (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  consignor_id                   uuid NOT NULL,
  file_document_id               uuid NOT NULL,
  planned_auction_id             uuid,
  column_mapping                 jsonb NOT NULL,
  defaults                       jsonb,
  rows_total                     integer,
  rows_ready                     integer,
  rows_error                     integer,
  rows_duplicate                 integer,
  status                         text NOT NULL CHECK (status IN ('mapping', 'checked', 'imported', 'abandoned')),
  imported_at                    timestamptz,
  imported_by                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.import_rows (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  batch_id                       uuid NOT NULL,
  row_number                     integer NOT NULL,
  raw                            jsonb NOT NULL,
  status                         text NOT NULL CHECK (status IN ('ready', 'error', 'duplicate', 'imported', 'skipped')),
  errors                         jsonb,
  duplicate_of_listing_id        uuid,
  listing_id                     uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.watchlist_items (
  bidder_id                      uuid NOT NULL,
  listing_id                     uuid NOT NULL,
  watched_at                     timestamptz NOT NULL,
  source                         text NOT NULL CHECK (source IN ('web', 'phone')),
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  PRIMARY KEY (bidder_id, listing_id)
);

-- ======================================================================
-- Module: Auction engine
-- ======================================================================
CREATE TABLE lb.auctions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  name                           text NOT NULL,
  auction_date                   date NOT NULL,
  status                         text NOT NULL CHECK (status IN ('draft', 'published', 'live', 'paused', 'closed', 'cancelled')),
  bidding_opens_at               timestamptz NOT NULL,
  first_lot_closes_at            timestamptz NOT NULL,
  lot_gap_seconds                integer NOT NULL,
  anti_snipe_window_s            smallint NOT NULL,
  anti_snipe_extension_s         smallint NOT NULL,
  viewing_from                   date,
  viewing_to                     date,
  bank_deposit_deadline          timestamptz,
  mpesa_deposit_deadline         timestamptz,
  lots_per_deposit               smallint NOT NULL,
  settings_version_id            uuid NOT NULL,
  description_public             text,
  published_at                   timestamptz,
  published_by                   uuid,
  cancelled_at                   timestamptz,
  cancelled_by                   uuid,
  cancel_reason                  text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.auction_yards (
  auction_id                     uuid NOT NULL,
  yard_id                        uuid NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  PRIMARY KEY (auction_id, yard_id)
);

CREATE TABLE lb.auction_changes (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  auction_id                     uuid NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('reschedule', 'cancel')),
  old_auction_date               date,
  new_auction_date               date,
  new_bidding_opens_at           timestamptz,
  new_viewing_from               date,
  new_viewing_to                 date,
  reason                         text NOT NULL,
  sms_text                       text,
  approval_id                    uuid,
  status                         text NOT NULL CHECK (status IN ('pending', 'applied', 'rejected')),
  applied_at                     timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.incidents (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  auction_id                     uuid NOT NULL,
  declared_at                    timestamptz NOT NULL,
  declared_by                    uuid,
  reason                         text NOT NULL,
  status                         text NOT NULL CHECK (status IN ('open', 'resolved')),
  planned_restart_at             timestamptz,
  resumed_at                     timestamptz,
  resume_approval_id             uuid,
  resolved_at                    timestamptz,
  notes                          text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.incident_lots (
  incident_id                    uuid NOT NULL,
  lot_id                         uuid NOT NULL,
  remaining_ms_at_pause          integer NOT NULL,
  outcome                        text CHECK (outcome IN ('resumed', 'cancelled', 'withdrawn')),
  outcome_at                     timestamptz,
  outcome_by                     uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (incident_id, lot_id)
);

CREATE TABLE lb.lots (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  auction_id                     uuid NOT NULL,
  listing_id                     uuid NOT NULL,
  lot_number                     text NOT NULL,
  sequence                       integer NOT NULL,
  opening_bid                    numeric(14,2) NOT NULL CHECK (opening_bid > 0),
  scheduled_close_at             timestamptz NOT NULL,
  current_close_at               timestamptz NOT NULL,
  extensions_count               smallint NOT NULL DEFAULT 0,
  status                         text NOT NULL CHECK (status IN ('scheduled', 'open', 'paused', 'closed', 'withdrawn', 'cancelled')),
  paused_remaining_ms            integer,
  reserve_snapshot               numeric(14,2) CHECK (reserve_snapshot >= 0),
  high_bid_id                    bigint,
  high_bidder_id                 uuid,
  bid_count                      integer NOT NULL DEFAULT 0,
  result                         text CHECK (result IN ('sold', 'below_reserve', 'no_bids', 'withdrawn', 'cancelled')),
  closed_at                      timestamptz,
  withdrawn_at                   timestamptz,
  withdrawn_by                   uuid,
  withdraw_reason                text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.reserve_decisions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  lot_id                         uuid NOT NULL UNIQUE,
  high_bid_id                    bigint NOT NULL,
  deadline_at                    timestamptz NOT NULL,
  decision                       text NOT NULL CHECK (decision IN ('pending', 'accepted', 'declined', 'lapsed')),
  accepted_amount                numeric(14,2) CHECK (accepted_amount >= 0),
  consignor_contact              text,
  evidence_document_id           uuid,
  recorded_by                    uuid,
  recorded_at                    timestamptz,
  next_auction_id                uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.bids (
  id                             bigint GENERATED ALWAYS AS IDENTITY NOT NULL,
  lot_id                         uuid NOT NULL,
  bidder_id                      uuid NOT NULL,
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  seq_no                         integer,
  status                         text NOT NULL CHECK (status IN ('accepted', 'rejected')),
  reject_reason                  text CHECK (reject_reason IN ('below_increment', 'price_changed', 'already_leading', 'lot_closed', 'auction_not_live', 'not_eligible', 'deposit_full', 'deposit_insufficient', 'phone_not_verified', 'suspended', 'terms_not_accepted')),
  server_received_at             timestamptz NOT NULL,
  client_sent_at                 timestamptz,
  idempotency_key                text NOT NULL UNIQUE,
  fast_bid                       boolean NOT NULL DEFAULT false,
  ip                             inet,
  user_agent                     text,
  device_id                      uuid,
  deposit_id                     uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

-- ======================================================================
-- Module: Financial operations
-- ======================================================================
CREATE TABLE lb.sales (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  lot_id                         uuid NOT NULL UNIQUE,
  bidder_id                      uuid NOT NULL,
  winning_bid_id                 bigint NOT NULL,
  hammer_price                   numeric(14,2) NOT NULL CHECK (hammer_price > 0),
  premium_rate                   numeric(5,2) NOT NULL,
  premium_amount                 numeric(14,2) NOT NULL CHECK (premium_amount >= 0),
  vat_rate                       numeric(5,2) NOT NULL,
  vat_amount                     numeric(14,2) NOT NULL CHECK (vat_amount >= 0),
  stamp_duty                     numeric(14,2) CHECK (stamp_duty >= 0),
  total_due                      numeric(14,2) NOT NULL CHECK (total_due > 0),
  commission_rate                numeric(5,2),
  commission_amount              numeric(14,2) CHECK (commission_amount >= 0),
  commission_vat                 numeric(14,2) CHECK (commission_vat >= 0),
  settings_version_id            uuid NOT NULL,
  status                         text NOT NULL CHECK (status IN ('awaiting_first', 'awaiting_balance', 'paid', 'defaulted', 'released', 'released_owing', 'cancelled')),
  paid_in_full_at                timestamptz,
  defaulted_at                   timestamptz,
  collector_name                 text,
  collector_id_last4             char(4),
  collector_id_hash              text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.sale_instalments (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  sale_id                        uuid NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('first', 'balance')),
  amount_due                     numeric(14,2) NOT NULL CHECK (amount_due > 0),
  due_at                         timestamptz NOT NULL,
  status                         text NOT NULL CHECK (status IN ('open', 'paid', 'overdue', 'forfeited', 'cancelled')),
  paid_at                        timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.deposits (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL,
  auction_id                     uuid NOT NULL,
  tier_id                        uuid,
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  lots_covered                   smallint NOT NULL,
  method                         text NOT NULL CHECK (method IN ('mpesa', 'bank')),
  payment_intent_id              uuid,
  status                         text NOT NULL CHECK (status IN ('pending', 'awaiting_finance', 'cleared', 'applied', 'refund_due', 'refunded', 'forfeited', 'carried_over')),
  cleared_at                     timestamptz,
  carried_to_auction_id          uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.deposit_lot_holds (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  deposit_id                     uuid NOT NULL,
  lot_id                         uuid NOT NULL,
  state                          text NOT NULL CHECK (state IN ('leading', 'won', 'released')),
  held_at                        timestamptz NOT NULL,
  released_at                    timestamptz,
  release_reason                 text CHECK (release_reason IN ('outbid', 'lost', 'declined', 'withdrawn')),
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.forfeitures (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  deposit_id                     uuid NOT NULL,
  sale_id                        uuid NOT NULL,
  reason                         text NOT NULL CHECK (reason IN ('missed_first_payment', 'missed_balance')),
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  requested_by                   uuid,
  approval_id                    uuid,
  forfeited_at                   timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.refunds (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  deposit_id                     uuid NOT NULL,
  bidder_id                      uuid NOT NULL,
  original_payment_id            uuid NOT NULL,
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  method                         text NOT NULL CHECK (method IN ('mpesa_b2c', 'bank')),
  destination_masked             text NOT NULL,
  idempotency_key                text NOT NULL UNIQUE,
  status                         text NOT NULL CHECK (status IN ('initiated', 'sent', 'received', 'failed', 'exception', 'completed', 'cancelled')),
  initiated_at                   timestamptz,
  due_by                         timestamptz NOT NULL,
  exception_reason               text,
  approval_id                    uuid,
  completed_at                   timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.refund_attempts (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  refund_id                      uuid NOT NULL,
  attempt_no                     smallint NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('b2c_send', 'status_query', 'bank_instruction')),
  requested_at                   timestamptz NOT NULL,
  requested_by                   uuid,
  provider_conversation_id       text UNIQUE,
  result                         text NOT NULL CHECK (result IN ('pending', 'success', 'failed', 'unknown')),
  result_code                    text,
  failure_confirmed_at           timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.payment_intents (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL,
  purpose                        text NOT NULL CHECK (purpose IN ('deposit', 'first_payment', 'balance')),
  deposit_id                     uuid,
  sale_id                        uuid,
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  method                         text NOT NULL CHECK (method IN ('mpesa_stk', 'paybill', 'bank')),
  msisdn_e164                    text,
  reference                      text NOT NULL UNIQUE,
  status                         text NOT NULL CHECK (status IN ('created', 'sent', 'waiting_pin', 'checking', 'succeeded', 'failed', 'expired', 'cancelled')),
  expires_at                     timestamptz,
  idempotency_key                text NOT NULL UNIQUE,
  failure_reason                 text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.mpesa_transactions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  payment_intent_id              uuid,
  refund_attempt_id              uuid,
  kind                           text NOT NULL CHECK (kind IN ('stk_push', 'c2b_paybill', 'status_query', 'b2c_result')),
  merchant_request_id            text,
  checkout_request_id            text UNIQUE,
  mpesa_receipt                  text UNIQUE,
  msisdn_e164                    text,
  amount                         numeric(14,2) CHECK (amount >= 0),
  account_reference              text,
  result_code                    integer,
  result_desc                    text,
  transaction_time               timestamptz,
  raw                            jsonb NOT NULL,
  received_at                    timestamptz NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.bank_transfers (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  payment_intent_id              uuid,
  bidder_id                      uuid NOT NULL,
  reference_quoted               text,
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  payer_name                     text,
  payer_account_masked           text,
  value_date                     date,
  slip_document_id               uuid,
  status                         text NOT NULL CHECK (status IN ('reported', 'matched', 'queried', 'confirmed', 'rejected')),
  query_note                     text,
  approval_id                    uuid,
  confirmed_at                   timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.bank_statement_lines (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  statement_file_id              uuid NOT NULL,
  account_last4                  char(4) NOT NULL,
  value_date                     date NOT NULL,
  amount                         numeric(14,2) NOT NULL,
  reference                      text,
  narrative                      text,
  bank_txn_id                    text,
  line_hash                      text NOT NULL UNIQUE,
  imported_at                    timestamptz NOT NULL,
  imported_by                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.reconciliation_matches (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  statement_line_id              uuid NOT NULL UNIQUE,
  bank_transfer_id               uuid NOT NULL UNIQUE,
  matched_amount                 numeric(14,2) NOT NULL CHECK (matched_amount > 0),
  difference                     numeric(14,2) NOT NULL,
  status                         text NOT NULL CHECK (status IN ('matched', 'discrepancy', 'resolved', 'rejected')),
  resolution_note                text,
  matched_by                     uuid,
  matched_at                     timestamptz NOT NULL,
  approval_id                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.payments (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL,
  payment_intent_id              uuid,
  method                         text NOT NULL CHECK (method IN ('mpesa', 'bank')),
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  source_msisdn_e164             text,
  source_account_enc             bytea,
  source_account_masked          text,
  mpesa_transaction_id           uuid UNIQUE,
  bank_transfer_id               uuid UNIQUE,
  confirmed_at                   timestamptz NOT NULL,
  ledger_transaction_id          uuid NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.payment_reversals (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  payment_id                     uuid NOT NULL,
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  reason                         text NOT NULL,
  provider_reference             text,
  reversed_at                    timestamptz NOT NULL,
  recorded_by                    uuid,
  ledger_transaction_id          uuid NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.fund_allocations (
  id                             bigint GENERATED ALWAYS AS IDENTITY NOT NULL,
  source_kind                    text NOT NULL CHECK (source_kind IN ('payment', 'deposit')),
  payment_id                     uuid,
  source_deposit_id              uuid,
  target_kind                    text NOT NULL CHECK (target_kind IN ('deposit', 'instalment', 'refund', 'forfeiture')),
  target_deposit_id              uuid,
  instalment_id                  uuid,
  refund_id                      uuid,
  forfeiture_id                  uuid,
  amount                         numeric(14,2) NOT NULL,
  reversal_of_id                 bigint,
  posting_key                    text NOT NULL UNIQUE,
  ledger_transaction_id          uuid NOT NULL,
  allocated_at                   timestamptz NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.ledger_transactions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  posting_key                    text NOT NULL UNIQUE,
  kind                           text NOT NULL CHECK (kind IN ('deposit_received', 'deposit_applied', 'refund_paid', 'sale_confirmed', 'commission', 'forfeiture', 'consignor_payout', 'payment_received', 'payment_reversed', 'reversal')),
  occurred_at                    timestamptz NOT NULL,
  source_type                    text NOT NULL,
  source_id                      uuid NOT NULL,
  description                    text,
  actor_type                     text NOT NULL CHECK (actor_type IN ('staff', 'system')),
  actor_id                       uuid,
  reverses_id                    uuid,
  posted_at                      timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.ledger_entries (
  id                             bigint GENERATED ALWAYS AS IDENTITY NOT NULL,
  transaction_id                 uuid NOT NULL,
  account_id                     uuid NOT NULL,
  debit                          numeric(14,2) NOT NULL CHECK (debit >= 0),
  credit                         numeric(14,2) NOT NULL CHECK (credit >= 0),
  currency                       char(3) NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.ledger_accounts (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  code                           text NOT NULL UNIQUE,
  name                           text NOT NULL,
  type                           text NOT NULL CHECK (type IN ('asset', 'liability', 'income', 'expense')),
  owner_type                     text NOT NULL CHECK (owner_type IN ('leakeys', 'bidder', 'consignor')),
  owner_id                       uuid,
  currency                       char(3) NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.mpesa_float_checks (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  auction_id                     uuid NOT NULL,
  checked_at                     timestamptz NOT NULL,
  forecast_refunds               numeric(14,2) NOT NULL CHECK (forecast_refunds >= 0),
  balance                        numeric(14,2) NOT NULL CHECK (balance >= 0),
  shortfall                      numeric(14,2) CHECK (shortfall >= 0),
  alert_sent_at                  timestamptz,
  acknowledged_by                uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

-- ======================================================================
-- Module: Consignor management
-- ======================================================================
CREATE TABLE lb.consignors (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  name                           text NOT NULL,
  type                           text NOT NULL CHECK (type IN ('bank', 'insurer', 'receiver', 'liquidator', 'company', 'government')),
  contact_name                   text,
  phone                          text,
  statement_email                citext,
  reference_format               text,
  status                         text NOT NULL CHECK (status IN ('active', 'deactivated')),
  deactivated_at                 timestamptz,
  deactivated_by                 uuid,
  deactivation_reason            text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.consignor_commission_terms (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  consignor_id                   uuid NOT NULL,
  rate_pct                       numeric(5,2) NOT NULL,
  effective_from                 date NOT NULL,
  effective_to                   date,
  agreement_document_id          uuid,
  status                         text NOT NULL CHECK (status IN ('pending', 'in_force', 'superseded', 'rejected')),
  approval_id                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.consignor_bank_accounts (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  consignor_id                   uuid NOT NULL,
  bank_name                      text NOT NULL,
  branch                         text,
  account_name                   text NOT NULL,
  account_number_enc             bytea NOT NULL,
  account_last4                  char(4) NOT NULL,
  letter_document_id             uuid,
  effective_from                 date,
  status                         text NOT NULL CHECK (status IN ('pending', 'in_force', 'superseded', 'rejected')),
  approval_id                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.consignor_statements (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  consignor_id                   uuid NOT NULL,
  auction_id                     uuid NOT NULL,
  version                        smallint NOT NULL,
  status                         text NOT NULL CHECK (status IN ('draft', 'checked', 'sent', 'superseded')),
  supersedes_id                  uuid,
  hammer_total                   numeric(14,2) NOT NULL CHECK (hammer_total >= 0),
  commission_total               numeric(14,2) NOT NULL CHECK (commission_total >= 0),
  deductions_total               numeric(14,2) NOT NULL CHECK (deductions_total >= 0),
  net_due                        numeric(14,2) NOT NULL CHECK (net_due >= 0),
  payable_now                    numeric(14,2) NOT NULL CHECK (payable_now >= 0),
  payable_later                  numeric(14,2) NOT NULL CHECK (payable_later >= 0),
  terms_id                       uuid,
  prepared_by                    uuid,
  prepared_at                    timestamptz,
  checked_by                     uuid,
  checked_at                     timestamptz,
  sent_by                        uuid,
  sent_at                        timestamptz,
  sent_to                        citext,
  sent_cc                        text,
  message                        text,
  pdf_document_id                uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.consignor_payouts (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  statement_id                   uuid NOT NULL,
  bank_account_id                uuid NOT NULL,
  amount                         numeric(14,2) NOT NULL CHECK (amount > 0),
  paid_at                        timestamptz NOT NULL,
  bank_reference                 text NOT NULL,
  recorded_by                    uuid,
  approval_id                    uuid,
  ledger_transaction_id          uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.statement_lines (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  statement_id                   uuid NOT NULL,
  lot_id                         uuid NOT NULL,
  sale_id                        uuid,
  outcome                        text NOT NULL CHECK (outcome IN ('sold', 'not_sold', 'withdrawn')),
  hammer                         numeric(14,2) CHECK (hammer >= 0),
  commission_rate                numeric(5,2),
  commission                     numeric(14,2) CHECK (commission >= 0),
  deductions                     numeric(14,2) CHECK (deductions >= 0),
  net                            numeric(14,2) CHECK (net >= 0),
  buyer_paid_in_full             boolean,
  note                           text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.statement_deductions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  line_id                        uuid NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('towing', 'storage', 'repair', 'other')),
  amount                         numeric(14,2) NOT NULL CHECK (amount >= 0),
  note                           text,
  evidence_document_id           uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

-- ======================================================================
-- Module: Yard operations
-- ======================================================================
CREATE TABLE lb.yards (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  code                           text NOT NULL UNIQUE,
  name                           text NOT NULL,
  address                        text,
  gate_pass_address              text,
  latitude                       numeric(9,6),
  longitude                      numeric(9,6),
  phone                          text,
  status                         text NOT NULL CHECK (status IN ('active', 'closed')),
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.yard_hours (
  yard_id                        uuid NOT NULL,
  weekday                        smallint NOT NULL,
  open                           boolean NOT NULL DEFAULT false,
  opens_at                       time,
  closes_at                      time,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (yard_id, weekday)
);

CREATE TABLE lb.yard_booking_rules (
  yard_id                        uuid NOT NULL,
  visit_minutes                  smallint NOT NULL,
  people_per_visit               smallint NOT NULL,
  video_minutes                  smallint NOT NULL,
  video_clerks                   smallint NOT NULL,
  cutoff_hours                   smallint NOT NULL,
  no_show_limit                  smallint NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (yard_id)
);

CREATE TABLE lb.yard_closures (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  yard_id                        uuid,
  date                           date NOT NULL,
  reason                         text NOT NULL,
  bookings_moved                 integer,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.viewing_bookings (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL,
  yard_id                        uuid NOT NULL,
  kind                           text NOT NULL CHECK (kind IN ('yard_visit', 'video_tour')),
  video_platform                 text CHECK (video_platform IN ('whatsapp', 'teams', 'meet')),
  starts_at                      timestamptz NOT NULL,
  ends_at                        timestamptz NOT NULL,
  status                         text NOT NULL CHECK (status IN ('booked', 'checked_in', 'attended', 'no_show', 'cancelled', 'moved')),
  channel                        text NOT NULL CHECK (channel IN ('web', 'phone_staff')),
  booked_by_staff_id             uuid,
  clerk_id                       uuid,
  moved_from_id                  uuid,
  cancelled_at                   timestamptz,
  cancel_reason                  text,
  reminder_sent_at               timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.viewing_booking_lots (
  booking_id                     uuid NOT NULL,
  listing_id                     uuid NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  PRIMARY KEY (booking_id, listing_id)
);

CREATE TABLE lb.gate_passes (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  sale_id                        uuid NOT NULL,
  code                           text NOT NULL UNIQUE,
  qr_token_hash                  text NOT NULL UNIQUE,
  collector_name                 text NOT NULL,
  collector_id_last4             char(4) NOT NULL,
  collector_id_hash              text NOT NULL,
  valid_from                     timestamptz NOT NULL,
  valid_until                    timestamptz NOT NULL,
  yard_id                        uuid NOT NULL,
  status                         text NOT NULL CHECK (status IN ('active', 'used', 'expired', 'revoked', 'replaced')),
  issued_at                      timestamptz NOT NULL,
  used_at                        timestamptz,
  used_by                        uuid,
  revoked_at                     timestamptz,
  revoked_by                     uuid,
  revoke_reason                  text,
  replaces_id                    uuid,
  reissue_approval_id            uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.gate_scans (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  gate_pass_id                   uuid,
  qr_payload_hash                text,
  yard_id                        uuid NOT NULL,
  scanned_by                     uuid,
  scanned_at                     timestamptz NOT NULL,
  device_id                      text,
  online                         boolean NOT NULL DEFAULT false,
  result                         text NOT NULL CHECK (result IN ('valid', 'already_used', 'expired', 'revoked', 'unknown', 'offline', 'checks_missing', 'id_mismatch', 'plate_mismatch')),
  plate_matched                  boolean,
  id_matched                     boolean,
  action                         text NOT NULL CHECK (action IN ('released', 'refused', 'none')),
  refuse_reason                  text,
  note                           text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

-- ======================================================================
-- Module: Configuration
-- ======================================================================
CREATE TABLE lb.settings_versions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  version_no                     integer NOT NULL UNIQUE,
  status                         text NOT NULL CHECK (status IN ('draft', 'pending', 'in_force', 'superseded', 'rejected')),
  effective_from                 date,
  lots_per_deposit               smallint NOT NULL,
  mpesa_limit                    numeric(14,2) NOT NULL CHECK (mpesa_limit >= 0),
  premium_rate                   numeric(5,2) NOT NULL,
  vat_rate                       numeric(5,2) NOT NULL,
  first_payment_pct              numeric(5,2) NOT NULL,
  first_payment_hours            smallint NOT NULL,
  balance_days                   smallint NOT NULL,
  reminder_offsets_h             integer[],
  bank_deposit_lead_days         smallint,
  bidder_retention_years         smallint,
  approval_id                    uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.deposit_tiers (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  settings_version_id            uuid NOT NULL,
  tier_no                        smallint NOT NULL,
  valuation_max                  numeric(14,2) CHECK (valuation_max >= 0),
  deposit_amount                 numeric(14,2) CHECK (deposit_amount >= 0),
  methods                        text[] NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.increment_bands (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  settings_version_id            uuid NOT NULL,
  from_amount                    numeric(14,2) NOT NULL CHECK (from_amount >= 0),
  to_amount                      numeric(14,2) CHECK (to_amount >= 0),
  increment                      numeric(14,2) NOT NULL CHECK (increment > 0),
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.terms_versions (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  version_no                     integer NOT NULL UNIQUE,
  status                         text NOT NULL CHECK (status IN ('draft', 'pending_legal', 'published', 'superseded')),
  body_md                        text NOT NULL,
  summary_for_bidders            text,
  effective_from                 date,
  must_accept_before_bid         boolean NOT NULL DEFAULT false,
  document_id                    uuid,
  approval_id                    uuid,
  published_at                   timestamptz,
  published_by                   uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.terms_acceptances (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  bidder_id                      uuid NOT NULL,
  terms_version_id               uuid NOT NULL,
  accepted_at                    timestamptz NOT NULL,
  ip                             inet,
  user_agent                     text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE lb.faqs (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  topic                          text NOT NULL,
  question                       text NOT NULL,
  answer                         text NOT NULL,
  sort_order                     smallint,
  status                         text NOT NULL CHECK (status IN ('draft', 'published', 'unpublished')),
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

-- ======================================================================
-- Module: Audit and messaging
-- ======================================================================
CREATE TABLE lb.approval_types (
  code                           text NOT NULL,
  required_approvals             smallint NOT NULL,
  approver_permission_id         smallint NOT NULL,
  max_age_hours                  smallint,
  description                    text,
  subject_table                  text,
  bound_columns                  text[],
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (code)
);

CREATE TABLE lb.approval_requests (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  type                           text NOT NULL,
  subject_type                   text NOT NULL,
  subject_id                     uuid NOT NULL,
  payload_before                 jsonb,
  payload_after                  jsonb,
  reason                         text NOT NULL,
  evidence_document_id           uuid,
  requested_by                   uuid NOT NULL,
  requested_at                   timestamptz NOT NULL,
  required_approvals             smallint NOT NULL,
  status                         text NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'withdrawn', 'expired')),
  decided_at                     timestamptz,
  expires_at                     timestamptz,
  consumed_at                    timestamptz,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

CREATE TABLE lb.approval_steps (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  request_id                     uuid NOT NULL,
  step_no                        smallint NOT NULL,
  approver_id                    uuid NOT NULL,
  decision                       text NOT NULL CHECK (decision IN ('approved', 'rejected')),
  note                           text,
  decided_at                     timestamptz NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE audit.audit_log (
  id                             bigint GENERATED ALWAYS AS IDENTITY NOT NULL,
  occurred_at                    timestamptz NOT NULL,
  actor_type                     text NOT NULL CHECK (actor_type IN ('staff', 'bidder', 'system', 'consignor')),
  actor_id                       uuid,
  actor_role                     text,
  on_behalf_of_bidder_id         uuid,
  action                         text NOT NULL,
  entity_type                    text NOT NULL,
  entity_id                      text NOT NULL,
  changed                        text[],
  before                         jsonb,
  after                          jsonb,
  reason                         text,
  approval_id                    uuid,
  request_id                     uuid,
  session_id                     uuid,
  ip                             inet,
  user_agent                     text,
  row_hash                       bytea NOT NULL,
  batch_id                       bigint,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE audit.audit_batches (
  id                             bigint GENERATED ALWAYS AS IDENTITY NOT NULL,
  sealed_at                      timestamptz NOT NULL,
  first_id                       bigint NOT NULL,
  last_id                        bigint NOT NULL,
  row_count                      integer NOT NULL DEFAULT 0,
  rows_digest                    bytea NOT NULL,
  prev_batch_hash                bytea NOT NULL,
  batch_hash                     bytea NOT NULL UNIQUE,
  exported_at                    timestamptz,
  worm_object_key                text,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE audit.outbox_events (
  id                             bigint GENERATED ALWAYS AS IDENTITY NOT NULL,
  aggregate_type                 text NOT NULL,
  aggregate_id                   text NOT NULL,
  event_type                     text NOT NULL,
  payload                        jsonb NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  published_at                   timestamptz,
  worm_object_key                text,
  attempts                       smallint NOT NULL DEFAULT 0,
  PRIMARY KEY (id)
);

CREATE TABLE lb.notification_templates (
  code                           text NOT NULL,
  channel                        text NOT NULL CHECK (channel IN ('sms', 'email', 'in_app')),
  subject                        text,
  body                           text NOT NULL,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (code)
);

CREATE TABLE lb.notifications (
  id                             uuid NOT NULL DEFAULT gen_random_uuid(),
  recipient_type                 text NOT NULL CHECK (recipient_type IN ('bidder', 'staff', 'consignor')),
  recipient_id                   uuid NOT NULL,
  channel                        text NOT NULL CHECK (channel IN ('sms', 'email', 'in_app')),
  template_code                  text NOT NULL,
  payload                        jsonb,
  to_address                     text NOT NULL,
  status                         text NOT NULL CHECK (status IN ('queued', 'sent', 'delivered', 'failed')),
  provider_message_id            text,
  attempts                       smallint NOT NULL DEFAULT 0,
  queued_at                      timestamptz NOT NULL,
  sent_at                        timestamptz,
  delivered_at                   timestamptz,
  error                          text,
  related_type                   text,
  related_id                     uuid,
  created_at                     timestamptz NOT NULL DEFAULT now(),
  created_by                     uuid,
  updated_at                     timestamptz NOT NULL DEFAULT now(),
  updated_by                     uuid,
  row_version                    integer NOT NULL DEFAULT 1,
  PRIMARY KEY (id)
);

-- Foreign keys. No cascades: nothing money or the audit trail depends on is deleted.
ALTER TABLE lb.staff_users ADD CONSTRAINT fk_staff_users_invited_by FOREIGN KEY (invited_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_users ADD CONSTRAINT fk_staff_users_deactivated_by FOREIGN KEY (deactivated_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_sessions ADD CONSTRAINT fk_staff_sessions_staff_id FOREIGN KEY (staff_id) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_sessions ADD CONSTRAINT fk_staff_sessions_revoked_by FOREIGN KEY (revoked_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_yards ADD CONSTRAINT fk_staff_yards_staff_id FOREIGN KEY (staff_id) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_yards ADD CONSTRAINT fk_staff_yards_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.staff_yards ADD CONSTRAINT fk_staff_yards_assigned_by FOREIGN KEY (assigned_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_roles ADD CONSTRAINT fk_staff_roles_staff_id FOREIGN KEY (staff_id) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_roles ADD CONSTRAINT fk_staff_roles_role_id FOREIGN KEY (role_id) REFERENCES lb.roles (id);
ALTER TABLE lb.staff_roles ADD CONSTRAINT fk_staff_roles_granted_by FOREIGN KEY (granted_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.staff_roles ADD CONSTRAINT fk_staff_roles_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.staff_roles ADD CONSTRAINT fk_staff_roles_revoked_by FOREIGN KEY (revoked_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.role_permissions ADD CONSTRAINT fk_role_permissions_role_id FOREIGN KEY (role_id) REFERENCES lb.roles (id);
ALTER TABLE lb.role_permissions ADD CONSTRAINT fk_role_permissions_permission_id FOREIGN KEY (permission_id) REFERENCES lb.permissions (id);
ALTER TABLE lb.role_permissions ADD CONSTRAINT fk_role_permissions_granted_by FOREIGN KEY (granted_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.bidders ADD CONSTRAINT fk_bidders_suspended_by FOREIGN KEY (suspended_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.bidder_companies ADD CONSTRAINT fk_bidder_companies_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.bidder_companies ADD CONSTRAINT fk_bidder_companies_incorporation_document_id FOREIGN KEY (incorporation_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.bidder_companies ADD CONSTRAINT fk_bidder_companies_verified_by FOREIGN KEY (verified_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.bidder_devices ADD CONSTRAINT fk_bidder_devices_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.otp_challenges ADD CONSTRAINT fk_otp_challenges_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.data_requests ADD CONSTRAINT fk_data_requests_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.data_requests ADD CONSTRAINT fk_data_requests_handled_by FOREIGN KEY (handled_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.data_requests ADD CONSTRAINT fk_data_requests_export_document_id FOREIGN KEY (export_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.models ADD CONSTRAINT fk_models_make_id FOREIGN KEY (make_id) REFERENCES lb.makes (id);
ALTER TABLE lb.vehicles ADD CONSTRAINT fk_vehicles_make_id FOREIGN KEY (make_id) REFERENCES lb.makes (id);
ALTER TABLE lb.vehicles ADD CONSTRAINT fk_vehicles_model_id FOREIGN KEY (model_id) REFERENCES lb.models (id);
ALTER TABLE lb.condition_items ADD CONSTRAINT fk_condition_items_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_vehicle_id FOREIGN KEY (vehicle_id) REFERENCES lb.vehicles (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_consignor_id FOREIGN KEY (consignor_id) REFERENCES lb.consignors (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_planned_auction_id FOREIGN KEY (planned_auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_deposit_tier_id FOREIGN KEY (deposit_tier_id) REFERENCES lb.deposit_tiers (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_import_row_id FOREIGN KEY (import_row_id) REFERENCES lb.import_rows (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_submitted_by FOREIGN KEY (submitted_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_reviewed_by FOREIGN KEY (reviewed_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_missing_shots_approval_id FOREIGN KEY (missing_shots_approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_published_by FOREIGN KEY (published_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_withdrawn_by FOREIGN KEY (withdrawn_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.listings ADD CONSTRAINT fk_listings_withdraw_document_id FOREIGN KEY (withdraw_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.listing_status_events ADD CONSTRAINT fk_listing_status_events_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.reserve_changes ADD CONSTRAINT fk_reserve_changes_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.reserve_changes ADD CONSTRAINT fk_reserve_changes_document_id FOREIGN KEY (document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.reserve_changes ADD CONSTRAINT fk_reserve_changes_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.media ADD CONSTRAINT fk_media_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.media ADD CONSTRAINT fk_media_shot_type_code FOREIGN KEY (shot_type_code) REFERENCES lb.shot_types (code);
ALTER TABLE lb.media ADD CONSTRAINT fk_media_damage_point_id FOREIGN KEY (damage_point_id) REFERENCES lb.damage_points (id);
ALTER TABLE lb.media ADD CONSTRAINT fk_media_captured_by FOREIGN KEY (captured_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.damage_points ADD CONSTRAINT fk_damage_points_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.documents ADD CONSTRAINT fk_documents_supersedes_id FOREIGN KEY (supersedes_id) REFERENCES lb.documents (id);
ALTER TABLE lb.import_batches ADD CONSTRAINT fk_import_batches_consignor_id FOREIGN KEY (consignor_id) REFERENCES lb.consignors (id);
ALTER TABLE lb.import_batches ADD CONSTRAINT fk_import_batches_file_document_id FOREIGN KEY (file_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.import_batches ADD CONSTRAINT fk_import_batches_planned_auction_id FOREIGN KEY (planned_auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.import_batches ADD CONSTRAINT fk_import_batches_imported_by FOREIGN KEY (imported_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.import_rows ADD CONSTRAINT fk_import_rows_batch_id FOREIGN KEY (batch_id) REFERENCES lb.import_batches (id);
ALTER TABLE lb.import_rows ADD CONSTRAINT fk_import_rows_duplicate_of_listing_id FOREIGN KEY (duplicate_of_listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.import_rows ADD CONSTRAINT fk_import_rows_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.watchlist_items ADD CONSTRAINT fk_watchlist_items_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.watchlist_items ADD CONSTRAINT fk_watchlist_items_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.auctions ADD CONSTRAINT fk_auctions_settings_version_id FOREIGN KEY (settings_version_id) REFERENCES lb.settings_versions (id);
ALTER TABLE lb.auctions ADD CONSTRAINT fk_auctions_published_by FOREIGN KEY (published_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.auctions ADD CONSTRAINT fk_auctions_cancelled_by FOREIGN KEY (cancelled_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.auction_yards ADD CONSTRAINT fk_auction_yards_auction_id FOREIGN KEY (auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.auction_yards ADD CONSTRAINT fk_auction_yards_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.auction_changes ADD CONSTRAINT fk_auction_changes_auction_id FOREIGN KEY (auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.auction_changes ADD CONSTRAINT fk_auction_changes_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.incidents ADD CONSTRAINT fk_incidents_auction_id FOREIGN KEY (auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.incidents ADD CONSTRAINT fk_incidents_declared_by FOREIGN KEY (declared_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.incidents ADD CONSTRAINT fk_incidents_resume_approval_id FOREIGN KEY (resume_approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.incident_lots ADD CONSTRAINT fk_incident_lots_incident_id FOREIGN KEY (incident_id) REFERENCES lb.incidents (id);
ALTER TABLE lb.incident_lots ADD CONSTRAINT fk_incident_lots_lot_id FOREIGN KEY (lot_id) REFERENCES lb.lots (id);
ALTER TABLE lb.incident_lots ADD CONSTRAINT fk_incident_lots_outcome_by FOREIGN KEY (outcome_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.lots ADD CONSTRAINT fk_lots_auction_id FOREIGN KEY (auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.lots ADD CONSTRAINT fk_lots_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.lots ADD CONSTRAINT fk_lots_high_bid_id FOREIGN KEY (high_bid_id) REFERENCES lb.bids (id);
ALTER TABLE lb.lots ADD CONSTRAINT fk_lots_high_bidder_id FOREIGN KEY (high_bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.lots ADD CONSTRAINT fk_lots_withdrawn_by FOREIGN KEY (withdrawn_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.reserve_decisions ADD CONSTRAINT fk_reserve_decisions_lot_id FOREIGN KEY (lot_id) REFERENCES lb.lots (id);
ALTER TABLE lb.reserve_decisions ADD CONSTRAINT fk_reserve_decisions_high_bid_id FOREIGN KEY (high_bid_id) REFERENCES lb.bids (id);
ALTER TABLE lb.reserve_decisions ADD CONSTRAINT fk_reserve_decisions_evidence_document_id FOREIGN KEY (evidence_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.reserve_decisions ADD CONSTRAINT fk_reserve_decisions_recorded_by FOREIGN KEY (recorded_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.reserve_decisions ADD CONSTRAINT fk_reserve_decisions_next_auction_id FOREIGN KEY (next_auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.bids ADD CONSTRAINT fk_bids_lot_id FOREIGN KEY (lot_id) REFERENCES lb.lots (id);
ALTER TABLE lb.bids ADD CONSTRAINT fk_bids_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.bids ADD CONSTRAINT fk_bids_device_id FOREIGN KEY (device_id) REFERENCES lb.bidder_devices (id);
ALTER TABLE lb.bids ADD CONSTRAINT fk_bids_deposit_id FOREIGN KEY (deposit_id) REFERENCES lb.deposits (id);
ALTER TABLE lb.sales ADD CONSTRAINT fk_sales_lot_id FOREIGN KEY (lot_id) REFERENCES lb.lots (id);
ALTER TABLE lb.sales ADD CONSTRAINT fk_sales_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.sales ADD CONSTRAINT fk_sales_winning_bid_id FOREIGN KEY (winning_bid_id) REFERENCES lb.bids (id);
ALTER TABLE lb.sales ADD CONSTRAINT fk_sales_settings_version_id FOREIGN KEY (settings_version_id) REFERENCES lb.settings_versions (id);
ALTER TABLE lb.sale_instalments ADD CONSTRAINT fk_sale_instalments_sale_id FOREIGN KEY (sale_id) REFERENCES lb.sales (id);
ALTER TABLE lb.deposits ADD CONSTRAINT fk_deposits_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.deposits ADD CONSTRAINT fk_deposits_auction_id FOREIGN KEY (auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.deposits ADD CONSTRAINT fk_deposits_tier_id FOREIGN KEY (tier_id) REFERENCES lb.deposit_tiers (id);
ALTER TABLE lb.deposits ADD CONSTRAINT fk_deposits_payment_intent_id FOREIGN KEY (payment_intent_id) REFERENCES lb.payment_intents (id);
ALTER TABLE lb.deposits ADD CONSTRAINT fk_deposits_carried_to_auction_id FOREIGN KEY (carried_to_auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.deposit_lot_holds ADD CONSTRAINT fk_deposit_lot_holds_deposit_id FOREIGN KEY (deposit_id) REFERENCES lb.deposits (id);
ALTER TABLE lb.deposit_lot_holds ADD CONSTRAINT fk_deposit_lot_holds_lot_id FOREIGN KEY (lot_id) REFERENCES lb.lots (id);
ALTER TABLE lb.forfeitures ADD CONSTRAINT fk_forfeitures_deposit_id FOREIGN KEY (deposit_id) REFERENCES lb.deposits (id);
ALTER TABLE lb.forfeitures ADD CONSTRAINT fk_forfeitures_sale_id FOREIGN KEY (sale_id) REFERENCES lb.sales (id);
ALTER TABLE lb.forfeitures ADD CONSTRAINT fk_forfeitures_requested_by FOREIGN KEY (requested_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.forfeitures ADD CONSTRAINT fk_forfeitures_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.refunds ADD CONSTRAINT fk_refunds_deposit_id FOREIGN KEY (deposit_id) REFERENCES lb.deposits (id);
ALTER TABLE lb.refunds ADD CONSTRAINT fk_refunds_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.refunds ADD CONSTRAINT fk_refunds_original_payment_id FOREIGN KEY (original_payment_id) REFERENCES lb.payments (id);
ALTER TABLE lb.refunds ADD CONSTRAINT fk_refunds_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.refund_attempts ADD CONSTRAINT fk_refund_attempts_refund_id FOREIGN KEY (refund_id) REFERENCES lb.refunds (id);
ALTER TABLE lb.payment_intents ADD CONSTRAINT fk_payment_intents_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.payment_intents ADD CONSTRAINT fk_payment_intents_deposit_id FOREIGN KEY (deposit_id) REFERENCES lb.deposits (id);
ALTER TABLE lb.payment_intents ADD CONSTRAINT fk_payment_intents_sale_id FOREIGN KEY (sale_id) REFERENCES lb.sales (id);
ALTER TABLE lb.mpesa_transactions ADD CONSTRAINT fk_mpesa_transactions_payment_intent_id FOREIGN KEY (payment_intent_id) REFERENCES lb.payment_intents (id);
ALTER TABLE lb.mpesa_transactions ADD CONSTRAINT fk_mpesa_transactions_refund_attempt_id FOREIGN KEY (refund_attempt_id) REFERENCES lb.refund_attempts (id);
ALTER TABLE lb.bank_transfers ADD CONSTRAINT fk_bank_transfers_payment_intent_id FOREIGN KEY (payment_intent_id) REFERENCES lb.payment_intents (id);
ALTER TABLE lb.bank_transfers ADD CONSTRAINT fk_bank_transfers_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.bank_transfers ADD CONSTRAINT fk_bank_transfers_slip_document_id FOREIGN KEY (slip_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.bank_transfers ADD CONSTRAINT fk_bank_transfers_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.bank_statement_lines ADD CONSTRAINT fk_bank_statement_lines_statement_file_id FOREIGN KEY (statement_file_id) REFERENCES lb.documents (id);
ALTER TABLE lb.bank_statement_lines ADD CONSTRAINT fk_bank_statement_lines_imported_by FOREIGN KEY (imported_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.reconciliation_matches ADD CONSTRAINT fk_reconciliation_matches_statement_line_id FOREIGN KEY (statement_line_id) REFERENCES lb.bank_statement_lines (id);
ALTER TABLE lb.reconciliation_matches ADD CONSTRAINT fk_reconciliation_matches_bank_transfer_id FOREIGN KEY (bank_transfer_id) REFERENCES lb.bank_transfers (id);
ALTER TABLE lb.reconciliation_matches ADD CONSTRAINT fk_reconciliation_matches_matched_by FOREIGN KEY (matched_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.reconciliation_matches ADD CONSTRAINT fk_reconciliation_matches_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.payments ADD CONSTRAINT fk_payments_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.payments ADD CONSTRAINT fk_payments_payment_intent_id FOREIGN KEY (payment_intent_id) REFERENCES lb.payment_intents (id);
ALTER TABLE lb.payments ADD CONSTRAINT fk_payments_mpesa_transaction_id FOREIGN KEY (mpesa_transaction_id) REFERENCES lb.mpesa_transactions (id);
ALTER TABLE lb.payments ADD CONSTRAINT fk_payments_bank_transfer_id FOREIGN KEY (bank_transfer_id) REFERENCES lb.bank_transfers (id);
ALTER TABLE lb.payments ADD CONSTRAINT fk_payments_ledger_transaction_id FOREIGN KEY (ledger_transaction_id) REFERENCES lb.ledger_transactions (id);
ALTER TABLE lb.payment_reversals ADD CONSTRAINT fk_payment_reversals_payment_id FOREIGN KEY (payment_id) REFERENCES lb.payments (id);
ALTER TABLE lb.payment_reversals ADD CONSTRAINT fk_payment_reversals_recorded_by FOREIGN KEY (recorded_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.payment_reversals ADD CONSTRAINT fk_payment_reversals_ledger_transaction_id FOREIGN KEY (ledger_transaction_id) REFERENCES lb.ledger_transactions (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_payment_id FOREIGN KEY (payment_id) REFERENCES lb.payments (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_source_deposit_id FOREIGN KEY (source_deposit_id) REFERENCES lb.deposits (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_target_deposit_id FOREIGN KEY (target_deposit_id) REFERENCES lb.deposits (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_instalment_id FOREIGN KEY (instalment_id) REFERENCES lb.sale_instalments (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_refund_id FOREIGN KEY (refund_id) REFERENCES lb.refunds (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_forfeiture_id FOREIGN KEY (forfeiture_id) REFERENCES lb.forfeitures (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_reversal_of_id FOREIGN KEY (reversal_of_id) REFERENCES lb.fund_allocations (id);
ALTER TABLE lb.fund_allocations ADD CONSTRAINT fk_fund_allocations_ledger_transaction_id FOREIGN KEY (ledger_transaction_id) REFERENCES lb.ledger_transactions (id);
ALTER TABLE lb.ledger_transactions ADD CONSTRAINT fk_ledger_transactions_reverses_id FOREIGN KEY (reverses_id) REFERENCES lb.ledger_transactions (id);
ALTER TABLE lb.ledger_entries ADD CONSTRAINT fk_ledger_entries_transaction_id FOREIGN KEY (transaction_id) REFERENCES lb.ledger_transactions (id);
ALTER TABLE lb.ledger_entries ADD CONSTRAINT fk_ledger_entries_account_id FOREIGN KEY (account_id) REFERENCES lb.ledger_accounts (id);
ALTER TABLE lb.mpesa_float_checks ADD CONSTRAINT fk_mpesa_float_checks_auction_id FOREIGN KEY (auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.mpesa_float_checks ADD CONSTRAINT fk_mpesa_float_checks_acknowledged_by FOREIGN KEY (acknowledged_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.consignors ADD CONSTRAINT fk_consignors_deactivated_by FOREIGN KEY (deactivated_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.consignor_commission_terms ADD CONSTRAINT fk_consignor_commission_terms_consignor_id FOREIGN KEY (consignor_id) REFERENCES lb.consignors (id);
ALTER TABLE lb.consignor_commission_terms ADD CONSTRAINT fk_consignor_commission_terms_agreement_document_id FOREIGN KEY (agreement_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.consignor_commission_terms ADD CONSTRAINT fk_consignor_commission_terms_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.consignor_bank_accounts ADD CONSTRAINT fk_consignor_bank_accounts_consignor_id FOREIGN KEY (consignor_id) REFERENCES lb.consignors (id);
ALTER TABLE lb.consignor_bank_accounts ADD CONSTRAINT fk_consignor_bank_accounts_letter_document_id FOREIGN KEY (letter_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.consignor_bank_accounts ADD CONSTRAINT fk_consignor_bank_accounts_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_consignor_id FOREIGN KEY (consignor_id) REFERENCES lb.consignors (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_auction_id FOREIGN KEY (auction_id) REFERENCES lb.auctions (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_supersedes_id FOREIGN KEY (supersedes_id) REFERENCES lb.consignor_statements (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_terms_id FOREIGN KEY (terms_id) REFERENCES lb.consignor_commission_terms (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_prepared_by FOREIGN KEY (prepared_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_checked_by FOREIGN KEY (checked_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_sent_by FOREIGN KEY (sent_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.consignor_statements ADD CONSTRAINT fk_consignor_statements_pdf_document_id FOREIGN KEY (pdf_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.consignor_payouts ADD CONSTRAINT fk_consignor_payouts_statement_id FOREIGN KEY (statement_id) REFERENCES lb.consignor_statements (id);
ALTER TABLE lb.consignor_payouts ADD CONSTRAINT fk_consignor_payouts_bank_account_id FOREIGN KEY (bank_account_id) REFERENCES lb.consignor_bank_accounts (id);
ALTER TABLE lb.consignor_payouts ADD CONSTRAINT fk_consignor_payouts_recorded_by FOREIGN KEY (recorded_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.consignor_payouts ADD CONSTRAINT fk_consignor_payouts_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.consignor_payouts ADD CONSTRAINT fk_consignor_payouts_ledger_transaction_id FOREIGN KEY (ledger_transaction_id) REFERENCES lb.ledger_transactions (id);
ALTER TABLE lb.statement_lines ADD CONSTRAINT fk_statement_lines_statement_id FOREIGN KEY (statement_id) REFERENCES lb.consignor_statements (id);
ALTER TABLE lb.statement_lines ADD CONSTRAINT fk_statement_lines_lot_id FOREIGN KEY (lot_id) REFERENCES lb.lots (id);
ALTER TABLE lb.statement_lines ADD CONSTRAINT fk_statement_lines_sale_id FOREIGN KEY (sale_id) REFERENCES lb.sales (id);
ALTER TABLE lb.statement_deductions ADD CONSTRAINT fk_statement_deductions_line_id FOREIGN KEY (line_id) REFERENCES lb.statement_lines (id);
ALTER TABLE lb.statement_deductions ADD CONSTRAINT fk_statement_deductions_evidence_document_id FOREIGN KEY (evidence_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.yard_hours ADD CONSTRAINT fk_yard_hours_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.yard_booking_rules ADD CONSTRAINT fk_yard_booking_rules_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.yard_closures ADD CONSTRAINT fk_yard_closures_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.viewing_bookings ADD CONSTRAINT fk_viewing_bookings_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.viewing_bookings ADD CONSTRAINT fk_viewing_bookings_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.viewing_bookings ADD CONSTRAINT fk_viewing_bookings_booked_by_staff_id FOREIGN KEY (booked_by_staff_id) REFERENCES lb.staff_users (id);
ALTER TABLE lb.viewing_bookings ADD CONSTRAINT fk_viewing_bookings_clerk_id FOREIGN KEY (clerk_id) REFERENCES lb.staff_users (id);
ALTER TABLE lb.viewing_bookings ADD CONSTRAINT fk_viewing_bookings_moved_from_id FOREIGN KEY (moved_from_id) REFERENCES lb.viewing_bookings (id);
ALTER TABLE lb.viewing_booking_lots ADD CONSTRAINT fk_viewing_booking_lots_booking_id FOREIGN KEY (booking_id) REFERENCES lb.viewing_bookings (id);
ALTER TABLE lb.viewing_booking_lots ADD CONSTRAINT fk_viewing_booking_lots_listing_id FOREIGN KEY (listing_id) REFERENCES lb.listings (id);
ALTER TABLE lb.gate_passes ADD CONSTRAINT fk_gate_passes_sale_id FOREIGN KEY (sale_id) REFERENCES lb.sales (id);
ALTER TABLE lb.gate_passes ADD CONSTRAINT fk_gate_passes_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.gate_passes ADD CONSTRAINT fk_gate_passes_used_by FOREIGN KEY (used_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.gate_passes ADD CONSTRAINT fk_gate_passes_revoked_by FOREIGN KEY (revoked_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.gate_passes ADD CONSTRAINT fk_gate_passes_replaces_id FOREIGN KEY (replaces_id) REFERENCES lb.gate_passes (id);
ALTER TABLE lb.gate_passes ADD CONSTRAINT fk_gate_passes_reissue_approval_id FOREIGN KEY (reissue_approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.gate_scans ADD CONSTRAINT fk_gate_scans_gate_pass_id FOREIGN KEY (gate_pass_id) REFERENCES lb.gate_passes (id);
ALTER TABLE lb.gate_scans ADD CONSTRAINT fk_gate_scans_yard_id FOREIGN KEY (yard_id) REFERENCES lb.yards (id);
ALTER TABLE lb.gate_scans ADD CONSTRAINT fk_gate_scans_scanned_by FOREIGN KEY (scanned_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.settings_versions ADD CONSTRAINT fk_settings_versions_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.deposit_tiers ADD CONSTRAINT fk_deposit_tiers_settings_version_id FOREIGN KEY (settings_version_id) REFERENCES lb.settings_versions (id);
ALTER TABLE lb.increment_bands ADD CONSTRAINT fk_increment_bands_settings_version_id FOREIGN KEY (settings_version_id) REFERENCES lb.settings_versions (id);
ALTER TABLE lb.terms_versions ADD CONSTRAINT fk_terms_versions_document_id FOREIGN KEY (document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.terms_versions ADD CONSTRAINT fk_terms_versions_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.terms_versions ADD CONSTRAINT fk_terms_versions_published_by FOREIGN KEY (published_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.terms_acceptances ADD CONSTRAINT fk_terms_acceptances_bidder_id FOREIGN KEY (bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE lb.terms_acceptances ADD CONSTRAINT fk_terms_acceptances_terms_version_id FOREIGN KEY (terms_version_id) REFERENCES lb.terms_versions (id);
ALTER TABLE lb.approval_types ADD CONSTRAINT fk_approval_types_approver_permission_id FOREIGN KEY (approver_permission_id) REFERENCES lb.permissions (id);
ALTER TABLE lb.approval_requests ADD CONSTRAINT fk_approval_requests_type FOREIGN KEY (type) REFERENCES lb.approval_types (code);
ALTER TABLE lb.approval_requests ADD CONSTRAINT fk_approval_requests_evidence_document_id FOREIGN KEY (evidence_document_id) REFERENCES lb.documents (id);
ALTER TABLE lb.approval_requests ADD CONSTRAINT fk_approval_requests_requested_by FOREIGN KEY (requested_by) REFERENCES lb.staff_users (id);
ALTER TABLE lb.approval_steps ADD CONSTRAINT fk_approval_steps_request_id FOREIGN KEY (request_id) REFERENCES lb.approval_requests (id);
ALTER TABLE lb.approval_steps ADD CONSTRAINT fk_approval_steps_approver_id FOREIGN KEY (approver_id) REFERENCES lb.staff_users (id);
ALTER TABLE audit.audit_log ADD CONSTRAINT fk_audit_log_on_behalf_of_bidder_id FOREIGN KEY (on_behalf_of_bidder_id) REFERENCES lb.bidders (id);
ALTER TABLE audit.audit_log ADD CONSTRAINT fk_audit_log_approval_id FOREIGN KEY (approval_id) REFERENCES lb.approval_requests (id);
ALTER TABLE audit.audit_log ADD CONSTRAINT fk_audit_log_batch_id FOREIGN KEY (batch_id) REFERENCES audit.audit_batches (id);
ALTER TABLE lb.notifications ADD CONSTRAINT fk_notifications_template_code FOREIGN KEY (template_code) REFERENCES lb.notification_templates (code);

-- ======================================================================
-- Keys and checks that span columns
-- ======================================================================
-- a model belongs to its make, and a vehicle cannot mix them
ALTER TABLE lb.models ADD UNIQUE (make_id, name), ADD UNIQUE (id, make_id);
ALTER TABLE lb.vehicles ADD CONSTRAINT fk_vehicles_model_make FOREIGN KEY (model_id, make_id) REFERENCES lb.models (id, make_id);
-- a lot's leading bid and a sale's winning bid must be a bid on that lot by that bidder
ALTER TABLE lb.bids ADD UNIQUE (id, lot_id, bidder_id), ADD UNIQUE (lot_id, seq_no);
ALTER TABLE lb.bids ADD CHECK ((status = 'accepted') = (seq_no IS NOT NULL)), ADD CHECK (status = 'accepted' OR reject_reason IS NOT NULL);
ALTER TABLE lb.lots ADD CONSTRAINT fk_lots_high_bid_of_lot FOREIGN KEY (high_bid_id, id, high_bidder_id) REFERENCES lb.bids (id, lot_id, bidder_id);
ALTER TABLE lb.lots ADD CHECK ((high_bid_id IS NULL) = (high_bidder_id IS NULL)), ADD UNIQUE (auction_id, lot_number), ADD UNIQUE (auction_id, sequence);
ALTER TABLE lb.sales ADD CONSTRAINT fk_sales_winning_bid_of_lot FOREIGN KEY (winning_bid_id, lot_id, bidder_id) REFERENCES lb.bids (id, lot_id, bidder_id);
-- one live listing per vehicle, one active lot per listing
CREATE UNIQUE INDEX one_live_listing_per_vehicle ON lb.listings (vehicle_id) WHERE status NOT IN ('sold', 'withdrawn') AND discarded_at IS NULL;
CREATE UNIQUE INDEX one_active_lot_per_listing ON lb.lots (listing_id) WHERE status IN ('scheduled', 'open', 'paused');
-- no overlapping commission terms in force, no overlapping increment bands
ALTER TABLE lb.consignor_commission_terms ADD CONSTRAINT no_overlapping_terms EXCLUDE USING gist (consignor_id WITH =, daterange(effective_from, coalesce(effective_to, 'infinity'::date), '[)') WITH &&) WHERE (status = 'in_force');
ALTER TABLE lb.increment_bands ADD CONSTRAINT no_overlapping_bands EXCLUDE USING gist (settings_version_id WITH =, numrange(from_amount, to_amount, '[)') WITH &&);
ALTER TABLE lb.increment_bands ADD CHECK (to_amount IS NULL OR to_amount > from_amount);
ALTER TABLE lb.listings ADD CHECK (price_guide_min IS NULL OR price_guide_max IS NULL OR price_guide_min < price_guide_max);
ALTER TABLE lb.consignor_commission_terms ADD CHECK (effective_to IS NULL OR effective_to > effective_from), ADD CHECK (rate_pct >= 0 AND rate_pct < 100);
ALTER TABLE lb.ledger_entries ADD CHECK ((debit = 0) <> (credit = 0));
ALTER TABLE lb.fund_allocations ADD CHECK ((amount > 0) = (reversal_of_id IS NULL));
ALTER TABLE lb.fund_allocations ADD CHECK ((source_kind = 'payment') = (payment_id IS NOT NULL) AND (source_kind = 'deposit') = (source_deposit_id IS NOT NULL));
ALTER TABLE lb.fund_allocations ADD CHECK (num_nonnulls(target_deposit_id, instalment_id, refund_id, forfeiture_id) = 1 AND (target_kind = 'deposit') = (target_deposit_id IS NOT NULL) AND (target_kind = 'instalment') = (instalment_id IS NOT NULL) AND (target_kind = 'refund') = (refund_id IS NOT NULL) AND (target_kind = 'forfeiture') = (forfeiture_id IS NOT NULL));
ALTER TABLE lb.otp_challenges ADD CHECK (attempts BETWEEN 0 AND 5);
ALTER TABLE lb.approval_types ADD CHECK (required_approvals BETWEEN 1 AND 3);
ALTER TABLE lb.damage_points ADD UNIQUE (listing_id, number);
ALTER TABLE lb.import_rows ADD UNIQUE (batch_id, row_number);
ALTER TABLE lb.bidder_devices ADD UNIQUE (bidder_id, device_hash);
ALTER TABLE lb.terms_acceptances ADD UNIQUE (bidder_id, terms_version_id);
ALTER TABLE lb.consignor_statements ADD UNIQUE (consignor_id, auction_id, version);
ALTER TABLE lb.deposit_tiers ADD UNIQUE (settings_version_id, tier_no);
ALTER TABLE lb.approval_steps ADD UNIQUE (request_id, approver_id), ADD UNIQUE (request_id, step_no);
ALTER TABLE lb.sale_instalments ADD UNIQUE (sale_id, kind);
ALTER TABLE lb.refund_attempts ADD UNIQUE (refund_id, attempt_no);
CREATE UNIQUE INDEX one_live_gate_pass ON lb.gate_passes (sale_id) WHERE status = 'active';
CREATE UNIQUE INDEX one_live_hold ON lb.deposit_lot_holds (deposit_id, lot_id) WHERE released_at IS NULL;
CREATE UNIQUE INDEX one_leader_hold_per_lot ON lb.deposit_lot_holds (lot_id) WHERE released_at IS NULL AND state = 'leading';
CREATE UNIQUE INDEX one_pending_reserve_change ON lb.reserve_changes (listing_id) WHERE status = 'pending';
CREATE UNIQUE INDEX one_settings_in_force ON lb.settings_versions ((true)) WHERE status = 'in_force';
CREATE UNIQUE INDEX one_open_refund_per_deposit ON lb.refunds (deposit_id) WHERE status IN ('initiated', 'sent', 'exception');
CREATE UNIQUE INDEX one_booking_per_bidder_slot ON lb.viewing_bookings (bidder_id, starts_at) WHERE status IN ('booked', 'checked_in');
CREATE INDEX ON lb.viewing_bookings (yard_id, kind, starts_at) WHERE status IN ('booked', 'checked_in');
CREATE UNIQUE INDEX one_live_payout_per_refund ON lb.refund_attempts (refund_id) WHERE kind = 'b2c_send' AND result IN ('pending', 'unknown', 'success');

-- ======================================================================
-- Indexes for the main access paths (check against real queries with EXPLAIN ANALYZE)
-- ======================================================================
CREATE INDEX ON lb.listings (status, yard_id);
CREATE INDEX ON lb.listings (vehicle_id);
CREATE INDEX ON lb.vehicles (make_id, model_id, year_of_manufacture);
CREATE INDEX ON lb.lots (auction_id, status, current_close_at);
CREATE INDEX ON lb.deposits (bidder_id, auction_id, status);
CREATE INDEX ON lb.deposit_lot_holds (lot_id, state);
CREATE INDEX ON lb.sales (bidder_id, status);
CREATE INDEX ON lb.sale_instalments (status, due_at);
CREATE INDEX ON lb.refunds (status, due_by);
CREATE INDEX ON lb.payment_intents (status, expires_at);
CREATE INDEX ON lb.approval_requests (status, requested_at);
CREATE INDEX ON lb.viewing_bookings (yard_id, starts_at, status);
CREATE INDEX ON lb.bids (bidder_id, server_received_at);
CREATE INDEX ON lb.documents (owner_type, owner_id);
CREATE INDEX ON lb.notifications (status, queued_at);
CREATE INDEX ON lb.ledger_entries (account_id);
CREATE INDEX unpublished_outbox ON audit.outbox_events (id) WHERE published_at IS NULL;
CREATE INDEX unsealed_audit ON audit.audit_log (id) WHERE batch_id IS NULL;
CREATE INDEX ON audit.audit_log (entity_type, entity_id, occurred_at);
CREATE INDEX ON audit.audit_log (actor_id, occurred_at);
CREATE INDEX ON lb.bank_transfers (payment_intent_id);
CREATE INDEX ON lb.bank_transfers (bidder_id);
CREATE INDEX ON lb.bank_transfers (slip_document_id);
CREATE INDEX ON lb.bank_transfers (approval_id);
CREATE INDEX ON lb.bids (device_id);
CREATE INDEX ON lb.bids (deposit_id);
CREATE INDEX ON lb.deposits (auction_id);
CREATE INDEX ON lb.deposits (tier_id);
CREATE INDEX ON lb.deposits (payment_intent_id);
CREATE INDEX ON lb.deposits (carried_to_auction_id);
CREATE INDEX ON lb.documents (supersedes_id);
CREATE INDEX ON lb.fund_allocations (payment_id);
CREATE INDEX ON lb.fund_allocations (source_deposit_id);
CREATE INDEX ON lb.fund_allocations (target_deposit_id);
CREATE INDEX ON lb.fund_allocations (instalment_id);
CREATE INDEX ON lb.fund_allocations (refund_id);
CREATE INDEX ON lb.fund_allocations (forfeiture_id);
CREATE INDEX ON lb.fund_allocations (reversal_of_id);
CREATE INDEX ON lb.fund_allocations (ledger_transaction_id);
CREATE INDEX ON lb.gate_scans (gate_pass_id);
CREATE INDEX ON lb.gate_scans (yard_id);
CREATE INDEX ON lb.import_rows (duplicate_of_listing_id);
CREATE INDEX ON lb.import_rows (listing_id);
CREATE INDEX ON lb.ledger_entries (transaction_id);
CREATE INDEX ON lb.listing_status_events (listing_id);
CREATE INDEX ON lb.listings (consignor_id);
CREATE INDEX ON lb.listings (yard_id);
CREATE INDEX ON lb.listings (planned_auction_id);
CREATE INDEX ON lb.listings (deposit_tier_id);
CREATE INDEX ON lb.listings (import_row_id);
CREATE INDEX ON lb.listings (missing_shots_approval_id);
CREATE INDEX ON lb.listings (withdraw_document_id);
CREATE INDEX ON lb.lots (listing_id);
CREATE INDEX ON lb.lots (high_bid_id);
CREATE INDEX ON lb.lots (high_bidder_id);
CREATE INDEX ON lb.media (listing_id);
CREATE INDEX ON lb.media (shot_type_code);
CREATE INDEX ON lb.media (damage_point_id);
CREATE INDEX ON lb.mpesa_transactions (payment_intent_id);
CREATE INDEX ON lb.mpesa_transactions (refund_attempt_id);
CREATE INDEX ON lb.notifications (template_code);
CREATE INDEX ON lb.payment_intents (bidder_id);
CREATE INDEX ON lb.payment_intents (deposit_id);
CREATE INDEX ON lb.payment_intents (sale_id);
CREATE INDEX ON lb.payments (bidder_id);
CREATE INDEX ON lb.payments (payment_intent_id);
CREATE INDEX ON lb.payments (ledger_transaction_id);
CREATE INDEX ON lb.refunds (bidder_id);
CREATE INDEX ON lb.refunds (original_payment_id);
CREATE INDEX ON lb.refunds (approval_id);
CREATE INDEX ON lb.sales (winning_bid_id);
CREATE INDEX ON lb.sales (settings_version_id);
CREATE INDEX ON lb.statement_lines (statement_id);
CREATE INDEX ON lb.statement_lines (lot_id);
CREATE INDEX ON lb.statement_lines (sale_id);
CREATE INDEX ON lb.terms_acceptances (terms_version_id);
CREATE INDEX ON lb.viewing_bookings (bidder_id);
CREATE INDEX ON lb.viewing_bookings (moved_from_id);

-- ======================================================================
-- Audit trail triggers (functions are in the rules section below)
-- ======================================================================
-- ======================================================================
-- Rules part 1: audit trail and business functions
-- Every SECURITY DEFINER function pins its search_path (pg_catalog first, public last).
-- ======================================================================

-- ---------------------------------------------------------------- audit: stamps and guards
CREATE OR REPLACE FUNCTION audit.actor() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.actor_id', true), '')::uuid $$;

CREATE OR REPLACE FUNCTION audit.stamp_insert() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.created_at := now();
  NEW.created_by := coalesce(NEW.created_by, audit.actor());
  NEW.updated_at := NEW.created_at;
  NEW.updated_by := NEW.created_by;
  NEW.row_version := 1;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION audit.stamp_created() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.created_at := now();
  NEW.created_by := coalesce(NEW.created_by, audit.actor());
  RETURN NEW;
END $$;

-- Saving from an old copy: the app updates ... WHERE id = $1 AND row_version = $2. Zero rows means someone else saved first.
CREATE OR REPLACE FUNCTION audit.touch() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.created_at := OLD.created_at;
  NEW.created_by := OLD.created_by;
  NEW.updated_at := now();
  NEW.updated_by := coalesce(audit.actor(), NEW.updated_by);
  NEW.row_version := OLD.row_version + 1;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION audit.forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only: % refused', TG_TABLE_NAME, TG_OP USING ERRCODE = 'P0001'; END $$;

CREATE OR REPLACE FUNCTION audit.forbid_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% rows are never deleted: set the status, *_at, *_by and reason instead', TG_TABLE_NAME USING ERRCODE = 'P0001'; END $$;

-- Append-only rows where some columns may be filled in later. Arguments: columns that may be set once; '~name' may change freely.
CREATE OR REPLACE FUNCTION audit.guard_update() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o jsonb := to_jsonb(OLD); n jsonb := to_jsonb(NEW); a text; free text[] := '{}'; once text[] := '{}';
BEGIN
  FOREACH a IN ARRAY TG_ARGV LOOP
    IF left(a, 1) = '~' THEN free := free || substr(a, 2); ELSE once := once || a; END IF;
  END LOOP;
  IF (n - (free || once)) IS DISTINCT FROM (o - (free || once)) THEN
    RAISE EXCEPTION '% is append-only: only % can be filled in', TG_TABLE_NAME, array_to_string(free || once, ', ') USING ERRCODE = 'P0001';
  END IF;
  FOREACH a IN ARRAY once LOOP
    IF jsonb_typeof(o -> a) <> 'null' AND (n -> a) IS DISTINCT FROM (o -> a) THEN
      RAISE EXCEPTION '%.% is already set', TG_TABLE_NAME, a USING ERRCODE = 'P0001';
    END IF;
  END LOOP;
  RETURN NEW;
END $$;

-- ---------------------------------------------------------------- audit: redaction (no secrets or personal data in the permanent log)
CREATE TABLE IF NOT EXISTS audit.redacted_columns (table_name text NOT NULL DEFAULT '*', column_name text NOT NULL, PRIMARY KEY (table_name, column_name));
INSERT INTO audit.redacted_columns (table_name, column_name) VALUES
  ('*', 'raw'), ('*', 'payload'), ('*', 'ip'), ('*', 'user_agent'), ('*', 'mobile_e164'), ('*', 'msisdn_e164'), ('*', 'source_msisdn_e164'),
  ('*', 'email'), ('*', 'id_last4'), ('*', 'collector_name'), ('*', 'collector_id_last4'), ('*', 'payer_name'), ('*', 'payer_account_masked'),
  ('*', 'source_account_masked'), ('*', 'destination_masked'), ('*', 'to_address'), ('*', 'statement_email'), ('*', 'phone'),
  ('bidders', 'full_name'), ('bidder_companies', 'company_name'), ('bidder_companies', 'kra_pin'), ('data_requests', 'details'), ('sales', 'collector_name')
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION audit.redact(tbl text, j jsonb) RETURNS jsonb LANGUAGE plpgsql STABLE SET search_path = pg_catalog, audit, public AS $$
DECLARE k text; v jsonb; out jsonb := '{}';
BEGIN
  IF j IS NULL OR jsonb_typeof(j) <> 'object' THEN RETURN j; END IF;
  FOR k, v IN SELECT key, value FROM jsonb_each(j) LOOP
    IF jsonb_typeof(v) <> 'null' AND (k LIKE '%\_enc' OR k LIKE '%\_hash' OR k LIKE '%secret%'
        OR EXISTS (SELECT 1 FROM audit.redacted_columns r WHERE r.column_name = k AND r.table_name IN ('*', tbl))) THEN
      v := to_jsonb('[redacted]'::text);
    ELSIF jsonb_typeof(v) = 'object' THEN
      v := audit.redact('*', v);          -- values inside JSON (an approval's bound values, say) follow the same rules
    END IF;
    out := out || jsonb_build_object(k, v);
  END LOOP;
  RETURN out;
END $$;

-- ---------------------------------------------------------------- audit: capture, row hash, sealing, verification
-- Trigger arguments are the table's primary-key columns, so two-column keys get a real id (e.g. 'role_id/permission_id' values).
CREATE OR REPLACE FUNCTION audit.capture() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, audit, lb, public AS $$
DECLARE o jsonb; n jsonb; eid text := ''; ch text[]; i int;
BEGIN
  IF TG_OP <> 'INSERT' THEN o := to_jsonb(OLD); END IF;
  IF TG_OP <> 'DELETE' THEN n := to_jsonb(NEW); END IF;
  FOR i IN 0 .. TG_NARGS - 1 LOOP
    eid := eid || CASE WHEN i > 0 THEN '/' ELSE '' END || coalesce(coalesce(n, o) ->> TG_ARGV[i], '');
  END LOOP;
  IF TG_OP = 'UPDATE' THEN
    SELECT coalesce(array_agg(k ORDER BY k), '{}') INTO ch FROM jsonb_object_keys(n) k
     WHERE (n -> k) IS DISTINCT FROM (o -> k) AND k NOT IN ('updated_at', 'updated_by', 'row_version');
    IF cardinality(ch) = 0 THEN RETURN NULL; END IF;
    -- keep only what changed
    o := (SELECT jsonb_object_agg(k, o -> k) FROM unnest(ch) k);
    n := (SELECT jsonb_object_agg(k, n -> k) FROM unnest(ch) k);
  END IF;
  INSERT INTO audit.audit_log (occurred_at, actor_type, actor_id, actor_role, action, entity_type, entity_id, changed, before, after, reason, approval_id, request_id, ip)
  VALUES (clock_timestamp(), coalesce(nullif(current_setting('app.actor_type', true), ''), 'system'), audit.actor(),
          nullif(current_setting('app.actor_role', true), ''), TG_TABLE_NAME || '.' || lower(TG_OP), TG_TABLE_NAME, eid, ch,
          audit.redact(TG_TABLE_NAME, o), audit.redact(TG_TABLE_NAME, n), nullif(current_setting('app.reason', true), ''),
          nullif(current_setting('app.approval_id', true), '')::uuid, nullif(current_setting('app.request_id', true), '')::uuid,
          nullif(current_setting('app.ip', true), '')::inet);
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION audit.row_hash(r audit.audit_log) RETURNS bytea LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, public AS $$
  SELECT public.digest(convert_to(concat_ws('|', r.id, to_char(r.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'), r.actor_type, r.actor_id, r.actor_role,
         r.on_behalf_of_bidder_id, r.action, r.entity_type, r.entity_id, r.changed::text, r.before::text, r.after::text, r.reason, r.approval_id, r.request_id,
         r.session_id, r.ip, r.user_agent), 'UTF8'), 'sha256')
$$;

-- Each entry hashes itself on insert: no lock, so bids on different lots and finance work never wait for each other.
CREATE OR REPLACE FUNCTION audit.hash_row() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.batch_id := NULL;
  NEW.row_hash := audit.row_hash(NEW);
  RETURN NEW;
END $$;

-- One sealer (a scheduled job) chains committed entries into batches. Ordering is defined as: batch id, then entry id within the batch.
-- An entry committed late by a long transaction simply joins the next batch.
CREATE OR REPLACE FUNCTION audit.seal_batch(p_max integer DEFAULT 10000, p_settle interval DEFAULT '2 seconds')
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, audit, public AS $$
DECLARE ids bigint[]; digest_rows bytea; prev bytea; b bigint;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext('audit.seal_batch'));   -- only sealers contend for this
  SELECT array_agg(id ORDER BY id) INTO ids FROM (
    SELECT id FROM audit.audit_log WHERE batch_id IS NULL AND occurred_at < clock_timestamp() - p_settle ORDER BY id LIMIT p_max) x;
  IF ids IS NULL THEN RETURN NULL; END IF;
  SELECT public.digest(string_agg(encode(row_hash, 'hex'), '' ORDER BY id), 'sha256') INTO digest_rows FROM audit.audit_log WHERE id = ANY (ids);
  SELECT batch_hash INTO prev FROM audit.audit_batches ORDER BY id DESC LIMIT 1;
  prev := coalesce(prev, '\x00'::bytea);
  INSERT INTO audit.audit_batches (sealed_at, first_id, last_id, row_count, rows_digest, prev_batch_hash, batch_hash)
  VALUES (clock_timestamp(), ids[1], ids[cardinality(ids)], cardinality(ids), digest_rows, prev,
          public.digest(prev || digest_rows || convert_to(ids[1]::text || '-' || ids[cardinality(ids)]::text || '-' || cardinality(ids)::text, 'UTF8'), 'sha256'))
  RETURNING id INTO b;
  UPDATE audit.audit_log SET batch_id = b WHERE id = ANY (ids);
  INSERT INTO audit.outbox_events (aggregate_type, aggregate_id, event_type, payload, created_at, attempts)
  VALUES ('audit_batch', b::text, 'audit.batch_sealed', jsonb_build_object('batch_id', b, 'rows', cardinality(ids)), clock_timestamp(), 0);
  RETURN b;
END $$;

-- Recomputes every entry's hash and every batch's digest and chain; returns what does not match.
CREATE OR REPLACE FUNCTION audit.verify() RETURNS TABLE (problem text, ref bigint) LANGUAGE sql STABLE SET search_path = pg_catalog, audit, public AS $$
  SELECT 'entry changed', l.id FROM audit.audit_log l WHERE l.row_hash <> audit.row_hash(l)
  UNION ALL
  SELECT 'batch contents changed', b.id FROM audit.audit_batches b
   WHERE b.rows_digest <> (SELECT public.digest(string_agg(encode(l.row_hash, 'hex'), '' ORDER BY l.id), 'sha256') FROM audit.audit_log l WHERE l.batch_id = b.id)
  UNION ALL
  SELECT 'batch chain broken', b.id FROM (
    SELECT id, prev_batch_hash, lag(batch_hash) OVER (ORDER BY id) AS expected FROM audit.audit_batches) b
   WHERE b.expected IS NOT NULL AND b.prev_batch_hash <> b.expected
  ORDER BY 2
$$;

CREATE OR REPLACE FUNCTION audit.to_outbox() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, audit, lb, public AS $$
DECLARE n jsonb := to_jsonb(NEW); o jsonb;
BEGIN
  IF TG_OP = 'UPDATE' THEN
    o := to_jsonb(OLD);
    IF (n -> 'status') IS NOT DISTINCT FROM (o -> 'status') THEN RETURN NULL; END IF;
  END IF;
  INSERT INTO audit.outbox_events (aggregate_type, aggregate_id, event_type, payload, created_at, attempts)
  VALUES (TG_TABLE_NAME, n ->> 'id', TG_TABLE_NAME || '.' || coalesce(n ->> 'status', lower(TG_OP)),
          jsonb_build_object('id', n -> 'id', 'status', n -> 'status', 'previous_status', o -> 'status'), clock_timestamp(), 0);
  RETURN NULL;
END $$;

-- ---------------------------------------------------------------- ledger: one balanced, sealed journal per posting key
CREATE OR REPLACE FUNCTION lb.post_journal(p_key text, p_kind text, p_source_type text, p_source_id uuid, p_entries jsonb, p_description text DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE v uuid; d numeric; c numeric; n int; missing text;
BEGIN
  SELECT id INTO v FROM lb.ledger_transactions WHERE posting_key = p_key;
  IF FOUND THEN RETURN v; END IF;                                  -- already posted: never twice
  SELECT coalesce(sum(debit), 0), coalesce(sum(credit), 0), count(*) INTO d, c, n
    FROM jsonb_to_recordset(p_entries) AS e(account text, debit numeric, credit numeric);
  IF n < 2 OR d <> c OR d <= 0 THEN
    RAISE EXCEPTION 'journal % does not balance (debits %, credits %)', p_key, d, c USING ERRCODE = 'P0001';
  END IF;
  SELECT string_agg(e.account, ', ') INTO missing FROM jsonb_to_recordset(p_entries) AS e(account text)
   WHERE NOT EXISTS (SELECT 1 FROM lb.ledger_accounts a WHERE a.code = e.account);
  IF missing IS NOT NULL THEN RAISE EXCEPTION 'unknown ledger account %', missing; END IF;
  INSERT INTO lb.ledger_transactions (posting_key, kind, occurred_at, source_type, source_id, description, actor_type, actor_id)
  VALUES (p_key, p_kind, clock_timestamp(), p_source_type, p_source_id, p_description,
          CASE WHEN audit.actor() IS NULL THEN 'system' ELSE 'staff' END, audit.actor())
  ON CONFLICT (posting_key) DO NOTHING RETURNING id INTO v;
  IF v IS NULL THEN                                                -- a concurrent call posted it first
    SELECT id INTO v FROM lb.ledger_transactions WHERE posting_key = p_key;
    RETURN v;
  END IF;
  INSERT INTO lb.ledger_entries (transaction_id, account_id, debit, credit, currency)
  SELECT v, a.id, coalesce(e.debit, 0), coalesce(e.credit, 0), 'KES'
    FROM jsonb_to_recordset(p_entries) AS e(account text, debit numeric, credit numeric) JOIN lb.ledger_accounts a ON a.code = e.account;
  UPDATE lb.ledger_transactions SET posted_at = clock_timestamp() WHERE id = v;   -- sealed: no more entries
  RETURN v;
END $$;

CREATE OR REPLACE FUNCTION lb.journal_open() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT posted_at FROM lb.ledger_transactions WHERE id = NEW.transaction_id) IS NOT NULL THEN
    RAISE EXCEPTION 'journal % is already posted: entries cannot be added', NEW.transaction_id USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION lb.ledger_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT sum(debit) - sum(credit) FROM lb.ledger_entries WHERE transaction_id = NEW.transaction_id) <> 0 THEN
    RAISE EXCEPTION 'ledger transaction % does not balance', NEW.transaction_id USING ERRCODE = 'P0001';
  END IF;
  RETURN NULL;
END $$;

-- ---------------------------------------------------------------- money: balances derived from fund_allocations
CREATE OR REPLACE FUNCTION lb.payment_available(p uuid) RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
  SELECT pay.amount
       - coalesce((SELECT sum(amount) FROM lb.payment_reversals WHERE payment_id = p), 0)
       - coalesce((SELECT sum(amount) FROM lb.fund_allocations WHERE payment_id = p), 0)
  FROM lb.payments pay WHERE pay.id = p
$$;
CREATE OR REPLACE FUNCTION lb.deposit_funded(d uuid) RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS
$$ SELECT coalesce(sum(amount), 0) FROM lb.fund_allocations WHERE target_deposit_id = d $$;
CREATE OR REPLACE FUNCTION lb.deposit_available(d uuid) RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS
$$ SELECT lb.deposit_funded(d) - coalesce((SELECT sum(amount) FROM lb.fund_allocations WHERE source_deposit_id = d), 0) $$;
CREATE OR REPLACE FUNCTION lb.instalment_paid(i uuid) RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS
$$ SELECT coalesce(sum(amount), 0) FROM lb.fund_allocations WHERE instalment_id = i $$;
CREATE OR REPLACE FUNCTION lb.sale_outstanding(s uuid) RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS
$$ SELECT coalesce(sum(i.amount_due - lb.instalment_paid(i.id)), 0) FROM lb.sale_instalments i WHERE i.sale_id = s AND i.status <> 'cancelled' $$;

CREATE OR REPLACE VIEW lb.deposit_balances AS
  SELECT d.id AS deposit_id, d.bidder_id, d.auction_id, d.amount, lb.deposit_funded(d.id) AS funded, lb.deposit_available(d.id) AS available,
         (SELECT count(*) FROM lb.deposit_lot_holds h WHERE h.deposit_id = d.id AND h.released_at IS NULL) AS lots_held, d.lots_covered
  FROM lb.deposits d;

-- Every allocation: lock its source, check what the source still holds and what the target can take.
CREATE OR REPLACE FUNCTION lb.check_allocation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE avail numeric; cap numeric; o lb.fund_allocations;
BEGIN
  IF NEW.reversal_of_id IS NOT NULL THEN
    SELECT * INTO o FROM lb.fund_allocations WHERE id = NEW.reversal_of_id FOR UPDATE;
    IF NEW.amount <> -o.amount OR NEW.source_kind <> o.source_kind OR NEW.target_kind <> o.target_kind
       OR NEW.payment_id IS DISTINCT FROM o.payment_id OR NEW.source_deposit_id IS DISTINCT FROM o.source_deposit_id
       OR NEW.target_deposit_id IS DISTINCT FROM o.target_deposit_id OR NEW.instalment_id IS DISTINCT FROM o.instalment_id
       OR NEW.refund_id IS DISTINCT FROM o.refund_id OR NEW.forfeiture_id IS DISTINCT FROM o.forfeiture_id THEN
      RAISE EXCEPTION 'a reversal must mirror allocation % exactly', o.id USING ERRCODE = 'P0001';
    END IF;
    IF EXISTS (SELECT 1 FROM lb.fund_allocations WHERE reversal_of_id = o.id) THEN
      RAISE EXCEPTION 'allocation % is already reversed', o.id USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.source_kind = 'payment' THEN
    PERFORM 1 FROM lb.payments WHERE id = NEW.payment_id FOR UPDATE;
    avail := lb.payment_available(NEW.payment_id);
  ELSE
    PERFORM 1 FROM lb.deposits WHERE id = NEW.source_deposit_id FOR UPDATE;
    avail := lb.deposit_available(NEW.source_deposit_id);
  END IF;
  IF NEW.amount > coalesce(avail, 0) THEN
    RAISE EXCEPTION 'allocation of % is more than the % its source still holds', NEW.amount, coalesce(avail, 0) USING ERRCODE = 'P0001';
  END IF;
  CASE NEW.target_kind
    WHEN 'instalment' THEN
      SELECT amount_due - lb.instalment_paid(id) INTO cap FROM lb.sale_instalments WHERE id = NEW.instalment_id FOR UPDATE;
    WHEN 'refund' THEN
      SELECT amount - coalesce((SELECT sum(amount) FROM lb.fund_allocations WHERE refund_id = NEW.refund_id), 0) INTO cap FROM lb.refunds WHERE id = NEW.refund_id FOR UPDATE;
    WHEN 'deposit' THEN
      SELECT amount - lb.deposit_funded(id) INTO cap FROM lb.deposits WHERE id = NEW.target_deposit_id FOR UPDATE;
    WHEN 'forfeiture' THEN
      SELECT amount - coalesce((SELECT sum(amount) FROM lb.fund_allocations WHERE forfeiture_id = NEW.forfeiture_id), 0) INTO cap FROM lb.forfeitures WHERE id = NEW.forfeiture_id FOR UPDATE;
  END CASE;
  IF NEW.amount > coalesce(cap, 0) THEN
    RAISE EXCEPTION 'allocation of % is more than the % its target still needs', NEW.amount, coalesce(cap, 0) USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

-- After money moves: instalment, sale and deposit statuses follow, and a sale that is no longer paid in full loses its gate pass.
CREATE OR REPLACE FUNCTION lb.after_allocation() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE s uuid; owed numeric; fst boolean;
BEGIN
  IF NEW.instalment_id IS NOT NULL THEN
    UPDATE lb.sale_instalments SET status = CASE WHEN lb.instalment_paid(id) >= amount_due THEN 'paid' ELSE 'open' END,
                                   paid_at = CASE WHEN lb.instalment_paid(id) >= amount_due THEN coalesce(paid_at, now()) END
     WHERE id = NEW.instalment_id AND status IN ('open', 'paid', 'overdue') RETURNING sale_id INTO s;
    IF s IS NOT NULL THEN
      owed := lb.sale_outstanding(s);
      SELECT bool_and(status = 'paid') INTO fst FROM lb.sale_instalments WHERE sale_id = s AND kind = 'first';
      UPDATE lb.sales SET status = CASE WHEN owed = 0 THEN 'paid' WHEN fst THEN 'awaiting_balance' ELSE 'awaiting_first' END,
                          paid_in_full_at = CASE WHEN owed = 0 THEN coalesce(paid_in_full_at, now()) END
       WHERE id = s AND status IN ('awaiting_first', 'awaiting_balance', 'paid');
      UPDATE lb.sales SET status = 'released_owing' WHERE id = s AND status = 'released' AND owed > 0;   -- released before the reversal: finance follows up
      UPDATE lb.sales SET status = 'released' WHERE id = s AND status = 'released_owing' AND owed = 0;
      IF owed > 0 THEN
        UPDATE lb.gate_passes SET status = 'revoked', revoked_at = now(), revoke_reason = 'payment reversed: KES ' || owed || ' owed again'
         WHERE sale_id = s AND status = 'active';
      END IF;
    END IF;
  END IF;
  IF NEW.target_deposit_id IS NOT NULL AND NEW.amount < 0 THEN
    UPDATE lb.deposits SET status = 'pending' WHERE id = NEW.target_deposit_id AND status = 'cleared' AND lb.deposit_funded(id) < amount;
  END IF;
  IF NEW.target_deposit_id IS NOT NULL AND NEW.amount > 0 THEN
    UPDATE lb.deposits SET status = 'cleared', cleared_at = coalesce(cleared_at, now())
     WHERE id = NEW.target_deposit_id AND status IN ('pending', 'awaiting_finance') AND lb.deposit_funded(id) >= amount;
  END IF;
  IF NEW.source_deposit_id IS NOT NULL AND NEW.amount > 0 THEN
    UPDATE lb.deposits SET status = CASE NEW.target_kind WHEN 'refund' THEN 'refund_due' WHEN 'forfeiture' THEN 'forfeited' ELSE 'applied' END
     WHERE id = NEW.source_deposit_id AND lb.deposit_available(id) = 0;
  END IF;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION lb.allocate(p_key text, p_source_kind text, p_payment uuid, p_source_deposit uuid, p_target_kind text,
                                       p_target_deposit uuid, p_instalment uuid, p_refund uuid, p_forfeiture uuid, p_amount numeric)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE v bigint; dr text; cr text; j uuid;
BEGIN
  SELECT id INTO v FROM lb.fund_allocations WHERE posting_key = p_key;
  IF FOUND THEN RETURN v; END IF;
  dr := CASE p_source_kind WHEN 'payment' THEN '2050' ELSE '2100' END;
  cr := CASE p_target_kind WHEN 'deposit' THEN '2100' WHEN 'instalment' THEN '1200' WHEN 'refund' THEN '2150' WHEN 'forfeiture' THEN '4100' END;
  j := lb.post_journal('allocation:' || p_key, CASE p_target_kind WHEN 'forfeiture' THEN 'forfeiture' WHEN 'instalment' THEN 'deposit_applied' ELSE 'payment_received' END,
                       'fund_allocation', coalesce(p_payment, p_source_deposit),
                       jsonb_build_array(jsonb_build_object('account', dr, 'debit', p_amount, 'credit', 0), jsonb_build_object('account', cr, 'debit', 0, 'credit', p_amount)));
  INSERT INTO lb.fund_allocations (source_kind, payment_id, source_deposit_id, target_kind, target_deposit_id, instalment_id, refund_id, forfeiture_id, amount, posting_key, ledger_transaction_id, allocated_at)
  VALUES (p_source_kind, p_payment, p_source_deposit, p_target_kind, p_target_deposit, p_instalment, p_refund, p_forfeiture, p_amount, p_key, j, clock_timestamp())
  RETURNING id INTO v;
  RETURN v;
END $$;

CREATE OR REPLACE FUNCTION lb.reverse_allocation(p_id bigint, p_key text) RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE o lb.fund_allocations; v bigint; dr text; cr text; j uuid;
BEGIN
  SELECT * INTO o FROM lb.fund_allocations WHERE id = p_id;
  dr := CASE o.target_kind WHEN 'deposit' THEN '2100' WHEN 'instalment' THEN '1200' WHEN 'refund' THEN '2150' WHEN 'forfeiture' THEN '4100' END;
  cr := CASE o.source_kind WHEN 'payment' THEN '2050' ELSE '2100' END;
  j := lb.post_journal('reversal:' || p_key, 'reversal', 'fund_allocation', coalesce(o.payment_id, o.source_deposit_id),
                       jsonb_build_array(jsonb_build_object('account', dr, 'debit', o.amount, 'credit', 0), jsonb_build_object('account', cr, 'debit', 0, 'credit', o.amount)));
  INSERT INTO lb.fund_allocations (source_kind, payment_id, source_deposit_id, target_kind, target_deposit_id, instalment_id, refund_id, forfeiture_id, amount, reversal_of_id, posting_key, ledger_transaction_id, allocated_at)
  VALUES (o.source_kind, o.payment_id, o.source_deposit_id, o.target_kind, o.target_deposit_id, o.instalment_id, o.refund_id, o.forfeiture_id, -o.amount, o.id, 'reversal:' || p_key, j, clock_timestamp())
  RETURNING id INTO v;
  RETURN v;
END $$;

-- ---------------------------------------------------------------- payments in: recorded once per M-Pesa receipt
CREATE OR REPLACE FUNCTION lb.confirm_mpesa(p_intent uuid, p_receipt text, p_checkout text, p_msisdn text, p_amount numeric, p_raw jsonb DEFAULT '{}')
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE tx uuid; pay uuid; i lb.payment_intents; j uuid; inst uuid;
BEGIN
  INSERT INTO lb.mpesa_transactions (payment_intent_id, kind, checkout_request_id, mpesa_receipt, msisdn_e164, amount, result_code, result_desc, transaction_time, raw, received_at)
  VALUES (p_intent, 'stk_push', p_checkout, p_receipt, p_msisdn, p_amount, 0, 'The service request is processed successfully.', clock_timestamp(), p_raw, clock_timestamp())
  ON CONFLICT DO NOTHING RETURNING id INTO tx;
  IF tx IS NULL THEN SELECT id INTO tx FROM lb.mpesa_transactions WHERE mpesa_receipt = p_receipt OR checkout_request_id = p_checkout LIMIT 1; END IF;
  SELECT * INTO i FROM lb.payment_intents WHERE id = p_intent FOR UPDATE;
  SELECT id INTO pay FROM lb.payments WHERE mpesa_transaction_id = tx;
  IF FOUND THEN RETURN pay; END IF;                                  -- the same confirmation again: nothing new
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

-- A payment reversed by the provider: undo its allocations (and anything its deposit paid for), revoke gate passes, post the reversal.
CREATE OR REPLACE FUNCTION lb.reverse_payment(p_payment uuid, p_reason text, p_reference text DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE p lb.payments; a record; r uuid; j uuid; dep uuid; xid bigint;
BEGIN
  SELECT * INTO p FROM lb.payments WHERE id = p_payment FOR UPDATE;
  IF EXISTS (SELECT 1 FROM lb.payment_reversals WHERE payment_id = p_payment) THEN RAISE EXCEPTION 'payment % is already reversed', p_payment; END IF;
  FOR a IN SELECT * FROM lb.fund_allocations f WHERE f.payment_id = p_payment AND f.amount > 0
             AND NOT EXISTS (SELECT 1 FROM lb.fund_allocations x WHERE x.reversal_of_id = f.id) ORDER BY id DESC LOOP
    IF a.target_deposit_id IS NOT NULL THEN
      dep := a.target_deposit_id;
      -- the deposit may already have paid for something: undo its latest uses until it no longer goes negative
      WHILE lb.deposit_available(dep) - a.amount < 0 LOOP
        SELECT f.id INTO xid FROM lb.fund_allocations f WHERE f.source_deposit_id = dep AND f.amount > 0
           AND NOT EXISTS (SELECT 1 FROM lb.fund_allocations y WHERE y.reversal_of_id = f.id) ORDER BY f.id DESC LIMIT 1;
        EXIT WHEN xid IS NULL;
        PERFORM lb.reverse_allocation(xid, 'cascade:' || xid);
      END LOOP;
    END IF;
    PERFORM lb.reverse_allocation(a.id, 'payment_reversed:' || a.id);
  END LOOP;
  r := gen_random_uuid();
  j := lb.post_journal('payment_reversed:' || p_payment, 'payment_reversed', 'payment', p_payment,
       jsonb_build_array(jsonb_build_object('account', '2050', 'debit', p.amount, 'credit', 0), jsonb_build_object('account', '1000', 'debit', 0, 'credit', p.amount)));
  INSERT INTO lb.payment_reversals (id, payment_id, amount, reason, provider_reference, reversed_at, recorded_by, ledger_transaction_id)
  VALUES (r, p_payment, p.amount, p_reason, p_reference, clock_timestamp(), audit.actor(), j);
  RETURN r;
END $$;

-- ---------------------------------------------------------------- refunds: reserve from the deposit, one live payout at a time
-- Refunds: only after the auction has finished, never while the deposit backs a leading bid or a pending reserve decision,
-- and never while the bidder still owes on a lot from the same auction.
CREATE OR REPLACE FUNCTION lb.create_refund(p_deposit uuid, p_key text) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE r uuid; amt numeric; pay lb.payments; d lb.deposits; st text;
BEGIN
  SELECT id INTO r FROM lb.refunds WHERE idempotency_key = p_key;
  IF FOUND THEN RETURN r; END IF;
  SELECT * INTO d FROM lb.deposits WHERE id = p_deposit FOR UPDATE;
  SELECT id INTO r FROM lb.refunds WHERE idempotency_key = p_key;     -- re-check after waiting for the lock
  IF FOUND THEN RETURN r; END IF;
  SELECT status INTO st FROM lb.auctions WHERE id = d.auction_id;
  IF st NOT IN ('closed', 'cancelled') THEN
    RAISE EXCEPTION 'deposit refunds wait until the auction has finished (it is %)', st USING ERRCODE = 'P0001';
  END IF;
  IF EXISTS (SELECT 1 FROM lb.deposit_lot_holds WHERE deposit_id = p_deposit AND state = 'leading' AND released_at IS NULL) THEN
    RAISE EXCEPTION 'this deposit still backs a leading bid or a reserve decision' USING ERRCODE = 'P0001';
  END IF;
  IF EXISTS (SELECT 1 FROM lb.sales s JOIN lb.lots l ON l.id = s.lot_id WHERE s.bidder_id = d.bidder_id AND l.auction_id = d.auction_id
              AND s.status NOT IN ('cancelled', 'defaulted') AND lb.sale_outstanding(s.id) > 0) THEN
    RAISE EXCEPTION 'this bidder still owes on a lot from this auction: the deposit goes there first' USING ERRCODE = 'P0001';
  END IF;
  amt := lb.deposit_available(p_deposit);
  IF amt <= 0 THEN RAISE EXCEPTION 'nothing left on deposit % to refund', p_deposit USING ERRCODE = 'P0001'; END IF;
  SELECT p.* INTO pay FROM lb.fund_allocations f JOIN lb.payments p ON p.id = f.payment_id
   WHERE f.target_deposit_id = p_deposit AND f.amount > 0 ORDER BY f.id LIMIT 1;
  INSERT INTO lb.refunds (deposit_id, bidder_id, original_payment_id, amount, method, destination_masked, idempotency_key, status, initiated_at, due_by)
  VALUES (p_deposit, pay.bidder_id, pay.id, amt, CASE pay.method WHEN 'mpesa' THEN 'mpesa_b2c' ELSE 'bank' END,
          coalesce(left(pay.source_msisdn_e164, 7) || '•••' || right(pay.source_msisdn_e164, 3), pay.source_account_masked), p_key, 'initiated', clock_timestamp(), clock_timestamp() + interval '24 hours')
  RETURNING id INTO r;
  PERFORM lb.allocate('refund_reserve:' || r, 'deposit', NULL, p_deposit, 'refund', NULL, NULL, r, NULL, amt);
  RETURN r;
END $$;

CREATE OR REPLACE FUNCTION lb.start_refund_payout(p_refund uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE r lb.refunds; n int; v uuid;
BEGIN
  SELECT * INTO r FROM lb.refunds WHERE id = p_refund FOR UPDATE;
  IF r.status IN ('completed', 'received', 'cancelled') THEN RAISE EXCEPTION 'refund % is already %', p_refund, r.status USING ERRCODE = 'P0001'; END IF;
  IF EXISTS (SELECT 1 FROM lb.refund_attempts WHERE refund_id = p_refund AND kind = 'b2c_send' AND result IN ('pending', 'unknown', 'success')) THEN
    RAISE EXCEPTION 'a payout for refund % is already in progress or done: check its status first', p_refund USING ERRCODE = 'P0001';
  END IF;
  IF EXISTS (SELECT 1 FROM lb.refund_attempts WHERE refund_id = p_refund AND kind = 'b2c_send' AND result = 'failed' AND failure_confirmed_at IS NULL) THEN
    RAISE EXCEPTION 'retry only after the provider confirms the earlier payout failed' USING ERRCODE = 'P0001';
  END IF;
  SELECT coalesce(max(attempt_no), 0) + 1 INTO n FROM lb.refund_attempts WHERE refund_id = p_refund;
  INSERT INTO lb.refund_attempts (refund_id, attempt_no, kind, requested_at, requested_by, result)
  VALUES (p_refund, n, 'b2c_send', clock_timestamp(), audit.actor(), 'pending') RETURNING id INTO v;
  UPDATE lb.refunds SET status = 'sent' WHERE id = p_refund;
  RETURN v;
END $$;

-- result: success | failed | unknown. A failure counts as confirmed only when a status query says so (p_confirmed).
CREATE OR REPLACE FUNCTION lb.record_payout_result(p_attempt uuid, p_result text, p_code text DEFAULT NULL, p_confirmed boolean DEFAULT false)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE a lb.refund_attempts; r lb.refunds;
BEGIN
  SELECT * INTO a FROM lb.refund_attempts WHERE id = p_attempt FOR UPDATE;
  SELECT * INTO r FROM lb.refunds WHERE id = a.refund_id FOR UPDATE;
  UPDATE lb.refund_attempts SET result = p_result, result_code = coalesce(p_code, result_code),
         failure_confirmed_at = CASE WHEN p_result = 'failed' AND p_confirmed THEN clock_timestamp() ELSE failure_confirmed_at END
   WHERE id = p_attempt;
  IF p_result = 'success' THEN
    UPDATE lb.refunds SET status = 'completed', completed_at = clock_timestamp() WHERE id = r.id;
    PERFORM lb.post_journal('refund_paid:' || r.id, 'refund_paid', 'refund', r.id,
            jsonb_build_array(jsonb_build_object('account', '2150', 'debit', r.amount, 'credit', 0), jsonb_build_object('account', '1000', 'debit', 0, 'credit', r.amount)));
    UPDATE lb.deposits SET status = 'refunded' WHERE id = r.deposit_id;
  ELSIF p_result = 'failed' THEN
    UPDATE lb.refunds SET status = 'failed' WHERE id = r.id;
  END IF;
END $$;

CREATE OR REPLACE FUNCTION lb.guard_refund_attempt() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.refund_id <> OLD.refund_id OR NEW.attempt_no <> OLD.attempt_no OR NEW.kind <> OLD.kind OR NEW.requested_at <> OLD.requested_at THEN
    RAISE EXCEPTION 'a refund attempt''s identity cannot change' USING ERRCODE = 'P0001';
  END IF;
  IF NEW.result <> OLD.result AND NOT ((OLD.result = 'pending' AND NEW.result IN ('success', 'failed', 'unknown')) OR (OLD.result = 'unknown' AND NEW.result IN ('success', 'failed'))) THEN
    RAISE EXCEPTION 'a refund attempt cannot go from % to %', OLD.result, NEW.result USING ERRCODE = 'P0001';
  END IF;
  IF NEW.failure_confirmed_at IS NOT NULL AND NEW.result <> 'failed' THEN RAISE EXCEPTION 'only a failed attempt can have its failure confirmed' USING ERRCODE = 'P0001'; END IF;
  IF OLD.failure_confirmed_at IS NOT NULL AND NEW.failure_confirmed_at IS DISTINCT FROM OLD.failure_confirmed_at THEN RAISE EXCEPTION 'failure already confirmed' USING ERRCODE = 'P0001'; END IF;
  RETURN NEW;
END $$;

-- ---------------------------------------------------------------- bidding: the only way a bid is accepted
-- The stored answer to a bid request, for a repeat of the same request. A key reused for another lot or bidder is refused.
CREATE OR REPLACE FUNCTION lb.bid_answer(x lb.bids, p_lot uuid, p_bidder uuid)
RETURNS TABLE (bid_id bigint, accepted boolean, reason text, high_amount numeric, close_at timestamptz)
LANGUAGE plpgsql STABLE SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF x.lot_id <> p_lot OR x.bidder_id <> p_bidder THEN
    RAISE EXCEPTION 'idempotency key % was already used for a different bid', x.idempotency_key USING ERRCODE = 'P0001';
  END IF;
  RETURN QUERY SELECT x.id, x.status = 'accepted', x.reject_reason, (SELECT hb.amount FROM lb.lots l JOIN lb.bids hb ON hb.id = l.high_bid_id WHERE l.id = x.lot_id),
                      (SELECT l.current_close_at FROM lb.lots l WHERE l.id = x.lot_id);
END $$;

CREATE OR REPLACE FUNCTION lb.place_bid(p_lot uuid, p_bidder uuid, p_amount numeric, p_key text, p_client_sent_at timestamptz DEFAULT NULL,
                                        p_ip inet DEFAULT NULL, p_user_agent text DEFAULT NULL, p_device uuid DEFAULT NULL, p_fast boolean DEFAULT false)
RETURNS TABLE (bid_id bigint, accepted boolean, reason text, high_amount numeric, close_at timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE l lb.lots; a lb.auctions; b lb.bidders; got_at timestamptz := clock_timestamp(); dep uuid; dep_cover int; dep_avail numeric; prev_dep uuid; high numeric; inc numeric;
        why text; v bigint; seq int; held int; mine boolean; new_close timestamptz; need numeric; terms_ok boolean; x lb.bids;
BEGIN
  -- 1. idempotency: the same request again gets the first answer
  SELECT * INTO x FROM lb.bids WHERE idempotency_key = p_key;
  IF FOUND THEN RETURN QUERY SELECT * FROM lb.bid_answer(x, p_lot, p_bidder); RETURN; END IF;

  -- 2. locks, always in this order: auction (shared), lot, then deposits by id
  SELECT * INTO l FROM lb.lots WHERE id = p_lot;
  IF NOT FOUND THEN RAISE EXCEPTION 'no lot %', p_lot; END IF;
  SELECT * INTO a FROM lb.auctions WHERE id = l.auction_id FOR SHARE;
  SELECT * INTO l FROM lb.lots WHERE id = p_lot FOR UPDATE;
  -- the same request may have finished while this one waited for the lot: give its answer
  SELECT * INTO x FROM lb.bids WHERE idempotency_key = p_key;
  IF FOUND THEN RETURN QUERY SELECT * FROM lb.bid_answer(x, p_lot, p_bidder); RETURN; END IF;
  SELECT * INTO b FROM lb.bidders WHERE id = p_bidder;
  SELECT h.deposit_id INTO prev_dep FROM lb.deposit_lot_holds h WHERE h.lot_id = p_lot AND h.state = 'leading' AND h.released_at IS NULL;
  SELECT t.deposit_amount INTO need FROM lb.listings li JOIN lb.deposit_tiers t ON t.id = li.deposit_tier_id WHERE li.id = l.listing_id;
  need := coalesce(need, 0);
  PERFORM 1 FROM lb.deposits WHERE (bidder_id = p_bidder AND auction_id = a.id AND status = 'cleared') OR id = prev_dep ORDER BY id FOR UPDATE;
  -- the deposit to use: one already holding this lot, else a cleared deposit with a free place AND enough money left for this lot's tier
  SELECT d.id, d.lots_covered, lb.deposit_available(d.id) INTO dep, dep_cover, dep_avail FROM lb.deposits d
   WHERE d.bidder_id = p_bidder AND d.auction_id = a.id AND d.status = 'cleared'
   ORDER BY EXISTS (SELECT 1 FROM lb.deposit_lot_holds h WHERE h.deposit_id = d.id AND h.lot_id = p_lot AND h.released_at IS NULL) DESC,
            ((SELECT count(*) FROM lb.deposit_lot_holds h WHERE h.deposit_id = d.id AND h.released_at IS NULL) < d.lots_covered
              AND lb.deposit_available(d.id) >= need) DESC, d.id
   LIMIT 1;
  SELECT x2.amount INTO high FROM lb.bids x2 WHERE x2.id = l.high_bid_id;
  SELECT ib.increment INTO inc FROM lb.increment_bands ib
   WHERE ib.settings_version_id = a.settings_version_id AND coalesce(high, l.opening_bid) >= ib.from_amount AND (ib.to_amount IS NULL OR coalesce(high, l.opening_bid) < ib.to_amount);
  terms_ok := NOT EXISTS (SELECT 1 FROM lb.terms_versions tv WHERE tv.status = 'published' AND tv.must_accept_before_bid AND tv.effective_from <= current_date
                            AND NOT EXISTS (SELECT 1 FROM lb.terms_acceptances ta WHERE ta.bidder_id = p_bidder AND ta.terms_version_id = tv.id));
  IF dep IS NOT NULL THEN
    mine := EXISTS (SELECT 1 FROM lb.deposit_lot_holds h WHERE h.deposit_id = dep AND h.lot_id = p_lot AND h.released_at IS NULL);
    SELECT count(*) INTO held FROM lb.deposit_lot_holds h WHERE h.deposit_id = dep AND h.released_at IS NULL;
  END IF;

  -- 3 and 4. status, server time, eligibility, increment, deposit places and deposit money
  why := CASE
    WHEN a.status <> 'live' THEN 'auction_not_live'
    WHEN l.status <> 'open' OR got_at >= l.current_close_at OR clock_timestamp() >= l.current_close_at THEN 'lot_closed'
    WHEN b.status = 'suspended' THEN 'suspended'
    WHEN b.status IS DISTINCT FROM 'active' THEN 'not_eligible'
    WHEN b.mobile_verified_at IS NULL THEN 'phone_not_verified'
    WHEN NOT terms_ok THEN 'terms_not_accepted'
    WHEN dep IS NULL THEN 'not_eligible'
    WHEN l.high_bidder_id = p_bidder THEN 'already_leading'
    WHEN high IS NOT NULL AND p_amount <= high THEN 'price_changed'
    WHEN high IS NULL AND p_amount < l.opening_bid THEN 'below_increment'
    WHEN high IS NOT NULL AND p_amount < high + coalesce(inc, 0) THEN 'below_increment'
    WHEN NOT mine AND held >= dep_cover THEN 'deposit_full'
    WHEN NOT mine AND dep_avail < need THEN 'deposit_insufficient'
  END;
  IF why IS NOT NULL THEN
    INSERT INTO lb.bids (lot_id, bidder_id, amount, seq_no, status, reject_reason, server_received_at, client_sent_at, idempotency_key, fast_bid, ip, user_agent, device_id, deposit_id)
    VALUES (p_lot, p_bidder, p_amount, NULL, 'rejected', why, got_at, p_client_sent_at, p_key, p_fast, p_ip, p_user_agent, p_device, dep)
    ON CONFLICT (idempotency_key) DO NOTHING RETURNING id INTO v;
    IF v IS NULL THEN
      SELECT * INTO x FROM lb.bids WHERE idempotency_key = p_key;
      RETURN QUERY SELECT * FROM lb.bid_answer(x, p_lot, p_bidder); RETURN;
    END IF;
    bid_id := v; accepted := false; reason := why; high_amount := high; close_at := l.current_close_at; RETURN NEXT; RETURN;
  END IF;

  -- 5. accept: next number in this lot's order
  seq := l.bid_count + 1;
  INSERT INTO lb.bids (lot_id, bidder_id, amount, seq_no, status, server_received_at, client_sent_at, idempotency_key, fast_bid, ip, user_agent, device_id, deposit_id)
  VALUES (p_lot, p_bidder, p_amount, seq, 'accepted', got_at, p_client_sent_at, p_key, p_fast, p_ip, p_user_agent, p_device, dep)
  ON CONFLICT (idempotency_key) DO NOTHING RETURNING id INTO v;
  IF v IS NULL THEN                       -- the key arrived on another lot at the same moment: never two bids for one key
    SELECT * INTO x FROM lb.bids WHERE idempotency_key = p_key;
    RETURN QUERY SELECT * FROM lb.bid_answer(x, p_lot, p_bidder); RETURN;
  END IF;

  -- 6. the outbid bidder's deposit gets its place back; ours takes it; anti-sniping
  UPDATE lb.deposit_lot_holds SET state = 'released', released_at = got_at, release_reason = 'outbid'
   WHERE lot_id = p_lot AND state = 'leading' AND released_at IS NULL AND deposit_id <> dep;
  IF mine THEN
    UPDATE lb.deposit_lot_holds SET state = 'leading' WHERE deposit_id = dep AND lot_id = p_lot AND released_at IS NULL;
  ELSE
    INSERT INTO lb.deposit_lot_holds (deposit_id, lot_id, state, held_at) VALUES (dep, p_lot, 'leading', got_at);
  END IF;
  new_close := CASE WHEN l.current_close_at - got_at < make_interval(secs => a.anti_snipe_window_s)          -- a late bid only ever moves the close later
                    THEN greatest(l.current_close_at, got_at + make_interval(secs => a.anti_snipe_extension_s)) ELSE l.current_close_at END;
  UPDATE lb.lots SET high_bid_id = v, high_bidder_id = p_bidder, bid_count = seq, current_close_at = new_close,
                     extensions_count = extensions_count + (new_close > l.current_close_at)::int
   WHERE id = p_lot;

  -- 7. outbox in the same transaction: the broadcast happens only if this commits
  INSERT INTO audit.outbox_events (aggregate_type, aggregate_id, event_type, payload, created_at, attempts)
  VALUES ('lot', p_lot::text, 'bid.accepted', jsonb_build_object('bid_id', v, 'seq', seq, 'amount', p_amount, 'bidder_number', b.bidder_number, 'close_at', new_close), got_at, 0);

  bid_id := v; accepted := true; reason := NULL; high_amount := p_amount; close_at := new_close; RETURN NEXT;
END $$;

-- Lots and sales may only point at accepted bids (the composite keys already tie them to the right lot and bidder)
CREATE OR REPLACE FUNCTION lb.accepted_bid_only() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE bid bigint := CASE TG_TABLE_NAME WHEN 'lots' THEN (to_jsonb(NEW) ->> 'high_bid_id')::bigint ELSE (to_jsonb(NEW) ->> 'winning_bid_id')::bigint END;
BEGIN
  IF bid IS NOT NULL AND (SELECT status FROM lb.bids WHERE id = bid) IS DISTINCT FROM 'accepted' THEN
    RAISE EXCEPTION 'bid % was not accepted', bid USING ERRCODE = 'P0001';
  END IF;
  IF TG_TABLE_NAME = 'sales' AND bid IS DISTINCT FROM (SELECT high_bid_id FROM lb.lots WHERE id = (to_jsonb(NEW) ->> 'lot_id')::uuid) THEN
    RAISE EXCEPTION 'a sale must use the lot''s leading bid' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

-- Suspend: takes the auction lock that every bid shares, so a bid either finished before the pause or sees it.
CREATE OR REPLACE FUNCTION lb.pause_auction(p_auction uuid, p_reason text) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE a lb.auctions; inc uuid; at_ timestamptz; l record;
BEGIN
  SELECT * INTO a FROM lb.auctions WHERE id = p_auction FOR UPDATE;
  IF a.status <> 'live' THEN RAISE EXCEPTION 'auction % is %, not live', p_auction, a.status USING ERRCODE = 'P0001'; END IF;
  at_ := clock_timestamp();
  UPDATE lb.auctions SET status = 'paused' WHERE id = p_auction;
  INSERT INTO lb.incidents (auction_id, declared_at, declared_by, reason, status) VALUES (p_auction, at_, audit.actor(), p_reason, 'open') RETURNING id INTO inc;
  FOR l IN SELECT * FROM lb.lots WHERE auction_id = p_auction AND status = 'open' ORDER BY id FOR UPDATE LOOP
    UPDATE lb.lots SET status = 'paused', paused_remaining_ms = greatest(0, (extract(epoch FROM l.current_close_at - at_) * 1000)::int) WHERE id = l.id;
    INSERT INTO lb.incident_lots (incident_id, lot_id, remaining_ms_at_pause) VALUES (inc, l.id, greatest(0, (extract(epoch FROM l.current_close_at - at_) * 1000)::int));
  END LOOP;
  RETURN inc;
END $$;

-- Resume needs an approved 'resume_lots' request for this incident; each lot restarts with at least 60 seconds.
CREATE OR REPLACE FUNCTION lb.resume_auction(p_incident uuid, p_approval uuid) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE i lb.incidents; l record;
BEGIN
  SELECT * INTO i FROM lb.incidents WHERE id = p_incident FOR UPDATE;
  PERFORM lb.consume_approval(p_approval, 'resume_lots', p_incident);
  PERFORM 1 FROM lb.auctions WHERE id = i.auction_id FOR UPDATE;
  FOR l IN SELECT il.lot_id, il.remaining_ms_at_pause FROM lb.incident_lots il WHERE il.incident_id = p_incident ORDER BY il.lot_id LOOP
    UPDATE lb.lots SET status = 'open', paused_remaining_ms = NULL,
           current_close_at = clock_timestamp() + make_interval(secs => greatest(60, l.remaining_ms_at_pause / 1000.0))
     WHERE id = l.lot_id AND status = 'paused';
    UPDATE lb.incident_lots SET outcome = 'resumed', outcome_at = clock_timestamp(), outcome_by = audit.actor() WHERE incident_id = p_incident AND lot_id = l.lot_id;
  END LOOP;
  UPDATE lb.auctions SET status = 'live' WHERE id = i.auction_id;
  UPDATE lb.incidents SET status = 'resolved', resumed_at = clock_timestamp(), resume_approval_id = p_approval, resolved_at = clock_timestamp() WHERE id = p_incident;
END $$;

-- The sale for a lot's leading bid. Deadlines run from p_from: the close, or the moment the consignor accepts a below-reserve bid.
-- Journal: the buyer owes hammer + premium + VAT on the premium; the consignor is owed the hammer price; the premium is income; VAT is owed to KRA.
-- Commission under the consignor's terms in force: income for Leakey's, plus VAT, taken off what the consignor is owed.
CREATE OR REPLACE FUNCTION lb.create_sale(p_lot uuid, p_from timestamptz) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE l lb.lots; a lb.auctions; sv lb.settings_versions; hb lb.bids; s uuid; prem numeric; vat numeric; total numeric; first_amt numeric;
        i_first uuid; i_bal uuid; dep uuid; avail numeric; take numeric; rate numeric; comm numeric; comm_vat numeric; cons uuid; e jsonb;
BEGIN
  SELECT * INTO l FROM lb.lots WHERE id = p_lot;            -- the caller holds the lot lock
  SELECT * INTO a FROM lb.auctions WHERE id = l.auction_id;
  SELECT * INTO hb FROM lb.bids WHERE id = l.high_bid_id;
  SELECT * INTO sv FROM lb.settings_versions WHERE id = a.settings_version_id;
  prem := round(hb.amount * sv.premium_rate / 100, 2); vat := round(prem * sv.vat_rate / 100, 2); total := hb.amount + prem + vat;
  first_amt := round(hb.amount * sv.first_payment_pct / 100, 2);
  SELECT li.consignor_id INTO cons FROM lb.listings li WHERE li.id = l.listing_id;
  SELECT t.rate_pct INTO rate FROM lb.consignor_commission_terms t
   WHERE t.consignor_id = cons AND t.status = 'in_force' AND t.effective_from <= (p_from AT TIME ZONE 'Africa/Nairobi')::date
     AND (t.effective_to IS NULL OR t.effective_to > (p_from AT TIME ZONE 'Africa/Nairobi')::date);
  comm := round(hb.amount * coalesce(rate, 0) / 100, 2); comm_vat := round(comm * sv.vat_rate / 100, 2);
  INSERT INTO lb.sales (lot_id, bidder_id, winning_bid_id, hammer_price, premium_rate, premium_amount, vat_rate, vat_amount, total_due,
                        commission_rate, commission_amount, commission_vat, settings_version_id, status)
  VALUES (p_lot, hb.bidder_id, hb.id, hb.amount, sv.premium_rate, prem, sv.vat_rate, vat, total, rate, comm, comm_vat, sv.id, 'awaiting_first') RETURNING id INTO s;
  INSERT INTO lb.sale_instalments (sale_id, kind, amount_due, due_at, status) VALUES (s, 'first', first_amt, p_from + make_interval(hours => sv.first_payment_hours), 'open') RETURNING id INTO i_first;
  INSERT INTO lb.sale_instalments (sale_id, kind, amount_due, due_at, status) VALUES (s, 'balance', total - first_amt, p_from + make_interval(days => sv.balance_days), 'open') RETURNING id INTO i_bal;
  e := jsonb_build_array(jsonb_build_object('account', '1200', 'debit', total, 'credit', 0), jsonb_build_object('account', '2300', 'debit', 0, 'credit', hb.amount));
  IF prem > 0 THEN e := e || jsonb_build_array(jsonb_build_object('account', '4000', 'debit', 0, 'credit', prem)); END IF;
  IF vat > 0 THEN e := e || jsonb_build_array(jsonb_build_object('account', '2200', 'debit', 0, 'credit', vat)); END IF;
  PERFORM lb.post_journal('sale_confirmed:' || s, 'sale_confirmed', 'sale', s, e);
  IF comm > 0 THEN
    e := jsonb_build_array(jsonb_build_object('account', '2300', 'debit', comm + comm_vat, 'credit', 0), jsonb_build_object('account', '4200', 'debit', 0, 'credit', comm));
    IF comm_vat > 0 THEN e := e || jsonb_build_array(jsonb_build_object('account', '2200', 'debit', 0, 'credit', comm_vat)); END IF;
    PERFORM lb.post_journal('commission:' || s, 'commission', 'sale', s, e);
  END IF;
  UPDATE lb.deposit_lot_holds SET state = 'won' WHERE lot_id = p_lot AND state = 'leading' AND released_at IS NULL RETURNING deposit_id INTO dep;
  -- whatever is left on the deposit goes to this sale: first the first payment, then the balance.
  -- The deposit is locked first, so lots closing at the same moment take turns and never spend the same shilling twice.
  IF dep IS NOT NULL THEN
    PERFORM 1 FROM lb.deposits WHERE id = dep FOR UPDATE;
    avail := lb.deposit_available(dep);
    take := least(avail, first_amt);
    IF take > 0 THEN PERFORM lb.allocate('apply_deposit:' || s || ':first', 'deposit', NULL, dep, 'instalment', NULL, i_first, NULL, NULL, take); avail := avail - take; END IF;
    take := least(avail, total - first_amt);
    IF take > 0 THEN PERFORM lb.allocate('apply_deposit:' || s || ':balance', 'deposit', NULL, dep, 'instalment', NULL, i_bal, NULL, NULL, take); END IF;
  END IF;
  RETURN s;
END $$;

-- Close a lot whose time is up. Below the reserve, the leader's deposit keeps its hold until the consignor decides.
CREATE OR REPLACE FUNCTION lb.close_lot(p_lot uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE l lb.lots; hb lb.bids;
BEGIN
  SELECT * INTO l FROM lb.lots WHERE id = p_lot;
  PERFORM 1 FROM lb.auctions WHERE id = l.auction_id FOR SHARE;
  SELECT * INTO l FROM lb.lots WHERE id = p_lot FOR UPDATE;
  IF l.status <> 'open' OR clock_timestamp() < l.current_close_at THEN RAISE EXCEPTION 'lot % is not ready to close', l.lot_number USING ERRCODE = 'P0001'; END IF;
  IF l.high_bid_id IS NULL THEN
    UPDATE lb.lots SET status = 'closed', result = 'no_bids', closed_at = clock_timestamp() WHERE id = p_lot; RETURN NULL;
  END IF;
  SELECT * INTO hb FROM lb.bids WHERE id = l.high_bid_id;
  IF l.reserve_snapshot IS NOT NULL AND hb.amount < l.reserve_snapshot THEN
    UPDATE lb.lots SET status = 'closed', result = 'below_reserve', closed_at = clock_timestamp() WHERE id = p_lot;
    INSERT INTO lb.reserve_decisions (lot_id, high_bid_id, deadline_at, decision) VALUES (p_lot, hb.id, clock_timestamp() + interval '6 hours', 'pending');
    RETURN NULL;
  END IF;
  UPDATE lb.lots SET status = 'closed', result = 'sold', closed_at = clock_timestamp() WHERE id = p_lot;
  RETURN lb.create_sale(p_lot, clock_timestamp());
END $$;

-- The consignor's answer to a below-reserve bid, recorded by staff with who decided. Accepting creates the sale, with deadlines from now.
CREATE OR REPLACE FUNCTION lb.decide_reserve(p_lot uuid, p_accept boolean, p_contact text, p_evidence uuid DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE l lb.lots; r lb.reserve_decisions; s uuid; at_ timestamptz := clock_timestamp();
BEGIN
  SELECT * INTO l FROM lb.lots WHERE id = p_lot;
  PERFORM 1 FROM lb.auctions WHERE id = l.auction_id FOR SHARE;
  SELECT * INTO l FROM lb.lots WHERE id = p_lot FOR UPDATE;
  SELECT * INTO r FROM lb.reserve_decisions WHERE lot_id = p_lot FOR UPDATE;
  IF NOT FOUND OR r.decision <> 'pending' THEN RAISE EXCEPTION 'lot % has no reserve decision waiting', l.lot_number USING ERRCODE = 'P0001'; END IF;
  IF p_contact IS NULL OR btrim(p_contact) = '' THEN RAISE EXCEPTION 'record who at the consignor decided' USING ERRCODE = 'P0001'; END IF;
  IF at_ > r.deadline_at THEN RAISE EXCEPTION 'the deadline for this decision passed at %', r.deadline_at USING ERRCODE = 'P0001'; END IF;
  IF p_accept THEN
    UPDATE lb.reserve_decisions SET decision = 'accepted', accepted_amount = (SELECT amount FROM lb.bids WHERE id = r.high_bid_id), consignor_contact = p_contact,
           evidence_document_id = p_evidence, recorded_by = audit.actor(), recorded_at = at_ WHERE id = r.id;
    UPDATE lb.lots SET result = 'sold' WHERE id = p_lot;
    s := lb.create_sale(p_lot, at_);
  ELSE
    UPDATE lb.reserve_decisions SET decision = 'declined', consignor_contact = p_contact, evidence_document_id = p_evidence, recorded_by = audit.actor(), recorded_at = at_ WHERE id = r.id;
    UPDATE lb.deposit_lot_holds SET state = 'released', released_at = at_, release_reason = 'declined' WHERE lot_id = p_lot AND state = 'leading' AND released_at IS NULL;
  END IF;
  RETURN s;
END $$;

-- An auction is finished when no lot is still scheduled, open or paused. Refunds wait for this.
CREATE OR REPLACE FUNCTION lb.finish_auction(p_auction uuid) RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE a lb.auctions;
BEGIN
  SELECT * INTO a FROM lb.auctions WHERE id = p_auction FOR UPDATE;
  IF a.status IN ('closed', 'cancelled') THEN RETURN a.status; END IF;
  IF a.status <> 'live' THEN RAISE EXCEPTION 'auction is %, not live', a.status USING ERRCODE = 'P0001'; END IF;
  IF EXISTS (SELECT 1 FROM lb.lots WHERE auction_id = p_auction AND status IN ('scheduled', 'open', 'paused')) THEN RETURN 'lots_still_open'; END IF;
  UPDATE lb.auctions SET status = 'closed' WHERE id = p_auction;
  RETURN 'closed';
END $$;

-- ---------------------------------------------------------------- gate passes: issued only when nothing is owed; released once
CREATE OR REPLACE FUNCTION lb.issue_gate_pass(p_sale uuid, p_code text, p_token_hash text, p_collector text, p_id_last4 text, p_id_hash text, p_yard uuid, p_days int DEFAULT 3)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE g uuid;
BEGIN
  PERFORM 1 FROM lb.sales WHERE id = p_sale FOR UPDATE;
  INSERT INTO lb.gate_passes (sale_id, code, qr_token_hash, collector_name, collector_id_last4, collector_id_hash, valid_from, valid_until, yard_id, status, issued_at)
  VALUES (p_sale, p_code, p_token_hash, p_collector, p_id_last4, p_id_hash, clock_timestamp(), clock_timestamp() + make_interval(days => p_days), p_yard, 'active', clock_timestamp())
  RETURNING id INTO g;
  RETURN g;
END $$;

CREATE OR REPLACE FUNCTION lb.gate_pass_paid() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE owed numeric;
BEGIN
  owed := lb.sale_outstanding(NEW.sale_id);
  IF owed IS NULL OR owed > 0 OR (SELECT status FROM lb.sales WHERE id = NEW.sale_id) <> 'paid' THEN
    RAISE EXCEPTION 'no gate pass: KES % is still owed on this sale', coalesce(owed, 0) USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

-- Release at the gate. The guard must enter both checks: the collector's ID (hashed on the device) and the plate they see.
-- Locks the sale first, the same order a payment reversal uses, so a reversal and a release can never cross.
CREATE OR REPLACE FUNCTION lb.use_gate_pass(p_token_hash text, p_yard uuid, p_device text, p_collector_id_hash text, p_plate_seen text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE g lb.gate_passes; res text; done uuid; plate text; id_ok boolean; plate_ok boolean; note text;
BEGIN
  SELECT * INTO g FROM lb.gate_passes WHERE qr_token_hash = p_token_hash;
  IF FOUND THEN
    PERFORM 1 FROM lb.sales WHERE id = g.sale_id FOR UPDATE;
    SELECT * INTO g FROM lb.gate_passes WHERE id = g.id;              -- as it is now that we hold the sale
    SELECT upper(regexp_replace(coalesce(v.registration_number, v.chassis_number), '\s', '', 'g')) INTO plate
      FROM lb.sales s JOIN lb.lots l ON l.id = s.lot_id JOIN lb.listings li ON li.id = l.listing_id JOIN lb.vehicles v ON v.id = li.vehicle_id WHERE s.id = g.sale_id;
    id_ok := p_collector_id_hash IS NOT NULL AND p_collector_id_hash = g.collector_id_hash;
    plate_ok := p_plate_seen IS NOT NULL AND upper(regexp_replace(p_plate_seen, '\s', '', 'g')) = plate;
  END IF;
  res := CASE WHEN g.id IS NULL THEN 'unknown'
              WHEN g.status = 'used' THEN 'already_used'
              WHEN g.status = 'revoked' THEN 'revoked'
              WHEN g.status <> 'active' OR clock_timestamp() NOT BETWEEN g.valid_from AND g.valid_until THEN 'expired'
              WHEN g.yard_id <> p_yard THEN 'unknown'
              WHEN p_collector_id_hash IS NULL OR p_plate_seen IS NULL OR btrim(p_plate_seen) = '' THEN 'checks_missing'
              WHEN NOT id_ok THEN 'id_mismatch'
              WHEN NOT plate_ok THEN 'plate_mismatch'
              WHEN lb.sale_outstanding(g.sale_id) <> 0 THEN 'revoked'
              ELSE 'valid' END;
  IF g.id IS NOT NULL AND g.yard_id <> p_yard THEN note := 'this pass is for another yard'; END IF;
  IF res = 'valid' THEN
    UPDATE lb.gate_passes SET status = 'used', used_at = clock_timestamp(), used_by = audit.actor() WHERE id = g.id AND status = 'active' RETURNING id INTO done;
    IF done IS NULL THEN res := 'already_used'; ELSE UPDATE lb.sales SET status = 'released' WHERE id = g.sale_id; END IF;
  END IF;
  INSERT INTO lb.gate_scans (gate_pass_id, qr_payload_hash, yard_id, scanned_by, scanned_at, device_id, online, result, plate_matched, id_matched, action, refuse_reason, note)
  VALUES (g.id, p_token_hash, p_yard, audit.actor(), clock_timestamp(), p_device, true, res, plate_ok, id_ok,
          CASE WHEN res = 'valid' THEN 'released' ELSE 'refused' END, CASE WHEN res <> 'valid' THEN res END, note);
  RETURN res;
END $$;

-- ---------------------------------------------------------------- approvals: count, role, single use, bound to the approved values
-- The values an approval is bound to: the type's bound columns, with encrypted values replaced by their hash.
CREATE OR REPLACE FUNCTION lb.bound_values(p_type text, j jsonb) RETURNS jsonb LANGUAGE sql STABLE SET search_path = pg_catalog, lb, public AS $$
  SELECT jsonb_object_agg(c, CASE WHEN c LIKE '%\_enc' AND jsonb_typeof(j -> c) = 'string' THEN to_jsonb('sha256:' || encode(public.digest(j ->> c, 'sha256'), 'hex'))
                                  ELSE coalesce(j -> c, 'null'::jsonb) END)
    FROM lb.approval_types t, unnest(t.bound_columns) c WHERE t.code = p_type
$$;

CREATE OR REPLACE FUNCTION lb.approval_request_defaults() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE t lb.approval_types; row_j jsonb; miss text;
BEGIN
  SELECT * INTO t FROM lb.approval_types WHERE code = NEW.type;
  IF TG_OP = 'INSERT' THEN
    NEW.required_approvals := t.required_approvals;
    NEW.status := 'pending'; NEW.decided_at := NULL; NEW.consumed_at := NULL;
    NEW.expires_at := NEW.requested_at + make_interval(hours => coalesce(t.max_age_hours, 72));
    -- bind the request to the exact values being approved: read them from the record, or take them from the request
    IF cardinality(t.bound_columns) > 0 THEN
      IF NEW.payload_after IS NULL AND t.subject_table IS NOT NULL THEN
        EXECUTE format('SELECT to_jsonb(x) FROM lb.%I x WHERE x.id = $1', t.subject_table) INTO row_j USING NEW.subject_id;
        NEW.payload_after := row_j;
      END IF;
      IF NEW.payload_after IS NULL THEN
        RAISE EXCEPTION 'a % request must say what is being approved: %', NEW.type, array_to_string(t.bound_columns, ', ') USING ERRCODE = 'P0001';
      END IF;
      SELECT string_agg(c, ', ') INTO miss FROM unnest(t.bound_columns) c WHERE NOT NEW.payload_after ? c;
      IF miss IS NOT NULL THEN RAISE EXCEPTION 'a % request must include %', NEW.type, miss USING ERRCODE = 'P0001'; END IF;
      NEW.payload_after := lb.bound_values(NEW.type, NEW.payload_after);
    END IF;
  ELSE
    IF NEW.type <> OLD.type OR NEW.subject_id <> OLD.subject_id OR NEW.subject_type <> OLD.subject_type OR NEW.requested_by <> OLD.requested_by
       OR NEW.required_approvals < OLD.required_approvals OR NEW.payload_after IS DISTINCT FROM OLD.payload_after THEN
      RAISE EXCEPTION 'an approval request cannot be changed after it is made' USING ERRCODE = 'P0001';
    END IF;
    IF OLD.consumed_at IS NOT NULL AND NEW.consumed_at IS DISTINCT FROM OLD.consumed_at THEN RAISE EXCEPTION 'approval already used' USING ERRCODE = 'P0001'; END IF;
    IF NEW.status <> OLD.status AND OLD.status <> 'pending' THEN RAISE EXCEPTION 'approval request is already %', OLD.status USING ERRCODE = 'P0001'; END IF;
    IF NEW.status = 'approved' AND OLD.status <> 'approved'
       AND (SELECT count(*) FROM lb.approval_steps WHERE request_id = NEW.id AND decision = 'approved') < NEW.required_approvals THEN
      RAISE EXCEPTION 'needs % approvals', NEW.required_approvals USING ERRCODE = 'P0001';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION lb.check_approval_step() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r lb.approval_requests; perm smallint;
BEGIN
  SELECT * INTO r FROM lb.approval_requests WHERE id = NEW.request_id FOR UPDATE;
  IF r.status <> 'pending' THEN RAISE EXCEPTION 'request is already %', r.status USING ERRCODE = 'P0001'; END IF;
  IF r.expires_at < now() THEN RAISE EXCEPTION 'request expired' USING ERRCODE = 'P0001'; END IF;
  IF NEW.approver_id = r.requested_by THEN RAISE EXCEPTION 'nobody can approve their own request' USING ERRCODE = 'P0001'; END IF;
  SELECT approver_permission_id INTO perm FROM lb.approval_types WHERE code = r.type;
  IF NOT EXISTS (SELECT 1 FROM lb.staff_users su JOIN lb.staff_roles sr ON sr.staff_id = su.id AND sr.revoked_at IS NULL
                 JOIN lb.role_permissions rp ON rp.role_id = sr.role_id AND rp.permission_id = perm
                  WHERE su.id = NEW.approver_id AND su.status = 'active') THEN
    RAISE EXCEPTION 'this approver is not allowed to approve %', r.type USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION lb.after_approval_step() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r lb.approval_requests;
BEGIN
  SELECT * INTO r FROM lb.approval_requests WHERE id = NEW.request_id;
  IF NEW.decision = 'rejected' THEN
    UPDATE lb.approval_requests SET status = 'rejected', decided_at = NEW.decided_at WHERE id = r.id;
  ELSIF (SELECT count(*) FROM lb.approval_steps WHERE request_id = r.id AND decision = 'approved') >= r.required_approvals THEN
    UPDATE lb.approval_requests SET status = 'approved', decided_at = NEW.decided_at WHERE id = r.id;
  END IF;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION lb.consume_approval(p_id uuid, p_type text, p_subject uuid, p_values jsonb DEFAULT NULL)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE r lb.approval_requests; bound text[]; diff text;
BEGIN
  IF p_id IS NULL THEN RAISE EXCEPTION 'this needs an approved % request', p_type USING ERRCODE = 'P0001'; END IF;
  SELECT * INTO r FROM lb.approval_requests WHERE id = p_id FOR UPDATE;
  IF NOT FOUND OR r.type <> p_type THEN RAISE EXCEPTION 'approval % is not a % request', p_id, p_type USING ERRCODE = 'P0001'; END IF;
  IF r.subject_id <> p_subject THEN RAISE EXCEPTION 'approval % was given for something else', p_id USING ERRCODE = 'P0001'; END IF;
  IF r.status <> 'approved' THEN RAISE EXCEPTION 'approval % is %, not approved', p_id, r.status USING ERRCODE = 'P0001'; END IF;
  IF r.consumed_at IS NOT NULL THEN RAISE EXCEPTION 'approval % was already used', p_id USING ERRCODE = 'P0001'; END IF;
  IF r.expires_at < now() THEN RAISE EXCEPTION 'approval % expired', p_id USING ERRCODE = 'P0001'; END IF;
  -- the change must carry exactly the values that were approved
  SELECT bound_columns INTO bound FROM lb.approval_types WHERE code = p_type;
  IF cardinality(bound) > 0 THEN
    SELECT string_agg(c, ', ') INTO diff FROM unnest(bound) c
     WHERE (lb.bound_values(p_type, p_values) -> c) IS DISTINCT FROM (r.payload_after -> c);
    IF diff IS NOT NULL THEN
      RAISE EXCEPTION 'approval % was given for different values of %: a changed request needs a new approval', p_id, diff USING ERRCODE = 'P0001';
    END IF;
  END IF;
  UPDATE lb.approval_requests SET consumed_at = clock_timestamp() WHERE id = p_id;
END $$;

CREATE OR REPLACE FUNCTION lb.require_approval() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE n jsonb := to_jsonb(NEW); o jsonb; fire boolean;
BEGIN
  IF TG_ARGV[2] = '*' THEN fire := TG_OP = 'INSERT';
  ELSE
    IF TG_OP = 'UPDATE' THEN o := to_jsonb(OLD); END IF;
    fire := (n ->> TG_ARGV[2]) = TG_ARGV[3] AND (TG_OP = 'INSERT' OR (o ->> TG_ARGV[2]) IS DISTINCT FROM TG_ARGV[3]);
  END IF;
  IF fire THEN PERFORM lb.consume_approval((n ->> TG_ARGV[0])::uuid, TG_ARGV[1], (n ->> TG_ARGV[4])::uuid, n); END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION lb.require_reissue_approval() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF NEW.replaces_id IS NOT NULL THEN PERFORM lb.consume_approval(NEW.reissue_approval_id, 'gate_pass_reissue', NEW.replaces_id, to_jsonb(NEW)); END IF;
  RETURN NEW;
END $$;

-- Giving the finance or administrator role to anyone after the first holder needs an approved role_grant for that person and role
CREATE OR REPLACE FUNCTION lb.require_role_approval() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF (SELECT code FROM lb.roles WHERE id = NEW.role_id) IN ('finance', 'admin') AND EXISTS (SELECT 1 FROM lb.staff_roles WHERE role_id = NEW.role_id AND id <> NEW.id) THEN
    PERFORM lb.consume_approval(NEW.approval_id, 'role_grant', NEW.id, to_jsonb(NEW));
  END IF;
  RETURN NEW;
END $$;

-- ---------------------------------------------------------------- sign-in codes: checked once, at most 5 tries
CREATE OR REPLACE FUNCTION lb.issue_otp(p_mobile text, p_purpose text, p_bidder uuid, p_code text, p_minutes int DEFAULT 5) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE v uuid := gen_random_uuid();
BEGIN
  INSERT INTO lb.otp_challenges (id, mobile_e164, bidder_id, purpose, code_hash, sent_at, expires_at, attempts)
  VALUES (v, p_mobile, p_bidder, p_purpose, encode(public.digest(p_code || v::text, 'sha256'), 'hex'), clock_timestamp(), clock_timestamp() + make_interval(mins => p_minutes), 0);
  RETURN v;
END $$;

CREATE OR REPLACE FUNCTION lb.verify_otp(p_id uuid, p_code text) RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE o lb.otp_challenges; ok boolean;
BEGIN
  SELECT * INTO o FROM lb.otp_challenges WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN RETURN 'unknown'; END IF;
  IF o.consumed_at IS NOT NULL THEN RETURN 'already_used'; END IF;
  IF o.expires_at <= clock_timestamp() THEN RETURN 'expired'; END IF;
  IF o.attempts >= 5 THEN RETURN 'locked'; END IF;
  ok := o.code_hash = encode(public.digest(p_code || o.id::text, 'sha256'), 'hex');
  UPDATE lb.otp_challenges SET attempts = attempts + 1, consumed_at = CASE WHEN ok THEN clock_timestamp() END WHERE id = p_id;
  -- the only way a bidder's phone becomes verified
  IF ok AND o.bidder_id IS NOT NULL AND o.purpose IN ('register', 'change_mobile') THEN
    UPDATE lb.bidders SET mobile_e164 = o.mobile_e164, mobile_verified_at = clock_timestamp() WHERE id = o.bidder_id;
  END IF;
  RETURN CASE WHEN ok THEN 'ok' ELSE 'wrong_code' END;
END $$;

CREATE OR REPLACE FUNCTION lb.guard_otp() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.mobile_e164 <> OLD.mobile_e164 OR NEW.code_hash <> OLD.code_hash OR NEW.purpose <> OLD.purpose OR NEW.sent_at <> OLD.sent_at
     OR NEW.expires_at <> OLD.expires_at OR NEW.bidder_id IS DISTINCT FROM OLD.bidder_id THEN
    RAISE EXCEPTION 'a sign-in code cannot be changed' USING ERRCODE = 'P0001';
  END IF;
  IF NEW.attempts NOT IN (OLD.attempts, OLD.attempts + 1) THEN RAISE EXCEPTION 'attempts only go up, one at a time' USING ERRCODE = 'P0001'; END IF;
  IF OLD.consumed_at IS NOT NULL AND NEW.consumed_at IS DISTINCT FROM OLD.consumed_at THEN RAISE EXCEPTION 'code already used' USING ERRCODE = 'P0001'; END IF;
  RETURN NEW;
END $$;

-- ---------------------------------------------------------------- retention: anonymise a closed bidder after the agreed period
CREATE OR REPLACE FUNCTION lb.anonymise_bidder(p_bidder uuid) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM lb.deposits WHERE bidder_id = p_bidder AND lb.deposit_available(id) > 0)
     OR EXISTS (SELECT 1 FROM lb.sales WHERE bidder_id = p_bidder AND lb.sale_outstanding(id) > 0) THEN
    RAISE EXCEPTION 'bidder still holds money or owes money' USING ERRCODE = 'P0001';
  END IF;
  UPDATE lb.bidders SET full_name = 'Anonymised bidder ' || bidder_number, email = NULL, mobile_e164 = 'anon:' || id, id_number_enc = '\x00'::bytea,
         id_number_hash = 'anon:' || id, id_last4 = '0000', status = 'closed', closed_at = coalesce(closed_at, now()), anonymised_at = now()
   WHERE id = p_bidder;
  UPDATE lb.bidder_companies SET company_name = 'Anonymised', kra_pin = 'anon:' || id WHERE bidder_id = p_bidder;
END $$;

-- ---------------------------------------------------------------- listings: nobody reviews their own listing
CREATE OR REPLACE FUNCTION lb.review_not_creator() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.reviewed_by IS NOT NULL AND NEW.reviewed_by = NEW.created_by THEN
    RAISE EXCEPTION 'a listing is reviewed by someone other than its creator' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

-- ======================================================================
-- Added after the second review
-- ======================================================================

-- ---------------------------------------------------------------- guards that do not depend on the caller behaving
-- Tiers and increment bands change only while their settings version is a draft with no approval request.
CREATE OR REPLACE FUNCTION lb.settings_children_locked() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF (SELECT status FROM lb.settings_versions WHERE id = NEW.settings_version_id) <> 'draft'
     OR EXISTS (SELECT 1 FROM lb.approval_requests r WHERE r.type = 'settings_change' AND r.subject_id = NEW.settings_version_id AND r.status IN ('pending', 'approved')) THEN
    RAISE EXCEPTION 'deposit tiers and increment bands change only while their settings version is a draft with no approval request' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

-- A new or changed phone number is unverified until verify_otp() says otherwise.
CREATE OR REPLACE FUNCTION lb.mobile_needs_verifying() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN NEW.mobile_verified_at := NULL;
  ELSIF NEW.mobile_e164 IS DISTINCT FROM OLD.mobile_e164 AND NEW.mobile_verified_at IS NOT DISTINCT FROM OLD.mobile_verified_at THEN NEW.mobile_verified_at := NULL;
  END IF;
  RETURN NEW;
END $$;

-- A deposit starts unpaid. It becomes cleared only when money is allocated to it.
CREATE OR REPLACE FUNCTION lb.deposit_starts_unpaid() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status NOT IN ('pending', 'awaiting_finance') OR NEW.cleared_at IS NOT NULL THEN
    RAISE EXCEPTION 'a new deposit starts as pending or awaiting_finance; money clears it' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

-- ---------------------------------------------------------------- bank transfers: statement in, match, second person, confirm
-- A statement line is stored once however many times the statement is imported. Without the bank's own line id,
-- p_occurrence numbers identical lines within one statement (the second KES 100,000 from the same payer that day is occurrence 2).
CREATE OR REPLACE FUNCTION lb.import_statement_line(p_file uuid, p_account_last4 text, p_value_date date, p_amount numeric, p_reference text, p_narrative text,
                                                    p_bank_txn_id text DEFAULT NULL, p_occurrence int DEFAULT 1)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE h text; v uuid;
BEGIN
  h := encode(public.digest(concat_ws('|', p_account_last4, p_value_date, p_amount::numeric(14,2), coalesce(p_bank_txn_id, ''), coalesce(p_reference, ''), coalesce(p_narrative, ''),
                                      CASE WHEN p_bank_txn_id IS NULL THEN p_occurrence END), 'sha256'), 'hex');
  INSERT INTO lb.bank_statement_lines (statement_file_id, account_last4, value_date, amount, reference, narrative, bank_txn_id, line_hash, imported_at, imported_by)
  VALUES (p_file, p_account_last4, p_value_date, p_amount, p_reference, p_narrative, p_bank_txn_id, h, clock_timestamp(), audit.actor())
  ON CONFLICT (line_hash) DO NOTHING RETURNING id INTO v;
  IF v IS NULL THEN SELECT id INTO v FROM lb.bank_statement_lines WHERE line_hash = h; END IF;
  RETURN v;
END $$;

-- Finance matches a reported transfer to a statement line. A line can be matched once; a different amount is a discrepancy, not a match.
CREATE OR REPLACE FUNCTION lb.match_bank_transfer(p_transfer uuid, p_line uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE t lb.bank_transfers; ln lb.bank_statement_lines; v uuid; diff numeric;
BEGIN
  SELECT * INTO t FROM lb.bank_transfers WHERE id = p_transfer FOR UPDATE;
  IF t.status NOT IN ('reported', 'queried') THEN RAISE EXCEPTION 'this transfer is already %', t.status USING ERRCODE = 'P0001'; END IF;
  SELECT * INTO ln FROM lb.bank_statement_lines WHERE id = p_line;
  IF NOT FOUND OR ln.amount <= 0 THEN RAISE EXCEPTION 'only money in on the statement can be matched' USING ERRCODE = 'P0001'; END IF;
  IF EXISTS (SELECT 1 FROM lb.reconciliation_matches WHERE statement_line_id = p_line) THEN
    RAISE EXCEPTION 'this statement line is already matched to a transfer' USING ERRCODE = 'P0001';
  END IF;
  diff := ln.amount - t.amount;
  INSERT INTO lb.reconciliation_matches (statement_line_id, bank_transfer_id, matched_amount, difference, status, matched_by, matched_at)
  VALUES (p_line, p_transfer, least(ln.amount, t.amount), diff, CASE WHEN diff = 0 THEN 'matched' ELSE 'discrepancy' END, audit.actor(), clock_timestamp())
  RETURNING id INTO v;
  UPDATE lb.bank_transfers SET status = CASE WHEN diff = 0 THEN 'matched' ELSE 'queried' END,
         query_note = CASE WHEN diff <> 0 THEN 'statement shows KES ' || ln.amount || ', bidder reported KES ' || t.amount END WHERE id = p_transfer;
  RETURN v;
END $$;

-- Confirm needs the match and an approved bank_transfer request from a second finance person, bound to this transfer's bidder, amount and reference.
-- Money is posted once per statement line and once per transfer; confirming twice returns the same payment.
CREATE OR REPLACE FUNCTION lb.confirm_bank_transfer(p_transfer uuid, p_approval uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE t lb.bank_transfers; m lb.reconciliation_matches; i lb.payment_intents; pay uuid; j uuid; inst uuid;
BEGIN
  SELECT * INTO t FROM lb.bank_transfers WHERE id = p_transfer FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no transfer %', p_transfer; END IF;
  SELECT id INTO pay FROM lb.payments WHERE bank_transfer_id = p_transfer;
  IF FOUND THEN RETURN pay; END IF;
  SELECT * INTO m FROM lb.reconciliation_matches WHERE bank_transfer_id = p_transfer AND status = 'matched' AND difference = 0;
  IF NOT FOUND THEN RAISE EXCEPTION 'match this transfer to a statement line with the same amount first' USING ERRCODE = 'P0001'; END IF;
  UPDATE lb.bank_transfers SET status = 'confirmed', approval_id = p_approval, confirmed_at = clock_timestamp() WHERE id = p_transfer;   -- the trigger checks the approval
  SELECT * INTO i FROM lb.payment_intents WHERE id = t.payment_intent_id FOR UPDATE;
  pay := gen_random_uuid();
  j := lb.post_journal('bank_received:' || m.statement_line_id, 'payment_received', 'payment', pay,
       jsonb_build_array(jsonb_build_object('account', '1000', 'debit', m.matched_amount, 'credit', 0), jsonb_build_object('account', '2050', 'debit', 0, 'credit', m.matched_amount)));
  INSERT INTO lb.payments (id, bidder_id, payment_intent_id, method, amount, source_account_masked, bank_transfer_id, confirmed_at, ledger_transaction_id)
  VALUES (pay, t.bidder_id, t.payment_intent_id, 'bank', m.matched_amount, t.payer_account_masked, p_transfer, clock_timestamp(), j);
  UPDATE lb.payment_intents SET status = 'succeeded' WHERE id = i.id;
  IF i.purpose = 'deposit' THEN
    PERFORM lb.allocate('fund_deposit:' || pay, 'payment', pay, NULL, 'deposit', i.deposit_id, NULL, NULL, NULL, m.matched_amount);
  ELSE
    SELECT id INTO inst FROM lb.sale_instalments WHERE sale_id = i.sale_id AND kind = CASE i.purpose WHEN 'first_payment' THEN 'first' ELSE 'balance' END;
    PERFORM lb.allocate('pay_instalment:' || pay, 'payment', pay, NULL, 'instalment', NULL, inst, NULL, NULL, m.matched_amount);
  END IF;
  RETURN pay;
END $$;

-- ---------------------------------------------------------------- viewings: bookings for one yard take turns, so a slot never overfills
-- Weekdays are ISO (1 Monday to 7 Sunday) in Nairobi time.
CREATE OR REPLACE FUNCTION lb.book_viewing(p_bidder uuid, p_yard uuid, p_kind text, p_starts_at timestamptz, p_listings uuid[] DEFAULT '{}', p_channel text DEFAULT 'web')
RETURNS TABLE (booking_id uuid, booked boolean, reason text) LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, audit, public AS $$
DECLARE r lb.yard_booking_rules; h lb.yard_hours; local_ts timestamp := p_starts_at AT TIME ZONE 'Africa/Nairobi'; cap int; taken int; mins int; v uuid; why text; li uuid;
BEGIN
  SELECT * INTO r FROM lb.yard_booking_rules WHERE yard_id = p_yard FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'this yard takes no bookings' USING ERRCODE = 'P0001'; END IF;
  SELECT * INTO h FROM lb.yard_hours WHERE yard_id = p_yard AND weekday = extract(isodow FROM local_ts);
  mins := CASE p_kind WHEN 'video_tour' THEN r.video_minutes ELSE r.visit_minutes END;
  cap := CASE p_kind WHEN 'video_tour' THEN r.video_clerks ELSE r.people_per_visit END;
  SELECT count(*) INTO taken FROM lb.viewing_bookings b
   WHERE b.yard_id = p_yard AND b.kind = p_kind AND b.starts_at = p_starts_at AND b.status IN ('booked', 'checked_in');
  why := CASE
    WHEN h.yard_id IS NULL OR NOT h.open OR local_ts::time < h.opens_at OR (local_ts + make_interval(mins => mins))::time > h.closes_at THEN 'yard_closed'
    WHEN EXISTS (SELECT 1 FROM lb.yard_closures c WHERE (c.yard_id = p_yard OR c.yard_id IS NULL) AND c.date = local_ts::date) THEN 'yard_closed'
    WHEN p_starts_at < clock_timestamp() + make_interval(hours => r.cutoff_hours) THEN 'too_late'
    WHEN EXISTS (SELECT 1 FROM lb.viewing_bookings b WHERE b.bidder_id = p_bidder AND b.starts_at = p_starts_at AND b.status IN ('booked', 'checked_in')) THEN 'already_booked'
    WHEN taken >= cap THEN 'slot_full'
  END;
  IF why IS NOT NULL THEN booking_id := NULL; booked := false; reason := why; RETURN NEXT; RETURN; END IF;
  INSERT INTO lb.viewing_bookings (bidder_id, yard_id, kind, starts_at, ends_at, status, channel, booked_by_staff_id)
  VALUES (p_bidder, p_yard, p_kind, p_starts_at, p_starts_at + make_interval(mins => mins), 'booked', p_channel, CASE WHEN p_channel = 'phone_staff' THEN audit.actor() END)
  RETURNING id INTO v;
  FOREACH li IN ARRAY coalesce(p_listings, '{}') LOOP
    INSERT INTO lb.viewing_booking_lots (booking_id, listing_id) VALUES (v, li);
  END LOOP;
  booking_id := v; booked := true; reason := NULL; RETURN NEXT;
END $$;


CREATE TRIGGER stamp BEFORE INSERT ON lb.staff_users FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.staff_users FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.staff_users FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.staff_users FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.roles FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.roles FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.roles FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.roles FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.permissions FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.permissions FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.permissions FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.permissions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.staff_roles FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.staff_roles FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.staff_roles FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.staff_roles FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.yards FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.yards FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.yards FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.yards FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.bidders FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.bidders FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.bidders FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.bidders FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.bidder_companies FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.bidder_companies FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.bidder_companies FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.bidder_companies FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.bidder_devices FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.bidder_devices FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.bidder_devices FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.bidder_devices FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.otp_challenges FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.otp_challenges FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.otp_challenges FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.otp_challenges FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.data_requests FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.data_requests FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.data_requests FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.data_requests FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.consignors FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.consignors FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.consignors FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.consignors FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.consignor_commission_terms FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.consignor_commission_terms FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.consignor_commission_terms FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.consignor_commission_terms FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.consignor_bank_accounts FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.consignor_bank_accounts FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.consignor_bank_accounts FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.consignor_bank_accounts FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.makes FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.makes FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.makes FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.makes FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.models FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.models FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.models FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.models FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.vehicles FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.vehicles FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.vehicles FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.vehicles FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.listings FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.listings FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.listings FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.listings FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.reserve_changes FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.reserve_changes FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.reserve_changes FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.reserve_changes FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.shot_types FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.shot_types FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.shot_types FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.shot_types FOR EACH ROW EXECUTE FUNCTION audit.capture('code');
CREATE TRIGGER stamp BEFORE INSERT ON lb.media FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.media FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.media FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.media FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.damage_points FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.damage_points FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.damage_points FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.damage_points FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.condition_items FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.condition_items FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.condition_items FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.condition_items FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.documents FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.documents FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.documents FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.documents FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.import_batches FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.import_batches FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.import_batches FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.import_batches FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.import_rows FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.import_rows FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.import_rows FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.import_rows FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.auctions FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.auctions FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.auctions FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.auctions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.auction_changes FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.auction_changes FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.auction_changes FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.auction_changes FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.lots FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.lots FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.lots FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.lots FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.incidents FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.incidents FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.incidents FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.incidents FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.incident_lots FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.incident_lots FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.incident_lots FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.incident_lots FOR EACH ROW EXECUTE FUNCTION audit.capture('incident_id', 'lot_id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.reserve_decisions FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.reserve_decisions FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.reserve_decisions FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.reserve_decisions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.sales FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.sales FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.sales FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.sales FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.sale_instalments FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.sale_instalments FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.sale_instalments FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.sale_instalments FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.deposits FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.deposits FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.deposits FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.deposits FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.deposit_lot_holds FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.deposit_lot_holds FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.deposit_lot_holds FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.deposit_lot_holds FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.payment_intents FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.payment_intents FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.payment_intents FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.payment_intents FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.bank_transfers FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.bank_transfers FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.bank_transfers FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.bank_transfers FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.reconciliation_matches FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.reconciliation_matches FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.reconciliation_matches FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.reconciliation_matches FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.refunds FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.refunds FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.refunds FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.refunds FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.refund_attempts FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.refund_attempts FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.refund_attempts FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.refund_attempts FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.forfeitures FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.forfeitures FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.forfeitures FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.forfeitures FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.ledger_accounts FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.ledger_accounts FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.ledger_accounts FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.ledger_accounts FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.consignor_statements FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.consignor_statements FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.consignor_statements FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.consignor_statements FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.statement_lines FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.statement_lines FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.statement_lines FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.statement_lines FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.statement_deductions FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.statement_deductions FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.statement_deductions FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.statement_deductions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.consignor_payouts FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.consignor_payouts FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.consignor_payouts FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.consignor_payouts FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.gate_passes FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.gate_passes FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.gate_passes FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.gate_passes FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.yard_hours FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.yard_hours FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.yard_hours FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.yard_hours FOR EACH ROW EXECUTE FUNCTION audit.capture('yard_id', 'weekday');
CREATE TRIGGER stamp BEFORE INSERT ON lb.yard_booking_rules FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.yard_booking_rules FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.yard_booking_rules FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.yard_booking_rules FOR EACH ROW EXECUTE FUNCTION audit.capture('yard_id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.yard_closures FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.yard_closures FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.yard_closures FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.yard_closures FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.viewing_bookings FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.viewing_bookings FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.viewing_bookings FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.viewing_bookings FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.settings_versions FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.settings_versions FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.settings_versions FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.settings_versions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.deposit_tiers FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.deposit_tiers FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.deposit_tiers FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.deposit_tiers FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.increment_bands FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.increment_bands FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.increment_bands FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.increment_bands FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.terms_versions FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.terms_versions FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.terms_versions FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.terms_versions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.faqs FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.faqs FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.faqs FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.faqs FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.notification_templates FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.notification_templates FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.notification_templates FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.notification_templates FOR EACH ROW EXECUTE FUNCTION audit.capture('code');
CREATE TRIGGER stamp BEFORE INSERT ON lb.notifications FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.notifications FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.notifications FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.notifications FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.approval_types FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.approval_types FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.approval_types FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.approval_types FOR EACH ROW EXECUTE FUNCTION audit.capture('code');
CREATE TRIGGER stamp BEFORE INSERT ON lb.approval_requests FOR EACH ROW EXECUTE FUNCTION audit.stamp_insert();
CREATE TRIGGER touch BEFORE UPDATE ON lb.approval_requests FOR EACH ROW EXECUTE FUNCTION audit.touch();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.approval_requests FOR EACH ROW EXECUTE FUNCTION audit.forbid_delete();
CREATE TRIGGER audit AFTER INSERT OR UPDATE ON lb.approval_requests FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.role_permissions FOR EACH ROW EXECUTE FUNCTION audit.stamp_created();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.role_permissions FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT OR DELETE ON lb.role_permissions FOR EACH ROW EXECUTE FUNCTION audit.capture('role_id', 'permission_id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.staff_yards FOR EACH ROW EXECUTE FUNCTION audit.stamp_created();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.staff_yards FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT OR DELETE ON lb.staff_yards FOR EACH ROW EXECUTE FUNCTION audit.capture('staff_id', 'yard_id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.watchlist_items FOR EACH ROW EXECUTE FUNCTION audit.stamp_created();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.watchlist_items FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT OR DELETE ON lb.watchlist_items FOR EACH ROW EXECUTE FUNCTION audit.capture('bidder_id', 'listing_id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.auction_yards FOR EACH ROW EXECUTE FUNCTION audit.stamp_created();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.auction_yards FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT OR DELETE ON lb.auction_yards FOR EACH ROW EXECUTE FUNCTION audit.capture('auction_id', 'yard_id');
CREATE TRIGGER stamp BEFORE INSERT ON lb.viewing_booking_lots FOR EACH ROW EXECUTE FUNCTION audit.stamp_created();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.viewing_booking_lots FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT OR DELETE ON lb.viewing_booking_lots FOR EACH ROW EXECUTE FUNCTION audit.capture('booking_id', 'listing_id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.staff_sessions FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER guard BEFORE UPDATE ON lb.staff_sessions FOR EACH ROW EXECUTE FUNCTION audit.guard_update('~last_seen_at', 'revoked_at', 'revoked_by');
CREATE TRIGGER audit AFTER INSERT ON lb.staff_sessions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.listing_status_events FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.listing_status_events FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.bids FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.bids FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.mpesa_transactions FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.mpesa_transactions FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.bank_statement_lines FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.bank_statement_lines FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT ON lb.bank_statement_lines FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.payments FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.payments FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT ON lb.payments FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.payment_reversals FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.payment_reversals FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT ON lb.payment_reversals FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.fund_allocations FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.fund_allocations FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT ON lb.fund_allocations FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.ledger_transactions FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER guard BEFORE UPDATE ON lb.ledger_transactions FOR EACH ROW EXECUTE FUNCTION audit.guard_update('posted_at');
CREATE TRIGGER audit AFTER INSERT ON lb.ledger_transactions FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.ledger_entries FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.ledger_entries FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.mpesa_float_checks FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER guard BEFORE UPDATE ON lb.mpesa_float_checks FOR EACH ROW EXECUTE FUNCTION audit.guard_update('alert_sent_at', 'acknowledged_by');
CREATE TRIGGER audit AFTER INSERT ON lb.mpesa_float_checks FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.gate_scans FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.gate_scans FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_delete BEFORE DELETE ON lb.terms_acceptances FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.terms_acceptances FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT ON lb.terms_acceptances FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON lb.approval_steps FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER no_update BEFORE UPDATE ON lb.approval_steps FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER audit AFTER INSERT ON lb.approval_steps FOR EACH ROW EXECUTE FUNCTION audit.capture('id');
CREATE TRIGGER no_delete BEFORE DELETE ON audit.audit_log FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER guard BEFORE UPDATE ON audit.audit_log FOR EACH ROW EXECUTE FUNCTION audit.guard_update('batch_id');
CREATE TRIGGER no_delete BEFORE DELETE ON audit.audit_batches FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER guard BEFORE UPDATE ON audit.audit_batches FOR EACH ROW EXECUTE FUNCTION audit.guard_update('exported_at', 'worm_object_key');
CREATE TRIGGER no_delete BEFORE DELETE ON audit.outbox_events FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
CREATE TRIGGER guard BEFORE UPDATE ON audit.outbox_events FOR EACH ROW EXECUTE FUNCTION audit.guard_update('published_at', 'worm_object_key', '~attempts');

-- ======================================================================
-- Rules part 2: business triggers, reference data and database roles
-- ======================================================================
CREATE TRIGGER hash_row BEFORE INSERT ON audit.audit_log FOR EACH ROW EXECUTE FUNCTION audit.hash_row();

-- ledger
CREATE TRIGGER journal_open BEFORE INSERT ON lb.ledger_entries FOR EACH ROW EXECUTE FUNCTION lb.journal_open();
CREATE CONSTRAINT TRIGGER balanced AFTER INSERT ON lb.ledger_entries DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION lb.ledger_balanced();
-- money
CREATE TRIGGER check_allocation BEFORE INSERT ON lb.fund_allocations FOR EACH ROW EXECUTE FUNCTION lb.check_allocation();
CREATE TRIGGER after_allocation AFTER INSERT ON lb.fund_allocations FOR EACH ROW EXECUTE FUNCTION lb.after_allocation();
CREATE TRIGGER guard_result BEFORE UPDATE ON lb.refund_attempts FOR EACH ROW EXECUTE FUNCTION lb.guard_refund_attempt();
-- bidding
CREATE TRIGGER accepted_only BEFORE INSERT OR UPDATE OF high_bid_id ON lb.lots FOR EACH ROW EXECUTE FUNCTION lb.accepted_bid_only();
CREATE TRIGGER accepted_only BEFORE INSERT ON lb.sales FOR EACH ROW EXECUTE FUNCTION lb.accepted_bid_only();
-- release
CREATE TRIGGER paid_first BEFORE INSERT ON lb.gate_passes FOR EACH ROW EXECUTE FUNCTION lb.gate_pass_paid();
CREATE TRIGGER reissue_approval BEFORE INSERT ON lb.gate_passes FOR EACH ROW EXECUTE FUNCTION lb.require_reissue_approval();
CREATE TRIGGER review_check BEFORE UPDATE OF reviewed_by ON lb.listings FOR EACH ROW EXECUTE FUNCTION lb.review_not_creator();
-- people and money that start in a safe state
CREATE TRIGGER mobile_check BEFORE INSERT OR UPDATE ON lb.bidders FOR EACH ROW EXECUTE FUNCTION lb.mobile_needs_verifying();
CREATE TRIGGER starts_unpaid BEFORE INSERT ON lb.deposits FOR EACH ROW EXECUTE FUNCTION lb.deposit_starts_unpaid();
CREATE TRIGGER draft_only BEFORE INSERT OR UPDATE ON lb.deposit_tiers FOR EACH ROW EXECUTE FUNCTION lb.settings_children_locked();
CREATE TRIGGER draft_only BEFORE INSERT OR UPDATE ON lb.increment_bands FOR EACH ROW EXECUTE FUNCTION lb.settings_children_locked();
-- sign-in
CREATE TRIGGER guard_otp BEFORE UPDATE ON lb.otp_challenges FOR EACH ROW EXECUTE FUNCTION lb.guard_otp();
-- approvals
CREATE TRIGGER defaults BEFORE INSERT OR UPDATE ON lb.approval_requests FOR EACH ROW EXECUTE FUNCTION lb.approval_request_defaults();
CREATE TRIGGER check_step BEFORE INSERT ON lb.approval_steps FOR EACH ROW EXECUTE FUNCTION lb.check_approval_step();
CREATE TRIGGER after_step AFTER INSERT ON lb.approval_steps FOR EACH ROW EXECUTE FUNCTION lb.after_approval_step();
CREATE TRIGGER needs_approval BEFORE INSERT OR UPDATE ON lb.reserve_changes FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'reserve_change', 'status', 'applied', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT OR UPDATE ON lb.bank_transfers FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'bank_transfer', 'status', 'confirmed', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT OR UPDATE ON lb.auction_changes FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'auction_change', 'status', 'applied', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT OR UPDATE ON lb.consignor_commission_terms FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'commission_change', 'status', 'in_force', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT OR UPDATE ON lb.consignor_bank_accounts FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'consignor_bank', 'status', 'in_force', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT OR UPDATE ON lb.settings_versions FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'settings_change', 'status', 'in_force', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT ON lb.forfeitures FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'forfeiture', '*', '*', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT ON lb.consignor_payouts FOR EACH ROW EXECUTE FUNCTION lb.require_approval('approval_id', 'consignor_payout', '*', '*', 'id');
CREATE TRIGGER needs_approval BEFORE INSERT ON lb.staff_roles FOR EACH ROW EXECUTE FUNCTION lb.require_role_approval();
-- outbox in the same transaction as the change
CREATE TRIGGER outbox AFTER INSERT OR UPDATE ON lb.payments FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();
CREATE TRIGGER outbox AFTER INSERT OR UPDATE ON lb.sales FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();
CREATE TRIGGER outbox AFTER INSERT OR UPDATE ON lb.gate_passes FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();
CREATE TRIGGER outbox AFTER INSERT OR UPDATE ON lb.refunds FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();
CREATE TRIGGER outbox AFTER INSERT OR UPDATE ON lb.deposits FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();
CREATE TRIGGER outbox AFTER UPDATE ON lb.lots FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();
CREATE TRIGGER outbox AFTER UPDATE ON lb.auctions FOR EACH ROW EXECUTE FUNCTION audit.to_outbox();

-- ---------------------------------------------------------------- reference data
SET app.actor_type = 'system';
INSERT INTO lb.roles (id, code, name) VALUES (1, 'yard_clerk', 'Yard clerk'), (2, 'auction_manager', 'Auction manager'), (3, 'finance', 'Finance'), (4, 'legal', 'Legal'), (5, 'admin', 'Administrator');
INSERT INTO lb.permissions (id, code, description, needs_second_approver) VALUES
 (1, 'approve_reserve_change', 'Approve a reserve change', false), (2, 'confirm_bank_transfer', 'Confirm a bank transfer', false),
 (3, 'approve_refund_exception', 'Approve a refund exception', false), (4, 'approve_forfeiture', 'Approve a forfeiture', false),
 (5, 'approve_gate_pass_reissue', 'Approve a gate pass reissue', false), (6, 'approve_settings', 'Approve money-rule changes', false),
 (7, 'approve_auction_change', 'Approve a reschedule or cancellation', false), (8, 'approve_commission', 'Approve a commission change', false),
 (9, 'approve_consignor_bank', 'Approve consignor bank details', false), (10, 'approve_role_grant', 'Approve finance or admin roles', false),
 (11, 'approve_missing_shots', 'Approve publishing with missing photos', false), (12, 'approve_resume', 'Approve resuming paused lots', false),
 (13, 'approve_lot_withdraw', 'Approve withdrawing a lot', false), (14, 'approve_consignor_payout', 'Approve a consignor payout', false);
INSERT INTO lb.role_permissions (role_id, permission_id, granted_at) VALUES
 (2, 1, now()), (2, 7, now()), (2, 11, now()), (2, 12, now()), (2, 13, now()),
 (3, 2, now()), (3, 3, now()), (3, 4, now()), (3, 5, now()), (3, 6, now()), (3, 8, now()), (3, 9, now()), (3, 14, now()),
 (5, 5, now()), (5, 6, now()), (5, 10, now()), (5, 12, now());
-- subject_table: where the approved record lives, so its values can be read when the request is made.
-- bound_columns: the values an approval is bound to; the change that uses it must carry exactly these.
INSERT INTO lb.approval_types (code, required_approvals, approver_permission_id, max_age_hours, description, subject_table, bound_columns) VALUES
 ('reserve_change', 1, 1, 72, 'Change a reserve', 'reserve_changes', '{listing_id,new_amount}'),
 ('bank_transfer', 1, 2, 72, 'Confirm a bank transfer', 'bank_transfers', '{bidder_id,amount,reference_quoted}'),
 ('refund_exception', 1, 3, 72, 'Resolve a refund exception', NULL, '{}'),
 ('forfeiture', 1, 4, 72, 'Keep a deposit', 'forfeitures', '{deposit_id,sale_id,amount}'),
 ('gate_pass_reissue', 2, 5, 24, 'Reissue or change a gate pass', NULL, '{sale_id,collector_name,collector_id_hash,yard_id}'),
 ('settings_change', 1, 6, 168, 'New money rules', 'settings_versions',
  '{version_no,effective_from,lots_per_deposit,mpesa_limit,premium_rate,vat_rate,first_payment_pct,first_payment_hours,balance_days,bidder_retention_years}'),
 ('auction_change', 1, 7, 48, 'Reschedule or cancel an auction', 'auction_changes', '{auction_id,kind,new_auction_date,new_bidding_opens_at,new_viewing_from,new_viewing_to}'),
 ('commission_change', 1, 8, 168, 'New commission terms', 'consignor_commission_terms', '{consignor_id,rate_pct,effective_from,effective_to}'),
 ('consignor_bank', 1, 9, 168, 'New consignor bank account', 'consignor_bank_accounts', '{consignor_id,bank_name,branch,account_name,account_number_enc,account_last4}'),
 ('role_grant', 1, 10, 72, 'Give the finance or administrator role', 'staff_roles', '{staff_id,role_id}'),
 ('missing_shots', 1, 11, 24, 'Publish with photos missing', NULL, '{}'),
 ('resume_lots', 1, 12, 2, 'Resume paused lots', NULL, '{}'),
 ('lot_withdraw', 1, 13, 24, 'Withdraw a lot during an auction', NULL, '{}'),
 ('consignor_payout', 1, 14, 72, 'Pay a consignor', 'consignor_payouts', '{statement_id,bank_account_id,amount}');
INSERT INTO lb.ledger_accounts (code, name, type, owner_type, currency) VALUES
 ('1000', 'Bank and M-Pesa', 'asset', 'leakeys', 'KES'), ('1200', 'Buyers owe', 'asset', 'leakeys', 'KES'),
 ('2050', 'Money received, not yet allocated', 'liability', 'leakeys', 'KES'), ('2100', 'Bidder deposits held', 'liability', 'leakeys', 'KES'),
 ('2150', 'Refunds payable', 'liability', 'leakeys', 'KES'), ('2200', 'VAT owed to KRA', 'liability', 'leakeys', 'KES'),
 ('2300', 'Owed to consignors', 'liability', 'leakeys', 'KES'),
 ('4000', 'Buyer''s premium', 'income', 'leakeys', 'KES'), ('4100', 'Forfeited deposits', 'income', 'leakeys', 'KES'), ('4200', 'Consignor commission', 'income', 'leakeys', 'KES');
RESET app.actor_type;

-- ---------------------------------------------------------------- database roles and grants
-- One NestJS codebase, three runtime logins with different rights:
--   leakeybid_app         the public bidder API: registration, sign-in codes, deposits started, bids, viewings. Moves no money.
--   leakeybid_backoffice  the staff API (behind staff sign-in): listings, auctions, approvals, gate, bank matching and confirmation.
--   leakeybid_worker      scheduled jobs and provider callbacks: closing lots, M-Pesa results, payouts, refunds, sealing the audit log.
-- Nobody but the migration owner changes roles, permissions, approval types or ledger accounts, and nobody writes money tables directly.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leakeybid_app') THEN CREATE ROLE leakeybid_app NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leakeybid_backoffice') THEN CREATE ROLE leakeybid_backoffice NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leakeybid_worker') THEN CREATE ROLE leakeybid_worker NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leakeybid_reporting') THEN CREATE ROLE leakeybid_reporting NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leakeybid_auditor') THEN CREATE ROLE leakeybid_auditor NOLOGIN; END IF;
END $$;
REVOKE ALL ON SCHEMA lb, audit FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA lb, audit FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA lb, audit FROM PUBLIC;
GRANT USAGE ON SCHEMA lb TO leakeybid_app, leakeybid_backoffice, leakeybid_worker, leakeybid_reporting;
-- the row stamps call audit.actor(); nothing else in the audit schema is reachable without a grant below
GRANT USAGE ON SCHEMA audit TO leakeybid_app, leakeybid_backoffice, leakeybid_worker, leakeybid_auditor;
GRANT EXECUTE ON FUNCTION audit.actor() TO leakeybid_app, leakeybid_backoffice, leakeybid_worker;
GRANT EXECUTE ON FUNCTION lb.payment_available, lb.deposit_funded, lb.deposit_available, lb.instalment_paid, lb.sale_outstanding
  TO leakeybid_app, leakeybid_backoffice, leakeybid_worker, leakeybid_reporting;

-- public bidder API: reads what bidders see, writes only bidder-owned records
GRANT SELECT ON lb.auctions, lb.lots, lb.bids, lb.listings, lb.vehicles, lb.makes, lb.models, lb.shot_types, lb.condition_items, lb.media, lb.damage_points, lb.documents,
  lb.yards, lb.yard_hours, lb.yard_booking_rules, lb.yard_closures, lb.settings_versions, lb.deposit_tiers, lb.increment_bands, lb.terms_versions, lb.faqs,
  lb.bidders, lb.bidder_companies, lb.bidder_devices, lb.data_requests, lb.terms_acceptances, lb.watchlist_items, lb.viewing_bookings, lb.viewing_booking_lots,
  lb.deposits, lb.deposit_lot_holds, lb.payment_intents, lb.bank_transfers, lb.payments, lb.sales, lb.sale_instalments, lb.refunds, lb.gate_passes, lb.notifications
  TO leakeybid_app;
GRANT SELECT ON lb.deposit_balances TO leakeybid_app, leakeybid_backoffice, leakeybid_worker, leakeybid_reporting;
GRANT INSERT (bidder_number, kind, full_name, email, mobile_e164, id_type, id_number_enc, id_number_hash, id_last4, id_country, status) ON lb.bidders TO leakeybid_app;
GRANT UPDATE (full_name, email, last_sign_in_at) ON lb.bidders TO leakeybid_app;
GRANT INSERT, UPDATE ON lb.bidder_companies, lb.bidder_devices TO leakeybid_app;
GRANT INSERT ON lb.terms_acceptances, lb.data_requests, lb.deposits, lb.payment_intents, lb.bank_transfers TO leakeybid_app;
GRANT UPDATE (status, failure_reason) ON lb.payment_intents TO leakeybid_app;
GRANT INSERT, DELETE ON lb.watchlist_items TO leakeybid_app;
GRANT EXECUTE ON FUNCTION lb.place_bid, lb.issue_otp, lb.verify_otp, lb.book_viewing TO leakeybid_app;

-- staff API: reads everything in lb, writes catalogue, auction and configuration records, money only through the functions below
GRANT SELECT ON ALL TABLES IN SCHEMA lb TO leakeybid_backoffice;
GRANT INSERT, UPDATE ON lb.staff_users, lb.staff_sessions, lb.yards, lb.yard_hours, lb.yard_booking_rules, lb.yard_closures, lb.makes, lb.models, lb.vehicles,
  lb.shot_types, lb.condition_items, lb.listings, lb.media, lb.damage_points, lb.documents, lb.import_batches, lb.import_rows, lb.reserve_changes, lb.auction_changes,
  lb.consignors, lb.consignor_commission_terms, lb.consignor_bank_accounts, lb.consignor_statements, lb.statement_lines, lb.statement_deductions,
  lb.settings_versions, lb.deposit_tiers, lb.increment_bands, lb.terms_versions, lb.faqs, lb.notification_templates, lb.notifications, lb.data_requests,
  lb.approval_requests TO leakeybid_backoffice;
GRANT INSERT ON lb.listing_status_events, lb.approval_steps, lb.staff_roles, lb.staff_yards, lb.auction_yards, lb.auctions, lb.lots, lb.forfeitures, lb.consignor_payouts TO leakeybid_backoffice;
GRANT DELETE ON lb.staff_yards, lb.auction_yards TO leakeybid_backoffice;
GRANT UPDATE (revoked_at, revoked_by, revoke_reason) ON lb.staff_roles TO leakeybid_backoffice;
GRANT UPDATE (name, auction_date, bidding_opens_at, first_lot_closes_at, lot_gap_seconds, viewing_from, viewing_to, bank_deposit_deadline, mpesa_deposit_deadline,
  lots_per_deposit, description_public, published_at, published_by, cancelled_at, cancelled_by, cancel_reason) ON lb.auctions TO leakeybid_backoffice;
GRANT UPDATE (lot_number, sequence, opening_bid, scheduled_close_at, reserve_snapshot, withdrawn_at, withdrawn_by, withdraw_reason) ON lb.lots TO leakeybid_backoffice;
GRANT UPDATE (status, suspended_at, suspended_by, suspension_reason, closed_at, close_reason) ON lb.bidders TO leakeybid_backoffice;
GRANT UPDATE (status, clerk_id, cancelled_at, cancel_reason, reminder_sent_at) ON lb.viewing_bookings TO leakeybid_backoffice;
GRANT UPDATE (query_note) ON lb.bank_transfers TO leakeybid_backoffice;
GRANT EXECUTE ON FUNCTION lb.pause_auction, lb.resume_auction, lb.decide_reserve, lb.issue_gate_pass, lb.use_gate_pass, lb.import_statement_line,
  lb.match_bank_transfer, lb.confirm_bank_transfer, lb.book_viewing TO leakeybid_backoffice;

-- jobs and provider callbacks: read lb, run the money functions, publish the outbox and seal the audit log
GRANT SELECT ON ALL TABLES IN SCHEMA lb TO leakeybid_worker;
GRANT INSERT, UPDATE ON lb.notifications, lb.mpesa_float_checks TO leakeybid_worker;
GRANT UPDATE (status, failure_reason) ON lb.payment_intents TO leakeybid_worker;
GRANT SELECT, UPDATE (published_at, worm_object_key, attempts) ON audit.outbox_events TO leakeybid_worker;
GRANT SELECT, UPDATE (exported_at, worm_object_key) ON audit.audit_batches TO leakeybid_worker;
GRANT EXECUTE ON FUNCTION lb.close_lot, lb.finish_auction, lb.confirm_mpesa, lb.reverse_payment, lb.create_refund, lb.start_refund_payout,
  lb.record_payout_result, lb.import_statement_line, lb.anonymise_bidder, audit.seal_batch TO leakeybid_worker;

-- reporting reads lb; auditors read the audit schema and run the checks
GRANT SELECT ON ALL TABLES IN SCHEMA lb TO leakeybid_reporting;
REVOKE SELECT ON lb.otp_challenges, lb.staff_sessions FROM leakeybid_reporting;
GRANT SELECT ON ALL TABLES IN SCHEMA audit TO leakeybid_auditor;
GRANT EXECUTE ON FUNCTION audit.verify, audit.row_hash TO leakeybid_auditor;
-- not granted to anyone: lb.allocate, lb.reverse_allocation, lb.post_journal, lb.create_sale, lb.consume_approval and the trigger functions.
-- They run only inside the functions above.


-- Column notes
COMMENT ON COLUMN lb.staff_users.mobile_e164 IS '2-step sign-in codes';
COMMENT ON COLUMN lb.staff_users.invite_token_hash IS '48 h link';
COMMENT ON COLUMN lb.staff_users.access_ends_at IS 'temporary staff';
COMMENT ON COLUMN lb.staff_users.deactivate_at IS 'scheduled';
COMMENT ON COLUMN lb.staff_sessions.revoked_at IS 'sign out everywhere';
COMMENT ON COLUMN lb.roles.code IS 'yard_clerk, auction_manager, finance, legal, admin';
COMMENT ON COLUMN lb.staff_roles.approval_id IS 'finance or admin grants (to confirm)';
COMMENT ON COLUMN lb.bidders.bidder_number IS 'public screens show this, never the name';
COMMENT ON COLUMN lb.bidders.id_number_hash IS 'find duplicates without decrypting';
COMMENT ON COLUMN lb.bidders.id_last4 IS 'masked display';
COMMENT ON COLUMN lb.bidders.suspension_reason IS 'the bidder sees it';
COMMENT ON COLUMN lb.bidders.anonymised_at IS 'after the agreed retention period';
COMMENT ON COLUMN lb.bidder_companies.bidder_id IS 'the authorised person';
COMMENT ON COLUMN lb.bidder_devices.trusted_at IS 'after a one-time code';
COMMENT ON COLUMN lb.otp_challenges.code_hash IS 'redacted in the audit log';
COMMENT ON COLUMN lb.otp_challenges.attempts IS 'only goes up; max 5';
COMMENT ON COLUMN lb.otp_challenges.consumed_at IS 'set once; a second use is refused';
COMMENT ON TABLE lb.otp_challenges IS 'checked only through verify_otp()';
COMMENT ON COLUMN lb.vehicles.first_registration_year IS 'Kenya registration';
COMMENT ON TABLE lb.vehicles IS 'the physical vehicle; one vehicle can be listed again';
COMMENT ON COLUMN lb.shot_types.body_types IS 'empty = all';
COMMENT ON COLUMN lb.listings.reserve_amount IS 'staff only; changed via reserve_changes';
COMMENT ON COLUMN lb.listings.deposit_tier_id IS 'frozen at publish';
COMMENT ON COLUMN lb.listings.reviewed_by IS 'never the creator';
COMMENT ON COLUMN lb.listings.missing_shots_approval_id IS 'supervisor lets it publish';
COMMENT ON COLUMN lb.listings.discarded_at IS 'drafts only';
COMMENT ON TABLE lb.listings IS 'one consignment of a vehicle; row_version stops two people overwriting each other';
COMMENT ON COLUMN lb.reserve_changes.document_id IS 'consignor''s letter';
COMMENT ON COLUMN lb.reserve_changes.approval_id IS 'second person';
COMMENT ON COLUMN lb.media.exif_stripped IS 'location removed';
COMMENT ON COLUMN lb.documents.owner_type IS 'listing, sale, statement, bidder…';
COMMENT ON TABLE lb.documents IS 'files are never replaced in place; a new version points to the old';
COMMENT ON COLUMN lb.import_batches.defaults IS 'values set for all rows';
COMMENT ON COLUMN lb.import_rows.listing_id IS 'the draft it created';
COMMENT ON TABLE lb.watchlist_items IS 'feeds "52 people watching"';
COMMENT ON COLUMN lb.auctions.anti_snipe_window_s IS '60';
COMMENT ON COLUMN lb.auctions.anti_snipe_extension_s IS '60';
COMMENT ON COLUMN lb.auctions.settings_version_id IS 'rules frozen at publish';
COMMENT ON COLUMN lb.auction_changes.approval_id IS 'second person';
COMMENT ON COLUMN lb.incidents.resume_approval_id IS 'second person';
COMMENT ON COLUMN lb.lots.lot_number IS '0142; unique per auction';
COMMENT ON COLUMN lb.lots.reserve_snapshot IS 'reserve when bidding opened';
COMMENT ON COLUMN lb.lots.high_bid_id IS 'must be an accepted bid on this lot';
COMMENT ON TABLE lb.lots IS 'changed only by place_bid(), pause_auction() and close_lot()';
COMMENT ON COLUMN lb.bids.seq_no IS 'accepted bids only; unique per lot';
COMMENT ON COLUMN lb.bids.server_received_at IS 'the only clock';
COMMENT ON COLUMN lb.bids.deposit_id IS 'what made the bidder eligible';
COMMENT ON TABLE lb.bids IS 'written only by place_bid(); rejected attempts are kept too';
COMMENT ON COLUMN lb.sales.winning_bid_id IS 'accepted bid of this lot and bidder';
COMMENT ON COLUMN lb.sales.commission_rate IS 'consignor terms in force at the sale';
COMMENT ON COLUMN lb.sales.status IS 'released_owing: released, then a payment was reversed';
COMMENT ON TABLE lb.sales IS 'what is owed is in sale_instalments; what is paid is in fund_allocations';
COMMENT ON TABLE lb.sale_instalments IS '25% within 24 h, the rest within 7 days';
COMMENT ON TABLE lb.deposits IS 'money in and out of a deposit is only in fund_allocations';
COMMENT ON TABLE lb.deposit_lot_holds IS '"2 of 3 lots in use"; never more than lots_covered';
COMMENT ON COLUMN lb.forfeitures.approval_id IS 'second person';
COMMENT ON COLUMN lb.refunds.original_payment_id IS 'destination comes from here, never typed';
COMMENT ON COLUMN lb.refunds.due_by IS 'auction close + 24 h';
COMMENT ON COLUMN lb.refunds.approval_id IS 'second person';
COMMENT ON TABLE lb.refunds IS 'amount is reserved from the deposit when the refund is created';
COMMENT ON COLUMN lb.refund_attempts.failure_confirmed_at IS 'retry only after this';
COMMENT ON TABLE lb.refund_attempts IS 'result moves pending → success, failed or unknown; unknown → success or failed';
COMMENT ON COLUMN lb.payment_intents.reference IS 'LB-1042-0330-D';
COMMENT ON COLUMN lb.mpesa_transactions.raw IS 'never copied to the audit log';
COMMENT ON TABLE lb.mpesa_transactions IS 'provider events exactly as received';
COMMENT ON COLUMN lb.bank_transfers.approval_id IS 'second person';
COMMENT ON COLUMN lb.bank_statement_lines.bank_txn_id IS 'the bank''s own id for the line';
COMMENT ON COLUMN lb.bank_statement_lines.line_hash IS 'same line imported twice is stored once';
COMMENT ON TABLE lb.bank_statement_lines IS 'as the bank sent them; matching is in reconciliation_matches';
COMMENT ON COLUMN lb.reconciliation_matches.difference IS 'statement minus claimed';
COMMENT ON COLUMN lb.reconciliation_matches.approval_id IS 'second person';
COMMENT ON COLUMN lb.payments.source_msisdn_e164 IS 'refunds go back here';
COMMENT ON TABLE lb.payments IS 'confirmed money in, recorded once per M-Pesa receipt or bank transfer';
COMMENT ON TABLE lb.payment_reversals IS 'revokes any gate pass the money paid for';
COMMENT ON COLUMN lb.fund_allocations.amount IS 'negative only when reversing';
COMMENT ON TABLE lb.fund_allocations IS 'where every shilling went; never more than its source holds';
COMMENT ON COLUMN lb.ledger_transactions.posting_key IS 'e.g. deposit_received:<payment id>; stops double posting';
COMMENT ON COLUMN lb.ledger_transactions.reverses_id IS 'corrections are reversals';
COMMENT ON COLUMN lb.ledger_transactions.posted_at IS 'set once by post_journal(); no entries after';
COMMENT ON TABLE lb.ledger_entries IS 'only through post_journal(); debits = credits';
COMMENT ON COLUMN lb.ledger_accounts.currency IS 'KES';
COMMENT ON COLUMN lb.consignors.reference_format IS 'e.g. STB/REPO/yyyy/nnnn';
COMMENT ON COLUMN lb.consignor_commission_terms.approval_id IS 'second person';
COMMENT ON TABLE lb.consignor_commission_terms IS 'a new row per change, never overwritten';
COMMENT ON COLUMN lb.consignor_bank_accounts.letter_document_id IS 'on their letterhead';
COMMENT ON COLUMN lb.consignor_bank_accounts.approval_id IS 'second person';
COMMENT ON COLUMN lb.consignor_statements.terms_id IS 'commission terms used';
COMMENT ON TABLE lb.consignor_statements IS 'a sent statement never changes; corrections are a new version';
COMMENT ON COLUMN lb.consignor_payouts.approval_id IS 'second person';
COMMENT ON COLUMN lb.yard_closures.yard_id IS 'empty = all yards';
COMMENT ON COLUMN lb.viewing_bookings.booked_by_staff_id IS 'phone bookings';
COMMENT ON COLUMN lb.gate_passes.code IS 'GP-0142';
COMMENT ON COLUMN lb.gate_passes.issued_at IS 'only when nothing is owed';
COMMENT ON COLUMN lb.gate_passes.reissue_approval_id IS 'two approvals';
COMMENT ON TABLE lb.gate_passes IS 'used only through use_gate_pass(): one release, even at two gates at once';
COMMENT ON COLUMN lb.settings_versions.bidder_retention_years IS 'to confirm under the Data Protection Act';
COMMENT ON COLUMN lb.settings_versions.approval_id IS 'second person';
COMMENT ON TABLE lb.settings_versions IS 'published auctions keep the version they were published with';
COMMENT ON COLUMN lb.deposit_tiers.valuation_max IS 'empty = above the last tier';
COMMENT ON COLUMN lb.deposit_tiers.deposit_amount IS 'empty = set per lot';
COMMENT ON COLUMN lb.terms_versions.approval_id IS 'legal approves';
COMMENT ON TABLE lb.faqs IS 'earlier wording stays in the audit log';
COMMENT ON COLUMN lb.approval_types.required_approvals IS '1 or 2';
COMMENT ON COLUMN lb.approval_types.approver_permission_id IS 'who may approve';
COMMENT ON COLUMN lb.approval_types.max_age_hours IS 'request expires after';
COMMENT ON COLUMN lb.approval_types.subject_table IS 'where the approved record lives';
COMMENT ON COLUMN lb.approval_types.bound_columns IS 'values the approval is bound to';
COMMENT ON COLUMN lb.approval_requests.payload_after IS 'the values approved: the change must match them';
COMMENT ON COLUMN lb.approval_requests.required_approvals IS 'copied from the type; cannot be lowered';
COMMENT ON COLUMN lb.approval_requests.consumed_at IS 'used once by the action it approved';
COMMENT ON TABLE lb.approval_requests IS 'one queue for every second-person action';
COMMENT ON COLUMN lb.approval_steps.approver_id IS 'never the requester';
COMMENT ON COLUMN audit.audit_log.occurred_at IS 'server time';
COMMENT ON COLUMN audit.audit_log.on_behalf_of_bidder_id IS 'e.g. phone booking';
COMMENT ON COLUMN audit.audit_log.action IS 'e.g. listings.update';
COMMENT ON COLUMN audit.audit_log.entity_id IS 'primary key, also for two-column keys';
COMMENT ON COLUMN audit.audit_log.changed IS 'columns that changed';
COMMENT ON COLUMN audit.audit_log.before IS 'personal and secret fields redacted';
COMMENT ON COLUMN audit.audit_log.approval_id IS 'if a second person approved it';
COMMENT ON COLUMN audit.audit_log.request_id IS 'ties one click to all its rows';
COMMENT ON COLUMN audit.audit_log.row_hash IS 'sha256 of this entry';
COMMENT ON COLUMN audit.audit_log.batch_id IS 'set once when sealed';
COMMENT ON TABLE audit.audit_log IS 'written by triggers; no global lock; sealed in batches';
COMMENT ON COLUMN audit.audit_batches.rows_digest IS 'sha256 of the member row hashes in id order';
COMMENT ON COLUMN audit.audit_batches.worm_object_key IS 'write-once copy';
COMMENT ON TABLE audit.audit_batches IS 'one sealer chains batches; bids and payments never wait for it';
COMMENT ON COLUMN audit.outbox_events.worm_object_key IS 'write-once copy';
COMMENT ON TABLE audit.outbox_events IS 'streams bids, payments and audit rows to write-once storage';
