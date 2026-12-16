ALTER TABLE lb.staff_users
  ADD COLUMN IF NOT EXISTS oidc_issuer text,
  ADD COLUMN IF NOT EXISTS oidc_subject text;

CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_users_oidc_identity
  ON lb.staff_users (oidc_issuer, oidc_subject)
  WHERE oidc_issuer IS NOT NULL AND oidc_subject IS NOT NULL;
