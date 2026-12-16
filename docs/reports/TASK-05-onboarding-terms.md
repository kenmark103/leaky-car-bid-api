# Task 05 — onboarding, terms, and private evidence

## Security findings

- Bidder onboarding is accepted only from a verified Keycloak phone claim when Keycloak bidder auth is enabled.
- ID numbers are encrypted and hashed; responses expose only approved masked fields.
- Evidence uploaded through `/me/documents` is stored as `owner` visibility and listed only for the owning bidder.
- Terms acceptance is inserted only after the displayed version is confirmed as the current published version in the same transaction.
- No OTP, raw ID number, KRA PIN, or document hash is returned by the new bidder endpoints.

## Changes

- Added `db/extensions/008_bidder_onboarding.sql` with deferred-ID fields, resumable `lb.bidder_onboarding`, private evidence kinds, and transaction-safe `lb.api_onboard_bidder`.
- Added `POST /api/v1/me/onboarding` for idempotent profile creation/update and exact terms acceptance.
- Added `POST /api/v1/me/documents` for bidder-owned private evidence staging.
- Added onboarding progress to the bidder profile projection and typed OpenAPI responses.

## Tests and evidence

| Check | Expected | Observed | Result |
|---|---|---|---|
| Python compile | No syntax errors | `python -m compileall -q app` passed | PASS |
| Contract/OpenAPI tests | Typed bidder responses and no drift | `20 passed` in the OpenAPI and R3A contract suites | PASS / MOCK |
| Fresh test database bootstrap | Schema plus extensions load | PostgreSQL test fixture loaded extension 008 | PASS / MOCK |
| Legacy `tests/test_phase5.py` | Current Task 05 acceptance | Earlier build/regression suite; it tests deposits and removed `/auth/staff/login` | NOT APPLICABLE / STALE |
| Real Keycloak phone claim | Verified phone and local binding | External staging credentials unavailable | BLOCKED / EXTERNAL |
| Phase 6 mock onboarding acceptance | One profile, one acceptance, retry replay, unseen terms refusal | `pytest -m acceptance tests/acceptance` — 2 passed | PASS / MOCK |

## Remaining blockers

- Product/Legal must record ID timing and company-evidence policy before 1A acceptance.
- Terms ownership and the authoritative terms-version policy remain OPEN in `docs/handover.md`.
- Real Keycloak bidder authentication and Africa’s Talking delivery remain external; local verification is MOCK only.

## UI handover

- Call `POST /api/v1/me/onboarding` after Keycloak returns a verified phone identity. Repeating it is safe.
- Send matching `displayed_terms_version_id` and `accept_terms_version_id`; handle `terms_changed` by refetching `/public/terms/current`.
- Use `onboarding_step` and masked profile fields to resume after refresh.
- Upload evidence to `POST /api/v1/me/documents` as multipart `file` plus `kind`; do not store raw ID values in browser storage.
