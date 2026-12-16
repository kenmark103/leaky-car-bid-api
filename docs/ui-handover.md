# UI handover

This file is maintained as backend phases change. It records only the UI work
required by the approved backend contract; UI applications are out of scope for
this implementation.

This is the canonical UI handover. Phase reports retain implementation evidence
and test results; they should link here instead of becoming a second source of
frontend instructions.

## Shared response contract

- Read JSON success payloads from `body.data`. Paginated payloads use
  `body.data.items` and `body.data.next_cursor`.
- Read failures from `body.error`; preserve `code`, `message`, `details`, and
  `request_id` for support diagnostics. Handle the documented `401`, `403`,
  `404`, `409`, `422`, `429`, and `5xx` states explicitly.
- Treat money and other decimal values as strings. Do not parse financial values
  through binary floating point or recompute authoritative totals in the
  browser.
- CSV, file, `204`, SSE, and provider-callback media types are explicit
  exceptions to the JSON success envelope.
- Never store access tokens, refresh tokens, OTPs, raw ID numbers, raw bank
  accounts, collector IDs, token hashes, storage keys, or private bidder fields
  in browser storage, URLs, logs, or normal UI output.

## Pending

- Audit UI must call `GET /api/v1/admin/audit` and
  `POST /api/v1/admin/audit/verify` only for auditor-authorized sessions. Treat
  verification `problems` as restricted audit state; do not render private
  values from normal audit rows. Export format and the real audit review remain
  unresolved. Evidence: `docs/reports/CROSS-MODULE-COVERAGE-SWEEP.md`.
- Staff management must use the current role/yard projections and treat an
  empty yard assignment as zero access. Role changes, deactivation, and
  cross-yard refusal require a fresh read; do not infer permissions from a
  cached token. Evidence: `app/modules/staff/` and the coverage sweep report.
- Consignor screens must display masked bank/contact fields and distinguish
  pending, approved, rejected, and deactivated states. Commission-term and bank
  activation actions require the backend approval contract; never display raw
  account numbers. Evidence: `app/modules/consignors/` and the coverage sweep
  report.
- Import screens must render stable per-row `error`/`duplicate` states, omit
  private source columns, and enable commit only after `/check`. Reuse the same
  commit request on retry; a concurrent replay rehearsal remains NOT RUN.
  Evidence: `docs/reports/TASK-11-spreadsheet-import.md`.
- Watchlist screens must use the bidder-scoped `/me/watchlist` routes. Treat
  duplicate add as idempotent, missing removal as an explicit not-found state,
  and unpublished/withdrawn lots as unavailable; never query another bidder's
  watchlist. A dedicated current hardening test and retention/notification
  policy remain open. Evidence: `app/modules/watchlist/` and the coverage sweep
  report.

- Keycloak staff callback, secure-session, logout, and error states remain
  pending. The application server owns PKCE and HttpOnly cookies; a successful
  `/auth/staff/me` call returns `200` with `data` containing current DB-derived
  roles and permissions. Handle authentication/authorization failures as the
  documented `401`/`403` error envelope. Evidence:
  `docs/reports/TASK-03-keycloak-staff-identity.md`.
- Keycloak bidder phone-verification states remain pending. The removed API
  routes `/auth/bidder/register`, `/auth/bidder/otp/*`, `/auth/bidder/refresh`,
  `/auth/bidder/logout`, and legacy staff login/session/MFA routes must not be
  called; use the Keycloak PKCE/application-session flow instead. Provider
  outage, cooldown, expired-code, wrong-code, number-edit, and recovery states
  must follow the approved Keycloak contract. Evidence:
  `docs/reports/TASK-04-keycloak-bidder-phone-design.md`.
- Product/Legal decisions are still needed for ID timing, company evidence,
  authoritative terms ownership, and the final bidder recovery/phone-change
  policy. These are documented in `docs/handover.md` and are not UI
  implementation blockers for the completed technical phases.

Each entry must include the endpoint, expected status/body, error codes, and the
phase report that proves the backend behavior.

## Phase 5 handover

- `POST /api/v1/me/onboarding` returns `200` with `data`; it creates or resumes
  the profile from the verified Keycloak identity. Repeating the request is
  safe; consume `onboarding_step` from the returned profile.
- Pass matching `displayed_terms_version_id` and `accept_terms_version_id`.
  On `409 terms_changed`, refetch `/api/v1/public/terms/current` and restart
  the acceptance step.
- `POST /api/v1/me/documents` returns `201` with masked metadata and an
  owner-scoped URL. Send multipart `file` plus `kind` (`national_id`,
  `passport`, `incorporation_certificate`, or `company_evidence`).

## Phase 7 handover

- Back-office listing and related-resource views are yard-scoped from the
  stored resource relationship. The UI must not trust a user-selected yard
  when opening a listing, media, document, approval, or booking. Treat the
  endpoint's forbidden response as an access decision; do not retry with a
  different URL `yard_id`. Admin and supervisor users may work across yards.

## Phase 8 handover

- Phase 8 is complete at the backend `MOCK` acceptance level. For public/admin
  auction and lot responses (`200`, `data.mode`), display the auction date,
  time, mode, and yard. `mode: "onsite"` is the safe default for 1A creation;
  onsite records are public showroom records, not online bidding sessions.
- When an onsite bidder attempts deposit or bid, handle `409` with
  `online_bidding_disabled` or `onsite_auction` as an expected product state:
  hide or disable the online actions and do not retry. Do not use the page
  clock to enable those actions.
- Evidence: `docs/reports/TASK-08-onsite-auctions.md` and
  `tests/acceptance/test_phase8_onsite_auction.py`. Final PostgreSQL worker and
  refusal rehearsal remains an environment/CI verification item.

## Phase 9 handover

- Use `/public/lots` for model, condition, yard, auction-date, year, category,
  and price-guide filters. Render the returned matching facets and preserve
  sort and pagination in the URL.
- `/public/lots/{lot_id}` returns signed public media and approved public PDF
  links only. Do not display reserve, consignor, private evidence, or storage
  keys, and treat a withdrawn/unpublished lot as the agreed not-found state.

## Task 11 handover

- Upload CSV or XLSX to `POST /api/v1/admin/imports`; the response contains the
  batch id, mapping, defaults, and row counts. Do not display or echo private
  source columns.
- Use `PUT /api/v1/admin/imports/{batch_id}/mapping` for corrections, then
  `POST /check`. Render each row’s `error` or `duplicate` status and errors;
  enable commit only after the batch is checked.
- `POST /api/v1/admin/imports/{batch_id}/commit` creates draft listings from
  ready rows. A repeated commit is safe and returns the recorded imported
  listings. `POST /abandon` is terminal for an unimported batch.
- Evidence: `docs/reports/TASK-11-spreadsheet-import.md`.

## Phase 10 handover

- Include `Idempotency-Key` when creating a listing draft. Retry the same
  request with the same key to replay the original draft; changed payload reuse
  returns `409 idempotency_conflict`.
- Send the returned `row_version` on edit, submit, review, publish, withdraw,
  and discard actions. On `409 stale_version`, reload the listing and discard
  the stale form rather than retrying it blindly.
- Render `blockers` and `permitted_actions` from the listing detail response;
  these are the backend workflow decision, not client-side guesses.

## Phase 12 handover

- Yard capture forms may send `capture_id` and `capture_revision`. Retry the
  same capture unchanged; a changed payload with the same ID is a conflict.
- Treat `409 stale_capture` as an offline-sync conflict requiring the device to
  refresh the latest shot. Do not overwrite a newer capture locally or on the
  server.
- Public vehicle pages receive processed/watermarked media and signed links;
  never construct URLs from storage keys or expose private/admin media.

## Task 13 handover

- Use `GET /public/yards/{yard_id}/viewings/availability` with `from_at`,
  `to_at`, and `kind` to render available slots.
- Create bookings through `POST /me/bookings` with an `Idempotency-Key`.
  Retries return the same booking result; changed-key payloads return
  `409 idempotency_conflict`.
- Use `POST /me/bookings/{booking_id}/move` with the current `row_version`.
  A refused/full/stale move must leave the original booking and selected lots
  unchanged. Bidder cancellation is `POST /me/bookings/{booking_id}/cancel`.
- Evidence: `docs/reports/TASK-13-booking-lifecycle.md`.

## Task 14 handover

- Staff uses `/admin/bookings` and the assignment, check-in, complete, no-show,
  undo-no-show, and cancellation actions.
- Treat `409 stale_version` as a reload-and-confirm state, not a retry with stale
  data. Do not expose bookings from another yard or retry using a different
  `yard_id`.
- Evidence: `docs/reports/TASK-14-staff-bookings.md`.

## Task 15 handover

- Confirmation and reminder messages are asynchronous. Display booking state
  from the booking endpoints; do not treat a queued notification as delivered.
- Notification status progresses through queued, delivered, or failed; failed
  delivery may be retried by the worker. Provider message IDs are backend
  evidence and need not be shown as booking identifiers.
- Evidence: `docs/reports/TASK-15-booking-notifications.md`.

## Task 16 handover

- Legal/content staff use `/admin/terms` and `/admin/faqs`; public clients use
  `/public/terms/current`, `/public/terms`, and `/public/faqs`. Render only
  published/effective public content.
- Settings publication requires an approved `approval_id`. Approval screens
  must show requester, independent decision-maker, bound values, status, and
  audit attribution; a requester must never approve their own request.
- Auditor screens use `/admin/audit` and `/admin/audit/verify`; treat audit
  output as restricted staff data and never expose private values in normal UI
  views. Evidence: `docs/reports/TASK-16-content-approval-audit.md`.

## Task 17 handover

- Release acceptance must exercise:
  `sign-in → create/import → capture → review → publish → catalogue → book → check-in → audit`.
- Keep provider and identity states visible as environment status, not fake
  success: real PostgreSQL 16, Keycloak, Entra/MFA, and SMS/provider checks are
  separate release gates. Evidence: `docs/reports/TASK-17-release-rehearsal.md`.

## Task 18 handover

- Deposit and sale payment-intent creation commits before provider dispatch. The
  initial response is pending; poll the payment-intent resource and render
  `created`, `dispatching`, and `pending` as awaiting provider confirmation.
- Render `succeeded` as cleared, `failed` as rejected, and `unknown` as an
  outcome requiring reconciliation. Never automatically resend an intent that
  reached `dispatching`, and block a new charge for the same obligation while
  the outcome is unknown.
- Provider callbacks must carry the per-intent callback token (query `token` or
  `X-Payment-Callback-Token`) and the signed provider header. Paybill uses the
  exact account reference returned by the intent. Evidence:
  `docs/reports/TASK-18-provider-deposits.md`.

## Task 19 handover

- `POST /api/v1/me/refunds` returns a complete `data` refund resource. Use its
  exact `due_by` timestamp and masked destination; never expose raw payment
  destinations.
- Admin payout retries must reuse the same `Idempotency-Key`. A replay returns
  the same payout attempt; an in-progress or uncertain attempt must not be
  retried blindly. Evidence: `docs/reports/TASK-19-bank-refunds.md`.

## Task 20 handover

- Sale responses now expose `instalments[]`, exact `due_at`/`status`,
  `amount_paid`, `amount_outstanding`, `paid_in_full_at`, and masked collector
  fields. Use these values instead of client-side payment arithmetic.
- `overdue` means the finance deadline passed without full payment. It does not
  mean forfeiture or re-auction has been approved. Evidence:
  `docs/reports/TASK-20-settlement-forfeiture.md`.

## Task 21 handover

- Live lot, auction, and bidder streams send an initial snapshot followed by
  ordered SSE updates. Persist the last received SSE `id` and send it back as
  `Last-Event-ID` on reconnect; the backend replays scoped events and filters
  duplicate queued events.
- Use bid refusal codes `price_changed`, `below_increment`, `deposit_full`,
  `deposit_insufficient`, `auction_paused`, and `auction_not_live` to render
  the appropriate refresh/disabled state. Do not treat a changed-price refusal
  as a transport failure.
- Incident pause/resume is staff-controlled. Resume requires the approved
  `resume_lots` request; display paused countdown state from the server snapshot,
  not a locally inferred clock. Evidence:
  `docs/reports/TASK-21-live-events-bids-incidents.md`.

## Task 22 handover

- Gate-pass responses include `sale_status`, exact `amount_outstanding`,
  collector name/last four only, validity, yard, and status. Raw collector IDs,
  token hashes, and private QR material are never returned.
- Scan succeeds only when the pass is active, within its validity window, for
  the actual sale yard, the collector ID matches, the observed plate matches,
  and the sale has no outstanding balance. Render `already_used`, `revoked`,
  `expired`, `id_mismatch`, `plate_mismatch`, `checks_missing`, and wrong-yard
  refusal as explicit states; do not retry blindly.
- A payment reversal can revoke an active pass. Reissue requires the approved
  maker/checker action, and the old QR must be refused. Offline scanner replay
  and wrong yard scanning remain explicit refusal states; offline scanner replay
  remains a product/operations decision. Evidence:
  `docs/reports/TASK-22-gate-release.md`.

## Task 23 handover

- Finance uses `/admin/reports/ledger-reconciliation` for authoritative debit,
  credit, payment, reversal, sale-due, and sale-outstanding totals. Do not
  derive financial truth from client-side CSV arithmetic.
- Consignor statements are versioned per consignor/auction. A sent statement is
  immutable; display its version and supersedes relationship, and show
  corrections as a new statement version.
- Statement delivery is asynchronous. Render queued/retrying/failed delivery
  states and only show delivered after the configured provider acknowledges the
  PDF/email. Evidence: `docs/reports/TASK-23-reports-statements.md`.
