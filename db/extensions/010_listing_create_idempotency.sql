-- Task 10: retry-safe listing draft creation with payload-conflict detection.
CREATE TABLE IF NOT EXISTS lb.listing_create_idempotency (
  scope text NOT NULL,
  key text NOT NULL,
  request_hash char(64) NOT NULL,
  listing_id uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (scope, key),
  CONSTRAINT listing_create_idempotency_listing_fk FOREIGN KEY (listing_id) REFERENCES lb.listings(id)
);

REVOKE ALL ON TABLE lb.listing_create_idempotency FROM PUBLIC;
GRANT SELECT, INSERT ON TABLE lb.listing_create_idempotency TO leakeybid_backoffice;
