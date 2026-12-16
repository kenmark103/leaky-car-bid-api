# LeakeyBid backend implementation plan

Status: draft for review

This plan follows the senior review in `LeakeyBid_Prioritized_Backend_Tasks.docx`.
The review is the product and delivery source of truth. The existing response
contract audit and phase reports are implementation evidence and migration input;
they do not override the review.

## 1. Non-negotiable scope

The first delivery is backend tasks 01–05 only:

1. Reproducible setup and release checks.
2. One enforced HTTP/OpenAPI contract.
3. Keycloak staff sign-in with the approved Entra broker arrangement.
4. Bidder phone verification owned by Keycloak.
5. Resumable onboarding, private documents, and exact terms consent.

The UI is out of scope. Each phase must record the UI handover required for the
new backend contract. Payments, live bidding, gate release, reporting, and tasks
06–23 remain outside this implementation wave.

No API-side OTP legacy path will be retained as a target architecture. Existing
FastAPI OTP code may be inspected for data and test requirements, but it will be
removed when the Keycloak flow is introduced. No API response, log, or trace may
contain an OTP.

## 2. Governing rules

- Work starts from the latest pushed remote commit on a new `tasks-01-05` branch.
  The current local response-contract work is preserved and selectively ported;
  nothing is discarded.
- Preflight must confirm `app/`, `db/`, and `pyproject.toml`. Otherwise stop.
- Write `docs/gap-report.md` before application edits.
- Execute phases in order and commit each phase or approved sub-step.
- Keep the existing layering: models, schemas, API, services, repositories.
- Do not invent tenants, keys, policies, limits, or product rules.
- Production must fail startup when required real settings are absent.
- Fake Entra/SMS integrations are allowed only in explicitly marked `MOCK`
  checks. Production must refuse fake providers.
- Do not claim a check passed unless it was run. Record `NOT RUN`, `MOCK`, or
  `REAL` beside every result.
- Every phase report starts with security findings, then changes, tests, evidence,
  blockers, and UI handover.
- The Keycloak SMS extension approach is proposed and reviewed before it is
  written. That approval is a hard gate.

## 3. Documentation operating model

Only these documents are required for normal implementation work:

- `docs/IMPLEMENTATION_PLAN.md` — this plan and phase gates.
- `docs/AGENTS.md` — working method and reporting rules.
- `docs/RULES.md` — active contract and safety rules.
- `docs/gap-report.md` — task 01–05 baseline, updated as evidence changes.
- `docs/reports/` — one report per completed phase or approved sub-step.
- `docs/ui-handover.md` — backend changes the UI must consume.
- `docs/handover.md` — values and verification steps required from the senior.

Historical response-contract reports, old phase files, and superseded plans are
local-only ignored material. They may be consulted from a retained local copy,
but they are not active instructions or part of the repository handover.

Stable architecture and decision material belongs under
`docs/reference/architecture/`. The attached senior review remains the external
source document and should not be duplicated into competing implementation files.

## 4. Phase sequence

### Phase 0 — Preserve work and establish the baseline

Purpose: make the starting point auditable before changing behavior.

Actions:

- Confirm the repository and branch state.
- Fetch remote state and create `tasks-01-05` from the latest pushed remote
  commit, preserving the current local branch and commits.
- Inventory the review requirements for tasks 01–05 as DONE, PARTIAL, MISSING,
  or EXTERNAL with file and line evidence.
- Record the current response-contract counts: migrated routes, `ok()` routes,
  fallback models, special routes, and OpenAPI artifact status.
- Record the current API OTP surface and tests that must be removed or replaced.

Exit gate:

- `docs/gap-report.md` exists and identifies every task requirement.
- No application behavior changed.
- The branch ancestry and preserved local work are recorded.

### Phase 1 — Reproducible setup: OPS-01, OPS-02, OPS-03, QA-01

Purpose: make a clean checkout installable and testable against PostgreSQL 16.

Actions:

- Fix setuptools package discovery for both repository packages without including
  unintended directories.
- Pin Python dependencies and Docker image versions to reviewed values.
- Define repeatable fresh and existing-database migration paths. If a migration
  runner is introduced, document ownership and ordering; do not silently treat a
  schema dump as a migration system.
- Add Keycloak to the development Compose topology with importable realm files.
- Keep the API on least-privilege database credentials; migrations and seeds use
  the owner path only.
- Add readiness checks for PostgreSQL, Keycloak, and API dependencies.
- Add CI for clean install, fresh migration, existing fixture migration,
  readiness, and the relevant test suite.
- Add production startup guards that reject development services, fake providers,
  placeholder secrets, and missing required identity settings.

Evidence:

- Clean `pip install .[dev]`.
- Fresh PostgreSQL 16 migration and seeded readiness check.
- Existing fixture migration.
- API running with the least-privilege role.
- `MOCK` labels for local Keycloak/SMS tests.

Exit gate: setup checks pass in a clean environment and the CI command is
reproducible without manual database edits.

### Phase 2 — HTTP contract completion: API-01, API-02

Purpose: finish the response-contract work already started.

Contract:

- JSON success responses use exactly `{"data": ...}`.
- Lists use `{"data": {"items": [], "next_cursor": null}}`.
- Errors use `{"error": {"code", "message", "details", "request_id"}}`.
- Decimal values are JSON strings everywhere.
- Error codes, field errors, pagination, status codes, and request IDs are stable.
- Health, provider callbacks, SSE, CSV, and file/204 responses are explicit
  exceptions with documented media types.

Actions:

- Replace JSON success `ok()` responses with ordinary FastAPI return values.
- Remove generic fallback response models from `app/api.py`.
- Add an explicit response model to every JSON operation.
- Validate each model against actual service/repository output; never drop fields
  merely to make validation pass.
- Preserve dynamic status codes, headers, idempotency behavior, and special media
  types.
- Complete the four existing migration batches from the audit, in order:
  B1 catalogue/settings/content/yards/approvals; B2 auctions/lots/live/listings;
  B3 consignors/statements/imports/documents/media; B4 bidder/admin financial,
  reporting, notification, and gate surfaces.
- Complete the authorization and sensitive-field contract tests while each batch
  is migrated.
- Regenerate `docs/openapi.json` only after the runtime contract is complete.
- Add CI drift failure when a fresh export differs from the committed artifact.

Exit gate:

- Zero JSON business routes use `ok()`.
- Zero generic fallback models remain.
- All JSON operations have explicit success and relevant error responses.
- Runtime payload tests cover 200, 201, 401, 403, 404, 409, 422, 429, and one
  representative 5xx.
- The checked-in OpenAPI export equals a fresh export.

### Phase 3 — Keycloak staff identity: AUTH-01, AUTH-02, AUTH-06

Purpose: replace API-owned staff authentication with the reviewed identity flow.

Actions:

- Provide separate importable staff and bidder realms and separate clients.
- Use Authorization Code with PKCE.
- Before implementation, document whether the server-side token exchange and
  secure application cookies belong in the API or an application server.
- Validate issuer, audience, signature, expiry, and realm. Reject wrong-realm
  tokens and unsafe redirects.
- Bind immutable `(issuer, subject)` identity to a local staff row.
- Resolve current roles and yards from the database per request.
- Preserve the `admin` to `administrator` UI mapping deliberately.
- Add empty Entra broker settings, disabled by default, and fail production
  startup when required production values are absent.
- Remove the API staff email-OTP/TOTP login path once Keycloak staff login is
  available; do not leave a legacy implementation in the target code.

Required external inputs: Entra tenant, MFA policy, first-login binding rules,
provider keys, and token/cookie placement decision.

Exit gate: local Keycloak staff sign-in works with `MOCK` MFA status, wrong realm
and wrong issuer are rejected, roles/yards are database-derived, and no browser
storage or application URL contains access or refresh tokens.

### Phase 4 — Keycloak bidder phone verification: AUTH-03, AUTH-04

Purpose: move bidder OTP ownership and security controls to Keycloak.

Actions:

- Remove FastAPI bidder OTP generation, verification, challenge persistence,
  `dev_code`, and response/test dependencies on API-issued codes.
- Define the Keycloak phone-verification flow and extension boundary.
- Propose the Africa's Talking provider extension, durable attempt/resend state,
  replica-safe rate limits, refusal counting, single-use consumption, and resend
  invalidation.
- Stop for approval before implementing the Keycloak SMS extension.
- Put the fake provider behind the same extension interface for tests, with codes
  available only through a test sink. Never return or log codes.
- Bind verified Keycloak identity/phone to the local bidder profile.

Exit gate: approved extension design, then `MOCK` Keycloak verification tests for
single use, resend invalidation, durable counters, provider outage, and safe
account-status behavior. Real provider verification remains blocked until the
senior supplies and verifies credentials.

### Phase 5 — Onboarding, terms, and private evidence: AUTH-05, TERMS-01, CONTENT-01

Purpose: make identity onboarding retry-safe and policy-driven.

Actions:

- Create exactly one profile per verified phone using a unique database rule and
  transaction-safe retry behavior.
- Support resumable individual and company onboarding.
- Stage identity/company documents in private storage with permission-checked
  access and no sensitive values in responses or logs.
- Check the displayed terms version inside the write transaction.
- Require fresh consent when the displayed version is superseded.
- Keep ID timing, company evidence, and deposit-boundary requirements as settings
  supplied by the product/legal owner; do not choose them in code.
- Add UI handover for resume state, terms version, masking, and document status.

Exit gate: successful retry leaves one profile and one acceptance, unseen terms
cannot be accepted, onboarding resumes after refresh, and policy-dependent ID
behavior is tested against the recorded external decision.

### Phase 6 — Integrated tasks 01–05 acceptance

Purpose: prove the complete backend path before UI sign-off.

Run the review’s controlled journey with:

- PostgreSQL 16.
- Keycloak staff and bidder realms.
- Separate staff creator, reviewer, clerk, no-yard staff user, and two-yard data.
- A new bidder and controlled phone destination.
- Real API contract with mocks clearly labelled.

Current hardening fixture (`MOCK`): a verified Keycloak-shaped bidder claim, the
seeded published terms version, deferred ID through 1A browsing/booking, and
private company evidence staged for later review. This proves technical
behavior only; it does not close real identity or Product/Legal gates.

Verify:

- Staff sign-in through the approved Entra/Keycloak arrangement or documented
  `MOCK` substitute.
- Bidder phone verification through Keycloak.
- One profile per verified phone.
- Exact terms consent and superseded-terms behavior.
- Response and OpenAPI contract equality.
- Cross-yard refusal, role removal, session expiry, provider outage, and safe
  sensitive-field behavior.

Current acceptance command: `pytest -m acceptance tests/acceptance`.

Release gate: every unresolved owner decision, missing UI screen, or unverified
external dependency is a named acceptance blocker. Do not mark tasks 01–05 done
until the blocker owner and verification method are recorded.

## 5. Required reports and evidence

Each phase report must include:

1. Security findings first.
2. Requirements addressed and requirements deferred.
3. Files changed and database migrations, if any.
4. Test names, command, expected status, observed status, and count.
5. Redacted request ID or database assertion.
6. `MOCK` versus `REAL` integration label.
7. Remaining blocker, owner, and verification method.
8. UI handover entries.

During hardening or acceptance phases, the report must identify the current
phase acceptance suite separately from historical build-phase regression tests.
Failures in intentionally retired routes or old build contracts are recorded as
stale/out-of-scope evidence and do not change the implementation target.

## 6. Explicit blockers owned outside this implementation

- Entra tenant and approved MFA policy.
- First-login identity binding rules.
- Africa's Talking/provider credentials and sender configuration.
- Keycloak SMS-extension approval.
- Terms version ownership and Legal approval.
- ID timing and company-evidence rules.
- Token/cookie placement decision if it changes the application boundary.

The implementation may use documented placeholders for these values, but it may
not invent them or claim the corresponding real integration passed.
