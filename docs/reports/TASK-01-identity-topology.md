# TASK-01 identity topology and production guard

## Security findings

- Development defaults remain available only for non-production environments.
- Production configuration now rejects fake M-Pesa/SMS providers, local storage,
  and known placeholder secret markers.
- Keycloak is represented by separate staff and bidder realms with public PKCE
  clients. No tokens are accepted by FastAPI yet; that belongs to Phase 3.

## Changes

- Pinned the Python image to `python:3.12.8-slim-bookworm`.
- Pinned PostgreSQL to `postgres:16.6` and added Keycloak
  `quay.io/keycloak/keycloak:26.0.7`.
- Added a local Keycloak service with realm import and readiness healthcheck.
- Added importable `leakeybid-staff` and `leakeybid-bidder` realm files.
- Added Keycloak/Entra configuration placeholders.
- Added production startup validation in `Settings.validate_runtime()`.

## Verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| `docker compose config --quiet` | Valid Compose configuration | Exit 0 | PASS |
| Realm JSON parsing | Both files parse as JSON | Both parsed successfully | PASS |
| Production-valid settings | Accepted | `PROD_VALID_CONFIG_ACCEPTED` | PASS |
| Fake SMS in production | Rejected | `SMS_PROVIDER must not be fake` | PASS |
| Docker image/service startup | PostgreSQL, Keycloak, API become ready | Docker Desktop engine pipe denied | NOT RUN |
| Full pytest suite | Existing tests green | Database service unavailable | NOT RUN |

Integration labels: local configuration is `MOCK`; no Entra, Keycloak, SMS, or
provider credentials were used.

## Remaining blockers

- Docker Desktop engine access is required for real readiness and migration checks.
- Keycloak token validation and staff/bidder authentication remain Phase 3/4 work.
- Real Entra tenant/MFA and provider settings remain external handover inputs.
