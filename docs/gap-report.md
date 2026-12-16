# Tasks 01–05 baseline gap report

Baseline branch: `tasks-01-05` from `origin/dev` at `769e447`.

Review source: `LeakeyBid_Prioritized_Backend_Tasks.docx` supplied by the
senior developer. Statuses are baseline findings only; they are not completion
claims.

## Current implementation status

The baseline findings below are retained for traceability. They do not describe
the current implementation state. Phase 1 (Task 01), Phase 2 (Task 02), Phase
5 (Task 05), Phase 7 (Task 07), and Phase 8 (Task 08) have implementation
reports and are complete at the documented `MOCK` or local-test level. Phase 3
and Phase 4 remain partially dependent on external identity/provider decisions
and real staging verification.

## Task 01 — Reproducible setup

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Package discovery supports `app` and `db` | MISSING | `pyproject.toml:1-24` has no setuptools package-find configuration | Clean install must be proven and package selection must be explicit. |
| Dependencies and images are pinned | MISSING | `pyproject.toml:6-19` uses `>=`; `docker-compose.yml:5` pins only PostgreSQL major version | Choose reviewed exact versions and record upgrade procedure. |
| Fresh and existing PostgreSQL 16 migrations | PARTIAL | `docker-compose.yml:5`; `db/LeakeyBid_schema.sql`; `db/seed/docker_init.sh` | No versioned migration runner or existing-fixture migration check is established. |
| Keycloak is reproducible with the API and PostgreSQL | MISSING | `docker-compose.yml` contains `db` and `api`, but no Keycloak service | Add importable staff/bidder realms and readiness dependency. |
| API uses least-privilege database credentials | PARTIAL | `docker-compose.yml:40-50`; `db/LeakeyBid_schema.sql:3425-3448` | Verify runtime pool selection and migration-only owner access. |
| Production rejects development services and fake keys | MISSING | `app/core/config.py:8,25,34`; `docker-compose.yml:37,56,64` default to dev/fake values | Add startup validation and explicit production tests. |
| CI installs, migrates, checks readiness | MISSING | No CI workflow is present in the repository baseline | Add a reproducible CI workflow and commands. |

### Task 01 current status

Task 01 is complete at the local/`MOCK` verification level. The implementation
adds explicit `app` package discovery, pinned Python dependencies and container
images, fresh/existing migration modes with checksums, PostgreSQL/Keycloak/API
Compose topology, production configuration guards, and a CI workflow. The
focused setup guard suite passes (`7 passed`) and Compose validation passes
locally. GitHub Actions execution and a fresh real PostgreSQL/Keycloak rehearsal
remain CI or environment verification items, not missing implementation work.

Evidence: `docs/reports/TASK-01-final.md`,
`docs/reports/TASK-01-packaging.md`, `docs/reports/TASK-01-migrations.md`,
`docs/reports/TASK-01-ci.md`.

## Task 02 — HTTP/OpenAPI contract

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| One success envelope | DONE | `app/core/http.py`, route inventory, and response-model tests | JSON business routes, including the provider callback, use `wrap()`; zero runtime `ok()` call sites remain. |
| One error envelope with request ID | PARTIAL | `app/core/http.py:51-59`; `app/main.py` exception handlers | Audit every protected route’s declared error responses and headers. |
| Explicit operation-specific response models | DONE / UNVERIFIED | `app/api.py`, `app/api_contracts/admin.py`, `tests/test_dto_hardening.py` | All 174 admin/yard JSON operations now map to field-level operation/family DTOs; PostgreSQL-backed execution remains to be rerun. |
| Decimal values as strings | PARTIAL | `app/core/http.py:11-24` serializes `Decimal` as fixed-point text | Prove the policy through every financial response model and runtime fixture. |
| Stable error codes, field errors, pagination, request ID | DONE | `app/core/errors.py`, `app/core/pagination.py`, `app/core/http.py`, `tests/test_task02_contract.py` | Runtime matrix now verifies the shared error body and request-ID header, including 429 details and 5xx handling. |
| OpenAPI declares errors and checked-in export cannot drift | DONE | `app/core/openapi.py`; `docs/openapi.json`; `tests/test_openapi_contract.py::test_checked_in_openapi_artifact_matches_fresh_export`; CI drift gate | 422 responses now replace FastAPI's default `HTTPValidationError` with `ErrorEnvelope` across the published contract. |
| Required status coverage | DONE / MOCK | `tests/test_task02_contract.py::test_required_error_statuses_have_real_error_payloads` | The ASGI runtime matrix covers 200, 201, 401, 403, 404, 409, 422, 429, and 500. Database-backed happy-path regression still depends on PostgreSQL CI/test readiness. |

## Task 03 — Keycloak staff sign-in

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Separate Keycloak staff/bidder realms and clients | DONE / MOCK | `infra/keycloak/realms/staff-realm.json`; `infra/keycloak/realms/bidder-realm.json`; `docker-compose.yml` | Real realm sign-in remains MOCK until a staff user is provisioned. |
| Authorization Code with PKCE and secure app session | PARTIAL | Realm clients enable public PKCE; `docs/reports/TASK-03-keycloak-staff-identity.md` records the application-server cookie boundary | Application-server callback/cookie implementation is external to this API. |
| Issuer, audience, signature, expiry, wrong-realm validation | DONE / MOCK | `app/core/oidc.py`; `tests/test_phase3_oidc.py` | Live Keycloak token exchange is not REAL-tested. |
| Immutable issuer+subject binding to staff row | DONE / MOCK | `db/LeakeyBid_schema.sql`; `db/extensions/006_staff_oidc_identity.sql`; `app/core/deps.py` | First-login binding rule remains external and explicit binding is required. |
| Current roles and yards loaded from DB | DONE / MOCK | `app/core/deps.py:current_staff` reloads roles and permissions per request | Live cross-yard Keycloak journey remains MOCK. |
| Entra broker placeholders and MFA policy | PARTIAL / EXTERNAL | `.env.example`; `app/core/config.py`; `docs/handover.md` | Tenant and MFA policy must be supplied and verified by the senior. |

## Task 04 — Bidder phone OTP

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| OTP belongs in Keycloak | PARTIAL / BLOCKED | `docs/reports/TASK-04-keycloak-bidder-phone-design.md`; bidder OIDC scaffolding is prepared; API-owned auth/OTP routes are removed | Identity-owner policy and the Keycloak extension are still required. |
| Single use and durable failed-attempt limits | PARTIAL / BLOCKED | Current `lb.verify_otp` is legacy; approved Keycloak design is documented | Reimplement and test in the approved Keycloak extension/provider boundary. |
| Resend invalidates older codes | MISSING / BLOCKED | `lb.issue_otp` does not invalidate older active challenges | Implement and test in Keycloak after approval. |
| No codes in responses, logs, or traces | DONE for active API / BLOCKED for Keycloak flow | Active API routes no longer generate or return codes; legacy DB functions are unreachable | Complete and test the Keycloak flow with a test-only sink. |
| Africa’s Talking Keycloak extension | MISSING / EXTERNAL | No extension exists; design and provider-specific placeholders are documented | Extension approach requires senior approval before implementation; provider credentials are external. |

## Task 05 — Onboarding and terms

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| One profile per verified phone and retry-safe onboarding | PARTIAL | `db/LeakeyBid_schema.sql:119-135,1786`; bidder registration in `app/modules/auth_bidder/service.py:41-56` | Move profile creation behind verified Keycloak identity and prove retry behavior. |
| Individual/company onboarding can resume | MISSING | Current registration collects initial profile/company fields in one API flow | Add explicit resumable state and tests. |
| Private document staging | PARTIAL | `db/LeakeyBid_schema.sql:425-450`; document modules exist | Verify private storage, ownership checks, masking, and no sensitive leakage. |
| Displayed terms checked inside write transaction | PARTIAL | `db/LeakeyBid_schema.sql:1357-1385`; bidding checks terms at `2430-2431` | Add onboarding acceptance transaction and unseen/superseded-version tests. |
| ID timing and company evidence policy | EXTERNAL | No approved policy is encoded in the baseline | Leave configurable; product/legal must supply and verify the decision. |

## Current local work preserved separately

The response-contract hardening work remains on the original local `dev` branch.
It is not discarded or merged into this baseline until Phase 2 selects and
ports the compatible commits. The current branch is the `tbgcollab` `origin/dev`
baseline requested by the review process.

## Baseline blockers historical

- Docker/PostgreSQL readiness is not claimed from this baseline.
- Keycloak, Entra, and Africa’s Talking are not real integrations yet.
- The Phase 1 CI and migration runner design must be implemented before setup can
  be marked complete.
- No API-side OTP implementation is acceptable as the final target.

These blockers describe the original baseline and should not be read as the
current Phase 8 status. Current unresolved external items are recorded in the
phase reports and `docs/handover.md`.

## Task 05 implementation update

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| One profile per verified phone and retry-safe onboarding | DONE / MOCK | Extension 008 and `POST /api/v1/me/onboarding` | Real Keycloak journey is external. |
| Individual/company onboarding can resume | DONE / MOCK | `lb.bidder_onboarding.step` and `onboarding_step` projection | Company evidence timing needs policy approval. |
| Private document staging | DONE / MOCK | Bidder-owned `/me/documents` with owner visibility | Malware/content scanning is external infrastructure work. |
| Displayed terms checked inside write transaction | DONE / MOCK | `lb.api_onboard_bidder` locks and validates the selected version | Terms owner must ratify the authoritative policy. |
| ID timing and company evidence policy | EXTERNAL / BLOCKED | No policy invented in code | Product/Legal decision required before 1A sign-off. |

## Task 07 — Protect the yard

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Staff yard membership is loaded and enforced per request | DONE / MOCK | `app/core/deps.py`; `tests/acceptance/test_phase7_yard_access.py` | Live two-yard Keycloak journey still needs seeded staff identities. |
| Listing reads and writes are scoped to the actual listing yard | DONE / MOCK | `app/modules/listings/service.py`; `app/modules/listings/repo.py` | Database-backed cross-yard acceptance should be rerun in CI. |
| Media, documents, and approvals follow their listing/reserve-change yard | DONE / MOCK | `app/modules/media/service.py`; `app/modules/documents/service.py`; `app/modules/approvals/service.py` | Confirm any future non-listing subject types receive an explicit scope rule. |
| Booking list, create, cancel, and reminder commands use the actual yard | DONE / MOCK | `app/modules/bookings/service.py`; `app/modules/bookings/repo.py`; `app/modules/bookings/router.py` | Live Keycloak staff journey remains external. |
| Product/Legal approvals from Phase 5 | EXTERNAL / BLOCKED | See Task 05 above | ID timing, company evidence, and terms ownership remain policy decisions; they do not block this technical yard-hardening phase. |

## Task 08 — Keep 1A onsite auctions out of the online engine

Phase 8 is complete at the implementation/`MOCK` acceptance level. The
remaining item is the documented PostgreSQL 16 worker and refusal rehearsal in
CI or a seeded staging environment.

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Auction mode is explicit and surfaced in the API | DONE / MOCK | `db/extensions/009_auction_mode.sql`; auction schemas/repositories/contracts | Fresh/existing PostgreSQL migration rehearsal remains required. |
| Onsite auctions remain publicly viewable with date/time/yard | DONE / MOCK | Public auction and lot projections retain published onsite records and expose `mode` | UI staging clock journey remains external. |
| Scheduler cannot transition onsite auctions to online live | DONE / MOCK | `onsite_online_open_guard` database trigger | Run the real worker/scheduler against a seeded onsite auction. |
| Deposit and bid paths refuse onsite auctions | DONE / MOCK | Service checks plus database triggers on `deposits` and `bids` | Real PostgreSQL refusal assertion remains to be run in CI. |
| Online auctions remain available by explicit opt-in | DONE / MOCK | `AuctionCreate.mode = "online"` | Product must confirm when online mode is enabled beyond 1A. |

## Task 09 — Serve the published catalogue

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Published-only catalogue visibility and withdrawn exclusion | DONE / MOCK | `app/modules/lots/repo.py::public_search` and public detail query | Browser rehearsal against the approved staging seed remains. |
| Agreed filters: model, condition, yard, auction date, and true price guide | DONE / MOCK | `/public/lots` date-range parameters and price-guide predicates | Product may refine facet labels without changing server filtering. |
| Matching facets and stable sorting/pagination | DONE / MOCK | `facets` page metadata, four sort modes, cursor/page contract | Large-catalogue query-plan review remains before production scale. |
| Public media and approved PDF links | DONE / MOCK | Signed media URLs and public, signed PDF document projection | Storage/CDN expiry and PDF approval workflow remain infrastructure/UI handoff. |
| Reserve, consignor, and private evidence masking | DONE / MOCK | `PublicLot` and `PublicDocumentLink` DTOs plus public SQL projections | Add a redacted browser snapshot to the final 1A rehearsal. |

## Task 11 — Spreadsheet import

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| CSV/XLSX parsing and row validation | DONE / MOCK | `app/modules/imports/service.py`; `tests/acceptance/test_phase11_spreadsheet_import.py` | PostgreSQL-backed API journey remains to be rerun. |
| Private-column removal | DONE / MOCK | `_strip_private_columns()` before `import_rows.raw` persistence | Confirm the product’s complete private-column vocabulary. |
| Duplicate detection and row corrections | DONE / MOCK | `check_batch`, `update_mapping`, row status/error fields | Seeded duplicate journey should be rerun in CI. |
| Replay-safe import commit | DONE / MOCK | Task 10 listing-create idempotency key plus imported-batch replay path | Real concurrent replay remains unverified. |

## Task 10 — Make listing writes versioned and retry-safe

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Draft creation is idempotent and conflicting key reuse is refused | DONE / MOCK | `010_listing_create_idempotency.sql`; listing create route/service | PostgreSQL existing-mode migration rehearsal remains. |
| Edits and lifecycle transitions use row versions | DONE / MOCK | Listing update, submit, review, publish, withdraw, and discard paths | Browser stale-tab rehearsal remains. |
| Validation blockers and permitted actions are returned | DONE / MOCK | Listing detail workflow metadata and `AdminListing` DTO | UI must render the agreed action labels. |
| Missing-shot approval is bound to the reviewed listing | DONE / MOCK | Existing approval consumption plus versioned publish transition | Seeded maker/checker publish rehearsal remains. |
| Stale writes preserve the current row | DONE / MOCK | Atomic `WHERE row_version = :v` updates and acceptance checks | Run concurrent PostgreSQL writer test in CI. |

## Task 12 — Safe media and offline capture

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| File type, size, EXIF, and storage validation | DONE / MOCK | `app/modules/media/service.py` content signatures, size limits, EXIF stripping | Production malware/video scanning and transcoding provider remain external. |
| Capture retry is idempotent | DONE / MOCK | `capture_id`, content hash comparison, migration 012, focused tests | PostgreSQL concurrent replay rehearsal remains. |
| Older offline revisions cannot supersede newer captures | DONE / MOCK | `capture_revision` and database guard trigger | Seeded offline reconnect journey remains. |
| Public delivery exposes processed watermarked media only | DONE / MOCK | Public media query and signed URL projection | CDN expiry/refresh behavior remains infrastructure work. |
| Yard and private media authorization | DONE / MOCK | Existing actual-resource yard check reused by all media mutations | Real two-device wrong-yard browser test remains. |

## Task 13 — Viewing availability and booking lifecycle

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Availability, capacity-safe booking, move, and cancellation | DONE / MOCK | `app/modules/bookings/`; migration 013; `TASK-13-booking-lifecycle.md` | PostgreSQL capacity race and Nairobi-time browser journey remain. |
| Retry-safe booking creation | DONE / MOCK | Booking idempotency table and focused acceptance test | Concurrent PostgreSQL replay remains unverified. |

## Task 14 — Staff booking list and clerk actions

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Staff booking list and clerk actions | DONE / MOCK | Assignment, check-in, complete, no-show, undo-no-show routes with yard/version checks; `TASK-14-staff-bookings.md` | Yard Operations must confirm no-show and assignment policy. |
| Stale-write and cross-yard protection | DONE / MOCK | Row-version mutations and authorization regression suite | Real two-yard browser journey remains. |

## Task 15 — Booking notifications

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Durable confirmation/reminder notifications | DONE / MOCK | `app/modules/notifications/service.py`; booking outbox trigger; `TASK-15-booking-notifications.md` | Real SMS/email acknowledgement and restart rehearsal remain. |
| Retry-safe provider delivery | DONE / MOCK | Provider references, failed status, attempt limit, `SKIP LOCKED` worker claim | Provider sandbox and delivery-latency verification remain. |

## Task 16 — Content, approval, and audit controls

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Legal content publication and effective public versions | DONE / MOCK | Content routes/services and `TASK-16-content-approval-audit.md` | Legal role and real Keycloak identity rehearsal remain. |
| Settings approval binding and maker-checker controls | DONE / MOCK | Settings publication, approval service, focused acceptance tests | Seeded PostgreSQL approval journey remains. |
| Auditor-only audit visibility and verification | DONE / MOCK | `/admin/audit`, auditor dependency, audit regression suite | Real audit export/review remains. |

## Task 17 — Mocks-off release rehearsal

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| CI and migration/readiness release path | DONE / MOCK | `.github/workflows/ci.yml`, `TASK-17-release-rehearsal.md` | GitHub execution and PostgreSQL 16 rehearsal remain. |
| Critical 1A journey and external gates named | DONE / MOCK | Release report and UI handover | Real Keycloak, Entra/MFA, provider, and browser journey remain. |

## Task 18 — Provider-backed deposit payments

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Commit payment intent before provider dispatch | DONE / MOCK | `015_payment_dispatch_outbox.sql`; deposit/sale services return the committed intent and worker claims `dispatching` in its own transaction | REAL provider dispatch and PostgreSQL crash rehearsal remain. |
| Verified STK query, paybill, callbacks, uncertain outcomes, no double charge | DONE / MOCK | Provider `stk_query`, per-intent callback token, signed paybill handler, unknown-obligation guard, and idempotent ledger functions | Daraja sandbox query/callback verification remains external. |

## Task 19 — Bank matching and refunds

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Complete bidder refund response and ownership boundary | DONE / MOCK | Refund service/repository and `test_phase19_refund_contract.py` | PostgreSQL-backed API journey remains. |
| Replay-safe payout attempt and one ledger effect | DONE / MOCK | Shared idempotency store plus existing DB one-live-payout/journal rules | Live provider settlement/replay remains NOT RUN. |
| Bank statement exact-match and independent maker-checker settlement | PARTIAL | Existing statement/match/approval schema; `TASK-19-bank-refunds.md` | Run seeded PostgreSQL mismatch, unknown, overdue, and approval journey. |

## Task 20 — Settlement and forfeiture

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Authoritative due windows, paid/outstanding totals, and collector fields | DONE / MOCK | Sale read model and `014_task20_settlement_read_model.sql` | PostgreSQL migration and ledger integration rehearsal remain. |
| Mark overdue balances without unsafe automatic forfeiture | DONE / MOCK | Worker `mark_overdue_sale_instalments`; focused acceptance tests | Worker run against PostgreSQL 16 remains. |
| Controlled default, re-auction, approved forfeiture, reversal/late payment | PARTIAL / DECISION REQUIRED | Existing approval/forfeiture schema; no automatic endpoint invented | Product must approve exact status transitions and exception policy. |

## Task 21 — Live events, bids, and incident controls

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Ordered, resumable live events with scoped public state | DONE / MOCK | `016_live_event_replay.sql`; durable event IDs; `Last-Event-ID` replay in `app/modules/live/service.py` | PostgreSQL reconnect/replay rehearsal remains. |
| Bid ordering, idempotency, anti-sniping, and stable refusals | DONE / MOCK | `lb.place_bid`; bid acceptance path; `test_phase21_live_controls.py` | Concurrent PostgreSQL and two-browser journey remains. |
| Pause/resume incident controls and approval binding | DONE / MOCK | `lb.pause_auction`, `lb.resume_auction`; incident routes and approval consumption | Real maker/approver live-control rehearsal remains. |
| Peak fan-out and p95 under agreed load | NOT RUN | No agreed peak or staging load result is available | Product/Operations must provide peak target and load environment. |

## Task 22 — Gate pass scanning and one-time release

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Sale-yard binding and permitted owner/staff retrieval | DONE / MOCK | Gate routes, yard authorization, and migration 017 sale-yard trigger | PostgreSQL two-yard rehearsal remains. |
| Cleared reconciliation, collector/plate checks, and safe projections | DONE / MOCK | `lb.use_gate_pass`; gate DTO now exposes masked collector fields and outstanding amount | Seeded payment/reversal journey remains. |
| One successful release and revocation/reissue trail | DONE / MOCK | One-live-pass index, sale lock, used-state transition, reversal revocation, approval-bound reissue | Concurrent scan and old-QR rehearsal remain. |
| Offline scanner and release behavior under reconnect | PARTIAL | Scan records include device/online fields and refusal states; current endpoint is online-only | Product/Operations must confirm offline capture/replay protocol before it is implemented. |

## Task 23 — Reconciled reports and consignor statements

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Reports foot to ledger, payments, reversals, and sale balances | DONE / MOCK | `/admin/reports/ledger-reconciliation`; `lb.ledger_reconciliation()` | Seeded financial-value comparison remains. |
| Statements are versioned and sent statements immutable | DONE / MOCK | Advisory version lock; migration 018 immutability trigger | PostgreSQL correction/version journey remains. |
| Statement delivery uses durable retry handoff | DONE / MOCK | `statement_delivery_outbox`; worker `SKIP LOCKED` queue | PDF renderer, email provider, and inbox acknowledgement are external/not run. |
| Restricted private downloads and audit export | PARTIAL | Auditor-scoped audit routes and private document storage exist | Product must confirm final audit export format and PDF delivery adapter. |

## Coverage sweep additions

| Scope | Status | Evidence | Remaining gap |
|---|---|---|---|
| Audit module | PASS / MOCK | `app/modules/audit/router.py`, Phase 16 acceptance, OpenAPI/R3A authorization regressions | Real Keycloak-linked auditor, append-only database mutation proof, and export review remain NOT RUN. |
| Auth staff module | PASS / MOCK | `app/modules/auth_staff/`, OIDC regression and R3A contract suites | Real Keycloak/Entra tenant, MFA, browser cookies, logout, revocation, and wrong-realm staging checks remain EXTERNAL/NOT RUN. |
| Consignors module | PASS / MOCK | `app/modules/consignors/`, historical Phase 3 ownership/terms/bank/deactivation flow | Fresh seeded two-yard acceptance and real staff identity remain NOT RUN. |
| Imports module | PASS / MOCK | `app/modules/imports/`, Phase 11 acceptance, Task 11 report | Concurrent PostgreSQL replay and final private-column vocabulary confirmation remain NOT RUN. |
| Staff module | PASS / MOCK | `app/modules/staff/`, historical role/yard/deactivation tests and R3A authorization suite | Real two-yard Keycloak journey remains NOT RUN. |
| Watchlist module | PARTIAL / MOCK | `app/modules/watchlist/`, historical Phase 4 ownership/idempotency/visibility flow | Dedicated current hardening acceptance is missing; real bidder identity and retention/notification policy remain NOT RUN/EXTERNAL. |
| Phase 1–6 confirmation | PASS / MOCK + REAL local DB | `docs/reports/PHASE-01-06-CONFIRMATION.md`; 52 current acceptance tests; 22 contract regressions | Entra, Keycloak phone flow, provider delivery, Product/Legal decisions, and browser rehearsal remain external gates. |

The full evidence matrix and test classifications are in
`docs/reports/CROSS-MODULE-COVERAGE-SWEEP.md`.
