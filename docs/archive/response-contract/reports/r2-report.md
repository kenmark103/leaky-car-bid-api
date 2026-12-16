# R2 response-contract migration report

## A. Findings summary

1. Bidder authentication and migrated `/me` JSON routes now return `{"data": ...}` through `wrap()`.
2. Migrated routes declare typed Pydantic response models, so FastAPI validates and filters successful JSON responses.
3. The custom `ok()`/`LBJSONResponse` path remains only on out-of-scope admin, staff, yard, hook, and stream/file paths.
4. Deposit creation and bank-transfer claim were composite service results; dedicated response models were required.
5. Replay-sensitive writes preserve 201 for a new operation and 200 for an idempotent replay using injected `Response`.
6. Public auth operations document only the public 404/422 error set; `/me` operations document 401/403/404/409/422.
7. Bidder operations expose `BearerBidder`; staff/admin and yard/gate operations retain `BearerStaff`.
8. Decimal response fields remain typed as `Decimal` and serialize as JSON strings through Pydantic/FastAPI.
9. Gate tokens are generated as raw one-time values, stored as SHA-256 hashes, and are not returned by bidder pass listings.
10. Full verification finished at 55 passing tests; the pre-existing audit document remains untracked and unchanged.

## B. Evidence

### B1. Helper and serialization evidence

- `app/core/http.py:64-75` defines `LBJSONResponse`, `json_default()`, and `ok()`.
- `app/core/http.py:77-79` defines `wrap(data) -> {"data": data}`.
- `app/core/http.py:92` defines `error_response()` and `error_body()` at `app/core/http.py:82-90`.
- `json_default()` converts `Decimal` with `format(value, "f")`, UUID with `str()`, date/time with `isoformat()`, enums with `.value`, and binary values to `"[binary]"` (`app/core/http.py:44-61`).
- Migrated JSON routes return dictionaries from `wrap()`, allowing FastAPI response-model serialization. Decimal fields are represented as strings in JSON by Pydantic's decimal serializer; the old custom encoder remains relevant for unmigrated `ok()` routes.

### B2. Runtime shape

The existing phase tests were migrated to use the strict helper in `tests/utils.py:71-74`, which asserts `set(body) == {"data"}`. Representative runtime contracts exercised by the suite include:

| Route family | Representative result | Shape observed |
|---|---|---|
| Public | `GET /api/v1/public/settings/versions` | `{"data": {"items": [...], "next_cursor": null}}` |
| Bidder auth | `POST /api/v1/auth/bidder/otp/verify` | `{"data": {"access_token": ..., "refresh_token": ..., "token_type": "bearer", "bidder": ...}}` |
| Me | `GET /api/v1/me/profile` | `{"data": {"id": ..., "bidder_number": ..., ...}}` |
| Me list | `GET /api/v1/me/bids` | `{"data": {"items": [...], "next_cursor": null, ...}}` |
| 201 write | `POST /api/v1/me/deposits` | `{"data": {"replayed": false, "deposit": ..., "payment_intent": ..., "stk_push": ...}}` |

The current migrated wire shape is wrapped. The health endpoint remains a separate unwrapped `HealthResponse`, and hooks/streams/files are intentionally outside this JSON envelope.

### B3. Route and model inventory

Migrated route modules and their typed response models:

| Module | Migrated paths | Response models |
|---|---|---|
| `auth_bidder/router.py` | auth bidder, profile, devices | `RegisterResponse`, `OtpResponse`, `AuthResponse`, `TokenResponse`, `ActionResponse`, `ProfileResponse`, `DeviceListResponse` |
| `bidders/router.py` | data requests | `DataRequestResponse`, `DataRequestListResponse` |
| `content/router.py` | terms acceptance | `TermsAcceptanceResponse`, `TermsAcceptanceListResponse` |
| `documents/router.py` | bidder documents | `DocumentListResponse` |
| `watchlist/router.py` | watchlist CRUD | `WatchlistResponse`, `WatchlistListResponse`, `ActionResponse` |
| `notifications/router.py` | bidder notifications | `NotificationListResponse` |
| `bidding/router.py` | bids and eligibility | `BidResponse`, `EligibilityResponse`, `BidListResponse` |
| `deposits/router.py` | bidder deposits and M-Pesa retry | `DepositResponse`, `DepositListResponse`, `DepositCreationResponse`, `MpesaIntentResponse` |
| `payments/router.py` | intents, payments, bank transfers | `PaymentIntent*`, `Payment*`, `BankTransfer*`, `BankTransferClaimResponse` |
| `refunds/router.py` | bidder refund creation | `RefundResponse` |
| `sales/router.py` | sales and sale payment intent | `Sale*`, `SalePaymentIntentResponse` |
| `bookings/router.py` | bidder bookings | `BookingResponse`, `BookingListResponse` |
| `gate/router.py` | bidder gate-pass list | `GatePassListResponse` |

No migrated route lacks a declared `response_model`. The focused OpenAPI tests also verify a non-empty success schema and no `HTTPValidationError`/`SuccessEnvelope` placeholder for migrated JSON operations.

### B4. Service/model compatibility findings

- `app/modules/deposits/service.py:39-45` returns deposit detail rows with typed holds, payment intents, and payments. `DepositHold`, `DepositPaymentIntent`, and `DepositPayment` now describe those subcollections instead of `list[dict]`.
- `app/modules/bidding/service.py:145-165` returns a four-field lot summary. `BidLotSummary` replaces the previous unconstrained `ApiModel` field.
- `app/modules/deposits/service.py:199-204` returns a composite deposit result; `DepositCreation` now models `deposit`, `payment_intent`, `stk_push`, and `replayed`.
- `app/modules/payments/service.py:113-181` returns a composite bank-transfer claim; `BankTransferClaimResponse` models `bank_transfer`, `payment_intent`, and `replayed`.
- FastAPI runtime tests found and corrected these mismatches, plus `funded`/`available` deposit balance fields, `watcher_count`, `removed`, and `below_reserve`.

### B5. Exclusions

The following remain intentionally un-migrated in R2:

- `GET /api/v1/me/stream`: `text/event-stream`; not a JSON envelope.
- `POST /api/v1/hooks/mpesa`: provider-defined JSON reply; it retains `HookResponse` and provider behavior.
- CSV export routes: `text/csv` file responses.
- Gate-pass QR: `application/json` is still an admin operation and is not part of the bidder `/me` migration; its payload is a QR-oriented provider/client artifact.
- 204/file routes, staff auth, admin, yard, gate scan, and other out-of-scope operations remain on the existing path.

## C. Risks and compatibility impact

- Existing clients that read top-level fields from migrated responses must move to `body.data`; this is a deliberate wire-contract change.
- Clients that relied on ignored extra fields must use the typed fields now exposed by response models. FastAPI filtering is now active.
- Composite deposit and bank-transfer responses are now explicit and stable, but clients should not infer that the top-level object is itself a deposit or transfer row.
- The response status for replay-sensitive writes remains dynamic: a first request is 201 and a replay is 200. Clients should accept both.
- The custom `ok()` route family is still not response-model validated. R3 should migrate remaining JSON surfaces or explicitly document them as legacy.
- Decimal JSON remains quoted (for example `"25000.00"`); clients must not require JSON numeric tokens for money.

## D. Ordered change plan and completed commits

### D1. R2.0 — baseline and envelope preparation

- Commit: `23f3d93 R2.0 prepare bidder contract migration`.
- Files: `.env.test`, `app/core/http.py`, public routers, `tests/utils.py`, `tests/test_r1_contract.py`.
- Change: test JWT secret length, strict envelope helper, public/me error maps, settings-version runtime coverage, route-aware no-`ok()` check.
- Verify: focused contract suite passed.
- Rollback: revert the single commit; no database changes.

### D2. R2.1 — bidder contracts

- Commit: `5686368 R2.1 tighten bidder response contracts`.
- Files: `app/api_contracts/bidder.py`, `tests/test_r1_contract.py`.
- Change: typed bid lot, deposit subcollections, composite models, and proven literals.
- Verify: contract tests passed.
- Rollback: revert the single commit.

### D3. R2.2 — auth/profile/devices

- Commit: `92083b6 R2.2 migrate bidder auth responses`.
- Files: `app/modules/auth_bidder/router.py`, `tests/utils.py`, `tests/test_phase1.py`.
- Change: `wrap()`, response models, public/me error maps, decorator status 201, auth security assertions.
- Verify: phases 1–2 passed.
- Rollback: revert the single commit; token extraction and token issuance logic were not changed.

### D4. R2.3a/b/c — `/me` migration groups

- Commits: `1808a04`, `a61f295`, `b85abeb` (profile-adjacent), `f41bb89` (bids/money), and `e712ee2` (sales/bookings/gate list).
- Change: wrapped typed responses, ME error maps, replay status injection, and tests updated to the new contract.
- Verify: migrated phases passed; full suite later passed.
- Rollback: revert the relevant group commit(s); no schema or dependency changes.

### D5. R2.5 — OpenAPI hardening

- Commit: `c26c53b R2.5 harden bidder OpenAPI contracts`.
- Files: `app/core/openapi.py`, `tests/test_openapi_contract.py`.
- Change: public operations no longer receive the generic 409 added by the customizer; tests enforce typed success, security, and error behavior.
- Verify: OpenAPI-focused tests passed.
- Rollback: revert the single commit.

## E. Errors and security

### E1. Error handlers and shapes

Handlers are registered in `app/main.py:77-101` for `DomainError`, request validation, Starlette HTTP errors, database errors, and unexpected exceptions. They all call `error_response()` and therefore return:

```json
{"error":{"code":"...","message":"...","details":{},"request_id":"..."}}
```

The OpenAPI customizer uses `ErrorEnvelope` (`app/core/openapi.py:105-121`). Migrated operations no longer advertise `HTTPValidationError`; runtime validation errors are mapped to the error envelope.

### E2. Bid/deposit/payment/refund mappings observed

| Business condition | Observed code | Status | Evidence |
|---|---|---:|---|
| Lot closed / bid after close | `lot_closed` | 200 bid-result rejection; 404/409 where the service rejects the resource/state | `app/modules/bidding/service.py:18-32, 75-80, 141-160` |
| Not eligible | `not_eligible` or a more specific reason such as `deposit_missing` | 200 bid-result rejection; 403 for account authorization failures | `app/modules/bidding/service.py:43-73, 141-160` |
| Below increment | `below_increment` | 200 bid-result rejection | DB reject reason at `db/LeakeyBid_schema.sql:649-650`; service reason map |
| Duplicate/idempotent request | `already_exists` for active conflicts; `replayed: true` with 200 for safe replay | 409 or 200 | `app/core/errors.py:98-123`; deposit/payment services |
| Outbid | `outbid` is the resulting hold/bid outcome, not a thrown API error | 200 list/result state | `app/modules/bidding/service.py:162-175`; DB hold states at `db/LeakeyBid_schema.sql:732-739` |
| Deposit/payment/refund invalid state | `invalid_state`, `amount_mismatch`, `invalid_reference`, or mapped DB code | 409/422 | deposits/payments services and `app/core/errors.py:98-123` |

The requested three bid error test cases were not changed into thrown errors because the current implementation intentionally returns a rejected bid result with HTTP 200. This is recorded rather than silently changing behavior.

### E3. Authentication and OpenAPI security

- Bidder auth is enforced by `current_bidder` (`app/core/deps.py:85-101`) and the JWT checks in `app/core/security.py:65-73`.
- Staff/admin authorization uses `require_permission()` (`app/core/deps.py:170-191`) and `require_any_permission()`.
- Migrated `/me/*` operations have `security: [{"BearerBidder": []}]`; staff/admin and yard/gate operations use `BearerStaff` through `app/core/openapi.py:128-139`.
- Public auth endpoints intentionally have `security: []`. They are registration, OTP, refresh, and logout endpoints; logout keeps its optional bearer-token extraction behavior.

## F. Money and typing

All audited bidder/public response amount fields are `Decimal` rather than `float`: bids, opening/high/minimum bids, deposits, payment intents, payments, bank transfers, refunds, sales, and deposit tiers (`app/api_contracts/bidder.py:90-317`, `app/api_contracts/public.py:58-349`). Runtime tests verify serialized money is a string.

Proven literals added in R2 include token type, OTP next step, bid status/reason code, auction/lot status, deposit/hold status, payment-intent method/status/purpose, bank-transfer status, refund method/status, booking values, notification channel/status, document kind/visibility, and gate-pass status. `Document.owner_type`, several free-form domain labels, and query filters remain strings where the database or service contract is not sufficiently uniform; those are deferred rather than guessed.

Path IDs in the response models are UUID where the database columns are UUID. Some route parameters remain `str` because service code performs explicit UUID validation and returns domain-specific 404/422 errors; converting those parameters is deferred to avoid changing error behavior.

## G. Sensitive fields and gate-token review

Sensitive fields identified as non-API fields include `id_number_enc`, `id_number_hash`, `collector_id_hash`, `qr_token_hash`, `source_account_enc`, `raw_provider_payload`/raw provider JSON, idempotency keys, storage keys, SHA-256 values, and OTP/secrets. Payment views remove encrypted/hash/raw/idempotency fields in `app/modules/payments/views.py:8-24`; public/media views and bidder profile contracts similarly omit them. Auth tests assert that bidder registration, token, and profile responses do not contain identity encryption/hash fields.

Gate findings (report-only, no behavior change):

- `app/modules/gate/repo.py:5-10` generates the raw issue token and hashes it before calling `lb.issue_gate_pass`.
- `app/modules/gate/repo.py:31-34` lists bidder passes without `qr_token_hash` or `token`.
- `app/modules/gate/repo.py:39-44` reads the hash internally; reissue returns the raw token once (`app/modules/gate/service.py:24-31`).
- `app/api_contracts/bidder.py:369-382` has an optional token only on the general `GatePass` model; the bidder list query does not supply it.
- Recommendation: keep the hash-only database storage, return the raw token only on issue/reissue, use a dedicated issuance response that makes one-time availability explicit, and keep list/detail/QR responses free of raw tokens and hashes. The current QR payload is code-based (`app/modules/gate/service.py:16-20`), so a future QR decision must specify whether scanners use the raw token or the code before changing behavior.

## H. Tests and coverage

- Full suite: `55 passed`.
- OpenAPI contract tests: `16 passed` when run with the full focused pair; the standalone OpenAPI file has 10 tests.
- Runtime coverage now includes public, bidder auth, profile, devices, terms, documents, watchlist, notifications, bids, eligibility, deposits, M-Pesa callback interaction, bank transfer replay, payments, sales, bookings, and gate-pass listing.
- Replay tests exercise both 201-new and 200-replayed behavior for deposits, M-Pesa retry/payment flows, bank transfer claims, watchlist, and sale payment intents where fixtures cover them.
- Sensitive-field assertions cover bidder auth/profile and public/media/payment views.
- Contract tests enforce non-empty success schemas, operation-specific refs, `BearerBidder`/`BearerStaff`, no `HTTPValidationError` on migrated operations, no generic `SuccessEnvelope`, and no sensitive field markers in OpenAPI.

Recommended next tests are a generated-operation loop over every migrated path with a fixture payload, explicit 403/404/409/422 error-envelope assertions for each domain family, and a dedicated gate issuance test proving raw-token one-time return semantics.

## I. Open questions and deferred work

1. Should rejected bids remain HTTP 200 result objects, or should the API eventually use HTTP 403/409/422 for `not_eligible`, `lot_closed`, and `below_increment`? R2 records the current behavior.
2. Should public authentication duplicate-registration conflicts be documented as 409 in a future public error map, or remain intentionally limited to 404/422?
3. Should all route path parameters be converted to UUID annotations, or must the current domain-specific invalid-ID messages remain stable?
4. Which exact values should be canonical for currently free-form `owner_type`, data-request types/statuses, and some listing/sale labels?
5. Should the gate QR payload eventually contain a signed/raw token rather than the current `LEAKEYBID:{code}` payload?
6. When should the remaining admin/staff/yard JSON routes be migrated from `ok()` to `wrap()` and normal FastAPI response validation?

