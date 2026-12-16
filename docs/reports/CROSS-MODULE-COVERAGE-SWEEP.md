# Cross module coverage sweep

## Security findings

The inspected boundaries are implemented and covered by typed routes or focused
service tests, but the evidence is not uniform. The current acceptance and
contract suites now pass against the local PostgreSQL 16 container. Real
Keycloak/Entra identity, SMS/email/bank providers, browser journeys, load
testing, and staging approval decisions remain outside this run and are not
claimed as complete.

No UI application was changed. No OTP is returned by the inspected current
routes. Sensitive consignor, audit, import, staff, and watchlist projections
are filtered by the relevant service/DTO boundary.

## Implementation and coverage inventory

| Area / requirement | Implementation evidence | Test evidence and classification | Result and remaining verification |
|---|---|---|---|
| Audit: auditor-only list and verify | `app/modules/audit/router.py`, `require_auditor_permission("audit.view")` | `tests/acceptance/test_phase16_content_controls.py`; `tests/test_r3a6_authorization.py` — current acceptance / contract regression | PASS / MOCK authorization fixture; REAL local PostgreSQL suite. A real Keycloak-linked auditor and export review remain NOT RUN. |
| Audit: redaction, sensitive exclusion, append-only verification | audit SQL projection and `audit.verify()` route; DTO/OpenAPI exclusions | `tests/test_openapi_contract.py`, `tests/test_r3a_contract.py` — contract regression | PASS / MOCK. Seeded append-only mutation and export visibility remain NOT RUN. |
| Staff auth: identity/session binding and DB-derived roles/yards | `app/core/deps.py`, `app/core/oidc.py`, `app/modules/auth_staff/service.py` | `tests/test_phase3_oidc.py` — historical regression; `tests/test_r3a6_authorization.py` — contract regression | PASS / MOCK for token validation and local binding. Real Keycloak/Entra browser session, revocation, logout, and cookie checks are EXTERNAL/NOT RUN. |
| Staff auth: revoked/expired, wrong issuer/realm/audience, no token leakage | `app/core/oidc.py`, production guards, Keycloak-mode dependency | `tests/test_phase3_oidc.py`, `tests/test_r3a_contract.py` — historical/contract regression | PASS / MOCK. Real provider and browser storage inspection remain NOT RUN. |
| Consignors: permission, commission terms, bank masking, deactivation | `app/modules/consignors/{router,service,repo,schemas}.py` | `tests/test_phase3.py::test_consignor_terms_bank_account_approvals_and_deactivation` — historical regression | Implemented / MOCK evidence. The run was covered by the 52-test acceptance fixture and contract checks; a fresh seeded two-yard API journey is NOT RUN. |
| Imports: CSV/XLSX parsing, limits, private-column removal, stable errors | `app/modules/imports/service.py`, `_parse_upload`, `check_batch` | `tests/acceptance/test_phase11_spreadsheet_import.py` — current acceptance | PASS / REAL local PostgreSQL fixture for suite; provider/storage and concurrent replay rehearsal NOT RUN. |
| Imports: duplicate detection, inline correction, replay-safe commit | `app/modules/imports/service.py::update_mapping`, `check_batch`, `commit_batch`; migration 010 boundary | `tests/test_phase3.py` import flow — historical regression; Task 11 report | PASS / MOCK/historical evidence. A seeded concurrent PostgreSQL replay is NOT RUN. |
| Staff: permissions, roles, yards, activation/deactivation, masking | `app/modules/staff/{router,service,repo,schemas}.py` | `tests/test_phase1.py`, `tests/test_phase3.py` — historical regression; R3A authorization suite | Implemented / MOCK. Real two-yard staff journey and Keycloak-linked role refresh are NOT RUN. |
| Watchlist: bidder ownership, add/list/remove, duplicate idempotency | `app/modules/watchlist/{router,service,repo}.py` | `tests/test_phase4.py::test_public_search_watchlist_and_visibility` — historical regression | Implemented / MOCK. Current acceptance lacks a dedicated watchlist test; real bidder identity and unpublished/withdrawn journey remain NOT RUN. |
| Watchlist: cross-bidder refusal and unpublished/withdrawn behavior | `watchlist.service.add_watchlist` validates the bidder and published state | historical Phase 4 test and service inspection | PARTIAL evidence: implementation present, dedicated current hardening acceptance missing. No product retention/notification policy was invented. |

## Phase inventory 1–23

| Phase | Requirement coverage | Current evidence | Classification / open gap |
|---|---|---|---|
| 1 | Packaging, pinned dependencies, PostgreSQL migration modes, readiness, CI, production guards | `TASK-01-*` reports and Compose files | PASS / MOCK setup evidence; GitHub execution and a fresh clean external checkout NOT RUN. |
| 2 | Envelope, errors, decimal strings, explicit DTOs, OpenAPI drift/status coverage | `TASK-02-final.md`; OpenAPI/R3A suites | PASS / REAL local PostgreSQL test fixture. External client/browser checks NOT RUN. |
| 3 | Keycloak staff issuer/audience/realm validation, immutable identity, DB roles/yards | `TASK-03-keycloak-staff-identity.md`; OIDC regression | PASS / MOCK; Entra tenant, MFA, first-login binding, and browser cookies EXTERNAL. |
| 4 | Keycloak bidder phone boundary, single-use/resend/attempt policy | `TASK-04-keycloak-bidder-phone-design.md`; provider source and realm config | PARTIAL / MOCK provider loads; identity-owner approval and real SMS are EXTERNAL. |
| 5 | Retry-safe onboarding, private evidence, exact terms transaction | `TASK-05-onboarding-terms.md`; Phase 6 acceptance | PASS / MOCK identity and policy; Product/Legal decisions and real Keycloak remain EXTERNAL. |
| 6 | Integrated 01–05 journey | `PHASE-06-tasks-01-05-acceptance.md`; acceptance suite | PASS / REAL local PostgreSQL with MOCK identity/policy; staging browser journey NOT RUN. |
| 7 | Actual-resource yard scope and cross-yard refusal | `TASK-07-yard-access.md`; Phase 7 acceptance | PASS / MOCK authorization fixture; real two-yard Keycloak journey NOT RUN. |
| 8 | Onsite mode is excluded from online bid/deposit paths | `TASK-08-onsite-auctions.md`; Phase 8 acceptance | PASS / MOCK; seeded worker/refusal rehearsal NOT RUN. |
| 9 | Published catalogue filters, masking, public media/PDF links | `TASK-09-published-catalogue.md`; Phase 9 acceptance | PASS / MOCK; browser and production CDN/PDF expiry NOT RUN. |
| 10 | Versioned, idempotent listing writes and maker/checker workflow | `TASK-10-listing-lifecycle.md`; Phase 10 acceptance | PASS / MOCK; concurrent PostgreSQL/browser rehearsal NOT RUN. |
| 11 | CSV/XLSX import, corrections, duplicate and replay safety | `TASK-11-spreadsheet-import.md`; Phase 11 acceptance | PASS / MOCK/current tests; concurrent seeded replay NOT RUN. |
| 12 | MIME/EXIF/capture revision/private media controls | `TASK-12-media-capture.md`; Phase 12 acceptance | PASS / MOCK; malware/video/CDN adapters and device testing EXTERNAL/NOT RUN. |
| 13 | Availability, capacity, booking idempotency, move/cancel | `TASK-13-booking-lifecycle.md`; Phase 13–15 acceptance | PASS / MOCK; PostgreSQL race and browser timezone journey NOT RUN. |
| 14 | Yard-scoped staff booking actions and stale versions | `TASK-14-staff-bookings.md`; Phase 13–15 acceptance | PASS / MOCK; Yard Operations policy and real two-yard journey EXTERNAL/NOT RUN. |
| 15 | Durable notification outbox, worker retry and provider acknowledgement | `TASK-15-booking-notifications.md`; Phase 13–15 acceptance | PASS / MOCK; real SMS/email acknowledgement NOT RUN. |
| 16 | Content publication, approvals, audit authorization/verification | `TASK-16-content-approval-audit.md`; Phase 16 acceptance | PASS / MOCK; real Keycloak identity, legal role, seeded approval/export journey NOT RUN. |
| 17 | CI, migrations/readiness, critical release path and explicit gates | `TASK-17-release-rehearsal.md`; Phase 17 acceptance | PASS / MOCK; GitHub, staging, browser and provider rehearsals NOT RUN. |
| 18 | Commit-before-dispatch, STK query/callback token, unknown outcomes | `TASK-18-provider-deposits.md`; Phase 18 acceptance | PASS / MOCK provider; local PostgreSQL migration REAL, provider sandbox NOT RUN. |
| 19 | Refund ownership/DTO/idempotent payout; bank maker-checker | `TASK-19-bank-refunds.md`; Phase 19 acceptance | PARTIAL / MOCK; seeded PostgreSQL exact-match and live settlement NOT RUN. |
| 20 | Authoritative balances/overdue state; controlled forfeiture | `TASK-20-settlement-forfeiture.md`; Phase 20 acceptance | PARTIAL / MOCK; forfeiture transitions require product decision, data journey NOT RUN. |
| 21 | Durable ordered SSE replay, bid controls, incident approval | `TASK-21-live-events-bids-incidents.md`; Phase 21 acceptance | PASS / MOCK; PostgreSQL concurrency, browser reconnect, and agreed load target NOT RUN. |
| 22 | Yard-bound one-time gate release, safe projection, reversal/reissue | `TASK-22-gate-release.md`; Phase 22 acceptance | PASS / MOCK; seeded concurrent scan and offline scanner policy NOT RUN/EXTERNAL. |
| 23 | Ledger reconciliation, immutable versioned statements, delivery outbox | `TASK-23-reports-statements.md`; Phase 23 acceptance | PASS / MOCK; seeded financial values, PDF/email delivery, audit export format NOT RUN/EXTERNAL. |

## Tests run

| Command | Observed result | Classification |
|---|---|---|
| `pytest -q -m acceptance tests/acceptance` | 52 passed | Current acceptance; REAL local PostgreSQL fixture with MOCK external integrations |
| `pytest -q tests/test_openapi_contract.py tests/test_r3a_contract.py tests/test_r3a6_authorization.py` | 22 passed | Contract/authorization regression; REAL local PostgreSQL fixture |
| `python -m compileall -q app tests/acceptance` | PASS | Static verification |
| `git diff --check` | PASS | Workspace hygiene; existing line-ending warnings only |
| `ruff check .` | 573 diagnostics after the safe first pass | Cleanup only; 102 diagnostics removed. Remaining findings are mainly FastAPI B008, DTO defaults, unused imports, broad exceptions, and the undefined `AdminMatch` name. |

## Cleanup findings

The safe first pass applied only mechanical readability cleanups: import
ordering, unused `noqa` removal, `__all__` ordering, UTC/deprecated syntax
modernization, redundant-return cleanup, and equivalent tuple-based
`startswith`/`endswith` checks. No FastAPI dependency declarations, exception
handling, DTO defaults, unused imports, or financial logic were changed.

The undefined `AdminMatch` diagnostic and the remaining unused/DTO findings are
recorded for a separate manual cleanup pass. The worktree already contains
extensive user changes, so no broad unsafe Ruff fixes were applied.

## Frontend/UI handover

The frontend must consume the existing endpoint contracts documented in
`docs/ui-handover.md`. The unresolved states relevant to this sweep are:
Keycloak session and phone-verification states, terms/policy decisions, import
row errors and replay, auditor-only output, and explicit watchlist 404/409
states. No UI application was edited.

