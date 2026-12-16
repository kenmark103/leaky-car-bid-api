# TASK-03 Keycloak staff identity

## Security findings

- The API previously accepted API-issued staff JWTs after an email OTP/TOTP
  flow. In Keycloak mode that path is disabled and returns `keycloak_required`.
- Keycloak bearer tokens are validated against the configured staff issuer,
  audience, RS256 signature, expiry, required claims, and configured JWKS.
- The API binds the immutable `(oidc_issuer, oidc_subject)` pair to a local
  staff row and reloads roles and permissions from the database on every
  request. Token roles are not trusted for authorization.
- The API is the resource server. Authorization Code + PKCE, browser cookies,
  and token exchange belong to the application server/browser boundary and are
  not implemented in FastAPI.

## Changes

- Added OIDC/JWKS validation and Keycloak staff-mode dependency handling.
- Added additive `staff_users.oidc_issuer` and `oidc_subject` columns with a
  partial unique identity index.
- Added audience/JWKS configuration and production guards.
- Added a legacy-auth compatibility gate for local development. Production
  rejects `KEYCLOAK_ENABLED=true` with legacy authentication enabled.

## External blockers

- Senior must supply the real Entra tenant, MFA policy, and first-login binding
  rule. No automatic first-login binding is invented here; an identity must be
  explicitly bound to a local staff row.
- A local Keycloak token test is `MOCK` until a staff user is provisioned and
  its subject is bound in the database.

## UI handover

- The application server must perform PKCE and keep tokens in secure,
  HttpOnly, same-site cookies. The browser must not store access or refresh
  tokens or place them in URLs.
- API calls use a bearer token at the application-server boundary; staff roles
  and yards displayed by the UI must come from `/auth/staff/me`.
