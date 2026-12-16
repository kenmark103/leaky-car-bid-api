ALTER TABLE lb.bidders
  ADD COLUMN IF NOT EXISTS oidc_issuer text,
  ADD COLUMN IF NOT EXISTS oidc_subject text;

CREATE UNIQUE INDEX IF NOT EXISTS uq_bidders_oidc_identity
  ON lb.bidders (oidc_issuer, oidc_subject)
  WHERE oidc_issuer IS NOT NULL AND oidc_subject IS NOT NULL;
