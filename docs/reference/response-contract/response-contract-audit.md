# Response-contract audit

Read-only audit performed 2026-12-16. No application code was changed. The only
file created in this phase is this document.

## A. Findings summary

1. `ok()` returns the service value directly, not `{"data": value}`.
2. `ok()` returns `LBJSONResponse`, so FastAPI response validation is bypassed for those successful responses.
3. The live public response is therefore unwrapped; the existing `ApiResponse[T]` models describe an intended but unenforced shape.
4. `error_response()` does produce the intended `{"error": ...}` shape.
5. There are 247 module operations; 172 have no explicit decorator `response_model`.
6. `app/api.py:46-64` supplies generic fallback models only for admin/yard JSON routes, not operation-specific contracts.
7. Existing tests check OpenAPI and fixture envelopes, but do not currently prove successful runtime responses are enveloped.
8. The full pytest suite was blocked before collection by missing environment settings in this shell.
9. Public and protected route security is added centrally in `app/core/openapi.py:151-167`; route dependencies remain the runtime enforcement.
10. The safest plan is to preserve the intended `data` envelope, change successful responses to ordinary return values, then migrate typed models in small route groups.

## B. Evidence

### 1. Helpers and call sites

`app/core/http.py:11-24` defines `json_default()`. It serializes `Decimal` as a
fixed-point string, UUID as `str`, date/time as ISO text, Enum as `.value`, bytes
as `"[binary]"`, exceptions as text, and all other unsupported values with
`str(value)`.

`app/core/http.py:27-34` defines `LBJSONResponse`, whose `render()` uses
`json.dumps(..., default=json_default, ensure_ascii=False, allow_nan=False,
separators=(",", ":"))`.

`app/core/http.py:36-37` defines `ok()`. It calls
`LBJSONResponse(content=data, ...)`; it does not add a `data` key.

`app/core/http.py:40-47` defines `error_body()` with the intended error shape.
`app/core/http.py:51-52` defines `error_response()` and returns that body through
`LBJSONResponse`.

`ok()` call count by router file (static count of calls, including calls in
handlers, not unique operations):

| Router | Calls |
|---|---:|
| `app/modules/approvals/router.py` | 7 |
| `app/modules/auctions/router.py` | 13 |
| `app/modules/audit/router.py` | 2 |
| `app/modules/auth_bidder/router.py` | 9 |
| `app/modules/auth_staff/router.py` | 10 |
| `app/modules/bidders/router.py` | 11 |
| `app/modules/bidding/router.py` | 3 |
| `app/modules/bookings/router.py` | 6 |
| `app/modules/catalogue/router.py` | 12 |
| `app/modules/consignors/router.py` | 13 |
| `app/modules/content/router.py` | 14 |
| `app/modules/deposits/router.py` | 7 |
| `app/modules/documents/router.py` | 5 |
| `app/modules/gate/router.py` | 7 |
| `app/modules/imports/router.py` | 8 |
| `app/modules/listings/router.py` | 14 |
| `app/modules/live/router.py` | 12 |
| `app/modules/lots/router.py` | 8 |
| `app/modules/media/router.py` | 8 |
| `app/modules/notifications/router.py` | 4 |
| `app/modules/payments/router.py` | 22 |
| `app/modules/refunds/router.py` | 4 |
| `app/modules/reports/router.py` | 1 |
| `app/modules/sales/router.py` | 4 |
| `app/modules/settings/router.py` | 11 |
| `app/modules/staff/router.py` | 8 |
| `app/modules/statements/router.py` | 5 |
| `app/modules/watchlist/router.py` | 3 |
| `app/modules/yards/router.py` | 12 |

The only direct `error_response()` call sites are the request-size middleware
and exception handlers in `app/main.py:67-101`. `app/core/openapi.py:67` is a
schema helper, not a runtime response call.

Once successful routes return ordinary dictionaries/Pydantic values, FastAPI's
normal serialization replaces the custom encoder. FastAPI/Pydantic serialize
UUID, date/time, Decimal, and Enum values according to the response model and
its configured JSON mode. This is not yet verified by runtime tests because the
current handlers return `Response` objects and the full test setup is blocked.
The exact desired Decimal wire representation must be confirmed before changing
it: the current encoder emits a string via `format(value, "f")`.

### 2. Runtime behavior and tests

The full command `pytest -q` was attempted. Collection stopped at
`tests/conftest.py:21` because settings were missing: all database URLs,
`JWT_SECRET`, `FIELD_ENCRYPTION_KEY`, M-Pesa settings, and `SMS_API_KEY`.
Therefore no pytest pass/fail result is claimed.

The relevant existing tests are:

| File and lines | What it asserts |
|---|---|
| `tests/test_openapi_contract.py:21-33` | Route inventory and non-empty success content |
| `tests/test_openapi_contract.py:36-48` | Public reads use operation-specific response refs |
| `tests/test_openapi_contract.py:51-75` | Bidder/financial/admin success schemas are refs, not `SuccessEnvelope` |
| `tests/test_openapi_contract.py:78-101` | Health, hook, SSE media types and security metadata |
| `tests/test_openapi_contract.py:104-128` | Fixture payloads have a `data` key and sensitive markers are absent from OpenAPI |
| `tests/test_phase0.py:7-14` | Health response is currently asserted as unwrapped (`body["status"]`) |

Live calls were made against the running Docker API at `localhost:18080`:

```text
GET /api/v1/public/makes -> 200 application/json
{"items":[{"id":1,"name":"BMW",...}],"next_cursor":null}
```

The response has no top-level `data` key.

```text
GET /api/v1/public/vehicles -> 200 application/json
{"items":[],"next_cursor":null}
```

This is also unwrapped.

```text
GET /api/v1/me/profile -> 401 application/json
{"error":{"code":"unauthorized","message":"Missing bearer token","details":{},"request_id":"..."}}
```

```text
GET /api/v1/admin/roles -> 401 application/json
{"error":{"code":"unauthorized","message":"Missing bearer token","details":{},"request_id":"..."}}
```

```text
POST /api/v1/auth/bidder/register with {} -> 422 application/json
{"error":{"code":"validation_error","message":"Request validation failed","details":[...],"request_id":"..."}}
```

The requested successful authenticated and registration calls could not be
completed without valid credentials and valid domain input. The verdict from a
successful public call is definitive: current successful JSON responses are
unwrapped. Error responses are wrapped as intended.

### 3. Existing response contracts

`app/api_contracts/common.py:9-31` defines `ApiModel`, `ApiResponse[T]`,
`Page[T]`, and `IdVersioned`. `ApiModel` uses `extra="ignore"`, which is useful
for filtering unknown database columns only when Pydantic validation actually
runs.

Existing response classes and aliases:

| File | Existing contracts |
|---|---|
| `app/api_contracts/common.py:18-19` | `ApiResponse[T]` |
| `app/api_contracts/system.py:14-18` | `HealthResponse`, `HookResponse` |
| `app/api_contracts/bidder.py:330-367` | `RegisterResponse`, `OtpResponse`, `AuthResponse`, `TokenResponse`, `ActionResponse`, `ProfileResponse`, `DeviceListResponse`, `DataRequestResponse`, `DataRequestListResponse`, `BidResponse`, `EligibilityResponse`, `BidListResponse`, `DepositResponse`, `DepositListResponse`, `DepositCreationResponse`, `MpesaIntentResponse`, `PaymentIntentResponse`, `PaymentIntentListResponse`, `PaymentResponse`, `PaymentListResponse`, `BankTransferResponse`, `BankTransferListResponse`, `RefundResponse`, `SaleResponse`, `SaleListResponse`, `SalePaymentIntentResponse`, `BookingResponse`, `BookingListResponse`, `WatchlistResponse`, `WatchlistListResponse`, `NotificationListResponse`, `GatePassResponse`, `GatePassListResponse`, `GateScanResponse`, `GateQrResponse`, `TermsAcceptanceResponse`, `TermsAcceptanceListResponse`, `DocumentListResponse` |
| `app/api_contracts/public.py:246-261` | `MakeListResponse`, `ModelListResponse`, `VehicleListResponse`, `VehicleResponse`, `AuctionListResponse`, `AuctionResponse`, `LotListResponse`, `LotResponse`, `YardListResponse`, `YardResponse`, `TermsListResponse`, `TermsResponse`, `FAQListResponse`, `SettingsListResponse`, `SettingsResponse`, `DepositQuoteResponse` |
| `app/api_contracts/public.py:322-323` | `LiveLotSnapshotResponse`, `LiveAuctionSnapshotResponse` |
| `app/api_contracts/admin.py:42-46` | `AdminResponse`, `AdminCollectionResponse` |
| `app/api_contracts/admin.py:124-134` | `StaffProfileResponse`, `StaffOtpResponse`, `StaffAuthResponse`, `StaffTokenResponse`, `StaffSessionListResponse`, `StaffSessionResponse`, `StaffMfaEnrollmentResponse`, `StaffMfaStatusResponse`, `StaffInviteResponse`, `StaffActivationResponse`, `StaffActionResponse` |

There are 247 module operations. 75 have explicit decorator response models;
172 do not. The missing operation inventory is below. Every row is a proposed
operation-specific model name; `—` means no existing matching model was found.
The proposal is intentionally a contract inventory, not an assertion that the
service payload has already been validated against that model.

| Router | Operations without explicit `response_model` | Proposed model(s) |
|---|---|---|
| `approvals/router.py` | `GET /admin/approval-types` (`approval_types`); `GET /admin/approvals` (`list_requests`); `POST /admin/approvals` (`create_request`); `GET /admin/approvals/{request_id}` (`get_request`); `POST .../approve` (`approve`); `POST .../reject` (`reject`); `POST .../withdraw` (`withdraw`) | `ApprovalTypeListResponse`; `ApprovalRequestListResponse`; `ApprovalRequestResponse`; `ApprovalRequestResponse`; `ApprovalActionResponse` for the three actions — |
| `audit/router.py` | `GET /admin/audit` (`audit`); `POST /admin/audit/verify` (`verify`) | `AuditEntryListResponse`; `AuditVerifyResponse` — |
| `auctions/router.py` | `GET /admin/auctions`; `GET /admin/auctions/{auction_id}`; `PATCH /admin/auctions/{auction_id}`; `POST /admin/auctions`; `POST .../schedule`; `POST .../publish`; `PUT .../yards`; `GET .../changes`; `POST .../changes`; `POST .../changes/{change_id}/apply`; `POST .../changes/{change_id}/reject` | `AdminAuctionListResponse`; `AdminAuctionResponse`; `AdminAuctionResponse`; `AdminAuctionResponse`; `AuctionScheduleResponse`; `AdminAuctionResponse`; `AuctionYardsResponse`; `AuctionChangeListResponse`; `AuctionChangeResponse`; `AuctionChangeResponse`; `AuctionChangeResponse` — |
| `bidders/router.py` | `GET /admin/bidders`; `GET /admin/bidders/{bidder_id}`; `POST .../suspend`; `POST .../reinstate`; `POST .../correct`; `POST .../close`; `POST .../anonymise`; `GET /admin/data-requests`; `POST .../resolve` | `BidderListResponse`; `BidderAdminResponse`; `BidderActionResponse` for lifecycle actions; `DataRequestListResponse`; `DataRequestResponse` — |
| `bookings/router.py` | `GET /admin/bookings`; `POST /admin/bookings`; `POST .../cancel`; `POST .../reminder` | `AdminBookingListResponse`; `BookingResponse`; `BookingActionResponse` — |
| `catalogue/router.py` | admin vehicle/make/model list/detail/create/update operations (8) | `MakeListResponse`/`MakeResponse`; `ModelListResponse`/`ModelResponse`; `VehicleListResponse`/`VehicleResponse` — existing public models may be reusable only after admin fields are checked |
| `consignors/router.py` | all 13 operations in `app/modules/consignors/router.py` | `ConsignorListResponse`; `ConsignorResponse`; `CommissionTermListResponse`; `CommissionTermResponse`; `BankAccountListResponse`; `BankAccountResponse`; `ConsignorActionResponse` — |
| `content/router.py` | 8 admin FAQ/terms operations | `AdminFaqListResponse`; `AdminFaqResponse`; `AdminTermsListResponse`; `AdminTermsResponse` — public contracts exist but admin fields need review |
| `deposits/router.py` | `GET /admin/deposits`; `GET /admin/deposits/{deposit_id}` | `AdminDepositListResponse`; `AdminDepositResponse` — |
| `documents/router.py` | admin list/detail/update/upload operations (4) | `AdminDocumentListResponse`; `AdminDocumentResponse`; `AdminDocumentResponse` — |
| `imports/router.py` | all 8 operations | `ImportBatchResponse`; `ImportBatchListResponse`; `ImportBatchResponse`; `ImportRowListResponse`; `ImportMappingResponse`; `ImportCheckResponse`; `ImportCommitResponse`; `ImportActionResponse` — |
| `listings/router.py` | all 14 operations | `ListingListResponse`; `ListingResponse`; `ListingActionResponse`; `ListingEventListResponse`; `ReserveChangeListResponse`; `ReserveChangeResponse`; `ReserveChangeActionResponse` — |
| `live/router.py` | admin live/incident/reserve operations (13, excluding SSE) | `LiveAuctionSnapshotResponse`; `IncidentListResponse`; `IncidentResponse`; `IncidentActionResponse`; `ReserveDecisionResponse`; `ReserveDecisionActionResponse`; `AuctionActionResponse`; `LotActionResponse` — |
| `lots/router.py` | 6 admin lot/auction-lot operations | `AdminLotListResponse`; `AdminLotResponse`; `LotActionResponse`; `LotReorderResponse` — |
| `media/router.py` | all 8 upload/list/update/damage/condition operations | `MediaResponse`; `MediaListResponse`; `DamagePointResponse`; `ConditionItemResponse`; `MediaActionResponse` — |
| `notifications/router.py` | admin template list/create/update | `NotificationTemplateListResponse`; `NotificationTemplateResponse`; `NotificationTemplateResponse` — |
| `payments/router.py` | 14 admin payment/transfer/reconciliation/statement-line operations | `AdminPaymentIntentListResponse`; `AdminPaymentIntentResponse`; `AdminPaymentListResponse`; `AdminPaymentResponse`; `AdminTransferListResponse`; `AdminTransferResponse`; `ReconciliationResponse`; `StatementLineListResponse`; `StatementLineResponse`; `PaymentActionResponse`; `StatementImportResponse` — |
| `refunds/router.py` | admin refund get/payout and payout-attempt result | `AdminRefundResponse`; `RefundPayoutResponse`; `RefundAttemptResponse` — |
| `reports/router.py` | `GET /admin/reports/overview`; `GET /admin/reports/sales.csv` | `ReportOverviewResponse`; CSV deliberately has no JSON model — |
| `sales/router.py` | `GET /admin/sales` | `AdminSaleListResponse` — |
| `settings/router.py` | 9 admin settings/version/tier/band operations | `AdminSettingsResponse`; `AdminSettingsListResponse`; `SettingsTierResponse`; `IncrementBandResponse`; `SettingsActionResponse` — |
| `staff/router.py` | all 8 admin role/staff operations | `RoleListResponse`; `StaffInviteResponse`; `StaffProfileListResponse`; `StaffProfileResponse`; `StaffActionResponse`; `StaffYardAssignmentResponse` — some existing staff contracts are reusable |
| `statements/router.py` | all 5 operations | `StatementListResponse`; `StatementPreviewResponse`; `StatementResponse`; `StatementCheckResponse`; `StatementSendResponse` — |
| `yards/router.py` | 10 admin/yard operations | `AdminYardListResponse`; `AdminYardResponse`; `YardClosureListResponse`; `YardHoursResponse`; `BookingRulesResponse`; `YardActionResponse`; `ViewingListResponse` — existing public yard models need admin-field review |

The complete raw route inventory, including handler names and source paths, can
be regenerated from the decorators. Representative source line anchors include
`app/modules/approvals/router.py:11-49`, `audit/router.py:5-13`,
`consignors/router.py:14-69`, `imports/router.py:10-75`,
`listings/router.py:16-88`, `media/router.py:9-60`, `reports/router.py:8-19`,
`staff/router.py:10-43`, and `statements/router.py:7-17`.

### 4. Compatibility of service results with models

The response models are mostly typed for mapping-like dictionary results from
`repo.py`, not ORM objects. `ApiModel` does not set `from_attributes=True`, so
ORM instances would not be accepted by these models without an explicit change.
That is currently compatible with the repository style, because repositories
use `.mappings()` and return dictionaries. It is not evidence that every field
is compatible: field names, nullability, nested keys, and integer-vs-UUID IDs
still need endpoint fixtures.

Known compatibility concerns:

- `app/api_contracts/bidder.py:168-170` uses untyped `list[dict]` for deposit
  subcollections, weakening the contract.
- `app/api_contracts/bidder.py:117` uses `lot: ApiModel`, which is not an
  operation-specific lot schema.
- `app/api_contracts/admin.py:16-38` uses a broad `AdminResource` with many
  nullable fields and `details: dict[str, Any]`; it is a fallback, not a strong
  resource contract.
- Response aliases in `public.py` are typed, but admin routes returning richer
  rows must not reuse them without checking the selected SQL columns.

### 5. Non-envelope or non-JSON routes

The intended envelope applies to JSON business responses. These routes are
exceptions:

| Route | Current behavior | Required OpenAPI media type |
|---|---|---|
| `POST /api/v1/hooks/mpesa` (`app/modules/payments/router.py`, callback handler) | Provider callback response; currently has `HookResponse` | `application/json`; keep provider-defined response shape and do not impose the generic business envelope unless the provider contract explicitly requires it |
| `GET /api/v1/public/lots/{lot_id}/stream` | `StreamingResponse` in `live/router.py:27-35` | only `text/event-stream` |
| `GET /api/v1/public/auctions/{auction_id}/stream` | `StreamingResponse` in `live/router.py:38-42` | only `text/event-stream` |
| `GET /api/v1/me/stream` | `StreamingResponse` in `live/router.py:45-49` | only `text/event-stream` |
| `GET /api/v1/admin/reports/sales.csv` | `PlainTextResponse` in `reports/router.py:12-19` | `text/csv`, with `Content-Disposition` |
| `GET /api/v1/admin/gate-passes/{pass_id}/qr` | Current code returns JSON `GateQrResponse` (`gate/router.py:28-29`), not an image/file | `application/json` unless product requirements change it to an image; it should not be excluded merely because it is called QR |
| 204/file routes | No `204` or `FileResponse` route was found by static search | If later added: `204` has no content; files use their actual media type and no JSON envelope |

The existing OpenAPI customizer explicitly handles streams at
`app/core/openapi.py:173-177` and skips `.csv`/streams for generic admin model
assignment at `app/api.py:56-63`.

### 6. Headers and custom statuses

`ok()` accepts `status_code` and `headers` at `app/core/http.py:36-37`.
Observed status overrides include the 201 calls throughout routers, positional
201 calls in compact routes such as `bookings/router.py:8`, and replay-dependent
200/201 behavior in `deposits/router.py:35,52`. `reports/router.py:19` sets
`Content-Disposition` on a CSV response.

The response-envelope migration should make route decorators authoritative for
ordinary status codes, for example `status_code=201`. For dynamic replay status,
an injected `Response` parameter can set `response.status_code = 200/201` while
the handler returns a normal dictionary/Pydantic-compatible value. An injected
`Response` can likewise set headers such as `Content-Disposition` when the
returned object remains a normal FastAPI response; CSV itself should continue
using `PlainTextResponse` because it is not JSON.

The request middleware adds security and request-ID headers to every returned
response at `app/main.py:55-75`; this does not require `ok()` to remain a custom
response class.

### 7. Errors

Handlers are registered in `app/main.py:77-101` for `DomainError`,
`RequestValidationError`, Starlette HTTP errors, SQLAlchemy `DBAPIError`, and
unhandled `Exception`. They all call `error_response()`, so the actual error
shape is `{"error":{"code","message","details","request_id"}}`.

`app/core/openapi.py:143-149` documents 401, 403, 404, 409, and 422 with the
custom `ErrorEnvelope`. FastAPI may also generate `HTTPValidationError` for
request validation at route generation time; the customizer does not remove
every automatically generated validation component. Actual runtime validation
errors observed from the live API use the custom `validation_error` envelope,
not FastAPI's default `detail` body.

Business-error evidence:

| Situation | Code/status evidence |
|---|---|
| below increment | `app/modules/bidding/service.py:11-12`; service reason `below_increment`; the response mapping around `service.py:130-177` must be checked for final status; database-rule fallback can become `invalid_state`/409 at `app/core/errors.py:94-95` |
| lot closed | `bidding/service.py:13,76,82`; service reason `lot_closed`; final API mapping is in the same bid flow and should be contract-tested |
| not eligible | `bidding/service.py:14,143-145`; service reason `not_eligible`; the generic DB mapping is 409 for `not eligible` at `errors.py:94-95` |
| outbid | `bidding/service.py:177`; this is a successful bid-state/result value, not a thrown business error |
| duplicate | DB unique violation maps to `already_exists`, 409 at `errors.py:103-104`; payments/imports also have domain-specific duplicate handling |
| deposits | deadline, invalid state, amount mismatch, insufficient funds, refund-held states are mapped at `errors.py:40-48,69-76` |
| payments | invalid method/value, amount mismatch, already reversed, transfer already exists are mapped at `errors.py:46,70-76,79` |
| refunds | refund not allowed, deposit held, nothing to refund, in progress, retry not confirmed are mapped at `errors.py:40-47` |

The exact final bid status/code mapping was not fully verified from a live bid
because it requires authenticated bidder state and live auction data; that is
an open question below rather than an assumption.

### 8. Security

Runtime bidder authentication is enforced by `current_bidder` in
`app/core/deps.py:88-126`; routes use it directly or through module-specific
dependencies. Staff authentication is enforced by `current_staff` at
`app/core/deps.py:129-190`; permissions are layered through
`require_permission`, `require_any_permission`, and reporting/auditor variants
at `deps.py:191-243`.

The static route scan found only these handlers without a `Depends(...)` in the
handler signature:

| Route | Reason |
|---|---|
| `POST /auth/bidder/logout` | Optional token-based logout; intentionally does not require an active session |
| three `/public/.../stream` routes | public SSE routes; intended public access |
| `GET /me/stream` | The handler performs its own bidder token extraction in `live/router.py`/`live/service.py`; this is not an ordinary dependency and needs explicit security review |

OpenAPI bearer schemes are declared in `app/core/openapi.py:128-140`.
Security metadata is assigned centrally at `openapi.py:151-167`: `/me/` gets
`BearerBidder`, admin/yard/gate gets `BearerStaff`, and other paths get an empty
security array; hooks are documented as provider-signature authenticated.

### 9. Money and typing

Money-like response fields are predominantly `Decimal`: bids, opening/high bids,
deposits, payment intents/payments, refunds, sales, public price guides, deposit
tiers, increment bands, settings rates, and media percentages. Examples are in
`app/api_contracts/bidder.py:94-236` and `app/api_contracts/public.py:45-243`.
Request models also correctly use `Decimal` for bid and financial amounts, for
example `bidding/schemas.py:8`, `listings/schemas.py:25-29`,
`settings/schemas.py:11-64`, and `consignors/schemas.py:54`.

No `float` was found in API schemas/contracts; the only float occurrence found
was the timestamp deque annotation in `app/core/rate_limit.py:7`. However,
`app/modules/payments/schemas.py:31-32` uses `Any` for statement-line value and
amount, which is a typing hole.

Plain strings that should be reviewed for Literal/Enum treatment include
resource `status`, bidder `kind`, payment/refund `method`, notification/document
`channel`, approval/data-request `type`, auction/lot result/status, and media
`kind`. Some request schemas already use Literals (for example
`bidders/schemas.py:38`, `yards/schemas.py:16`, and `payments/schemas.py`), but
many response fields remain `str`.

Many path identifiers are annotated `str` in routers and services, for example
`bidders/router.py:33`, `deposits/router.py:45`, and `listings/router.py:33`.
Some are integer domain IDs (catalogue make/model), while most operational IDs
are UUIDs. Converting all path parameters to `UUID` cannot be done safely until
the database column types and each route's error behavior are inventoried.

### 10. Sensitive fields

The following must not be response fields: `id_number_enc`, `id_number_hash`,
`mfa_secret_enc`, invite-token hashes, gate token hashes, provider raw payloads,
database connection strings, encryption/JWT/M-Pesa/SMS secrets, and unmasked
bank-account data.

The bidder repositories deliberately select safe columns in
`bidders/repo.py:7-14` and `auth_bidder/repo.py:8-10`; this is good defense in
depth. `app/api_contracts/common.py:12` also ignores unknown fields when
validation runs. But because successful responses currently bypass response
model validation, a future repository projection or service return can leak a
column unless response validation is restored.

The clearest currently intentional sensitive response is
`StaffMfaEnrollment.secret` at `app/api_contracts/admin.py:96-99`, returned by
`auth_staff/service.py:158-160`. It is a one-time enrollment secret, but it is
still highly sensitive and should be explicitly classified and tested rather
than caught by a generic sensitive-marker test. `GatePass.token` at
`api_contracts/bidder.py:310` also needs an explicit lifecycle decision because
the raw token is security material.

OpenAPI's current marker test is in `tests/test_openapi_contract.py:118-124`,
but its marker list is fixture-defined and cannot prove that all sensitive
runtime values are absent.

### 11. Test coverage gaps and proposed contract tests

Current coverage checks route inventory, non-empty OpenAPI content, selected
operation-specific refs, media types, security metadata, fixture envelope shape,
and sensitive names in OpenAPI (`tests/test_openapi_contract.py:21-128`). It does
not currently prove:

- a successful HTTP response has exactly top-level `data`;
- FastAPI actually validates/filter responses at runtime;
- every JSON route has an explicit operation-specific model;
- every model accepts the service payload;
- every non-public operation has security metadata and a runtime auth dependency;
- sensitive values cannot appear in actual response bodies;
- Decimal wire representation remains compatible with clients.

Recommended tests after implementation:

1. Every JSON success operation has a non-empty `$ref` response schema and no
   generic `SuccessEnvelope` fallback.
2. Representative successful calls assert `set(body) == {"data"}`.
3. A deliberately extra field in a service fixture is absent from the response,
   proving FastAPI/Pydantic filtering is active.
4. All declared response models validate representative service dictionaries.
5. Every non-public route has a non-empty OpenAPI security requirement, except
   explicitly classified provider hooks; public routes have an empty requirement.
6. Sensitive marker names and values are absent from OpenAPI and representative
   runtime bodies.
7. Streams are only `text/event-stream`, CSV is only `text/csv`, and provider
   hooks retain their provider-defined JSON shape.
8. Decimal, UUID, date, and datetime examples are asserted in the chosen wire
   representation.

## C. Risks

- Changing from unwrapped to `{"data": ...}` is a client-visible breaking change.
- Existing `test_phase0.py:7-14` expects unwrapped health JSON and will need a deliberate contract update.
- The checked-in `docs/openapi.json` and generated frontend clients may currently be inconsistent with live behavior.
- Removing the custom JSON encoder may change Decimal representation unless Pydantic JSON serialization is configured and tested.
- Adding strict response models can expose missing, differently named, nullable, or nested fields in repository results.
- Generic admin fallback models can hide real contract errors and can expose fields if `AdminResource` is widened carelessly.
- `from_attributes` is not enabled, so a future ORM return value would not automatically fit these contracts.
- `StaffMfaEnrollment.secret` and gate tokens require a product/security decision before broad sensitive-field enforcement.
- Dynamic status/header behavior must be preserved for replay-sensitive operations, CSV downloads, and request middleware headers.

## D. Proposed change plan

### 1. Lock the compatibility decision

- Files: API documentation, client contract tests, then `tests/test_phase0.py`.
- Change: decide whether this is a breaking versioned change or whether current
  clients are expected to adopt the documented `data` envelope.
- Verify: capture current client expectations and one live response per surface.
- Rollback: do not change runtime behavior until the decision is recorded.

### 2. Make successful responses FastAPI-managed

- Files: `app/core/http.py`, affected route tests, possibly `app/main.py`.
- Change: make successful helpers return a normal `{"data": data}` value; keep
  custom response handling for errors and non-JSON responses only. Preserve
  status/header behavior through decorators or injected `Response` where needed.
- Verify: health and representative public/me/admin/201 tests assert the exact
  envelope; add a field-filtering test.
- Rollback: revert only the helper and route-level status/header changes.

### 3. Establish serialization policy

- Files: response-contract tests and, only if required, common API model/config.
- Change: choose and document Decimal, UUID, date, datetime, and Enum wire forms.
- Verify: Pydantic JSON output tests plus live HTTP samples.
- Rollback: restore the previous encoder/configuration while retaining the
  envelope decision if clients have already migrated.

### 4. Migrate existing typed public/bidder/system routes

- Files: route modules already containing contracts, `app/api_contracts/*`.
- Change: verify each existing model against its service result and add missing
  explicit models where aliases are too broad.
- Verify: model validation fixtures and OpenAPI refs.
- Rollback: revert one module group at a time.

### 5. Replace generic admin/yard fallback contracts

- Files: `app/api.py`, `app/api_contracts/admin.py`, admin/yard routers.
- Change: stop relying on `response_model_for()` as the long-term contract and
  add explicit decorator models by module. Keep the fallback only temporarily or
  remove it after coverage is complete.
- Verify: zero JSON operations use `SuccessEnvelope` or generic `AdminResource`
  without review.
- Rollback: restore the fallback for un-migrated routes, not for routes already
  shipped with explicit contracts.

### 6. Migrate the remaining module groups

- Files: `approvals`, `audit`, `consignors`, `imports`, `listings`, `media`,
  `reports`, `staff`, `statements`, then remaining admin modules.
- Change: add operation-specific response models and decorator declarations;
  move audit SQL to its repository only if separately approved, since it is not
  required for the response-contract change.
- Verify: route inventory reports zero missing JSON response models; fixtures
  validate every model.
- Rollback: revert one module group without changing the public envelope.

### 7. Harden security and sensitive-field tests

- Files: `tests/test_openapi_contract.py`, new response fixtures/tests, selected
  `api_contracts` models.
- Change: assert runtime auth classification and absence of sensitive fields;
  explicitly classify one-time MFA and gate-token fields.
- Verify: tests pass with mocked service results and with Docker integration.
- Rollback: remove only the new assertions while retaining reviewed model fields.

### 8. Regenerate and review the OpenAPI artifact

- Files: `docs/openapi.json` and the OpenAPI generation/test command.
- Change: regenerate after runtime and route contracts are stable.
- Verify: checked-in artifact matches `app.openapi()` and frontend review confirms
  envelope/media/security behavior.
- Rollback: restore the artifact only if generated from the same code revision;
  do not manually edit it.

## E. Open questions

1. Is the live unwrapped success shape already consumed by a frontend or external
   client, or is the documented `{"data": ...}` shape the contract to enforce?
2. Should Decimal values remain JSON strings, as the current custom encoder does,
   or should a numeric JSON representation be adopted?
3. Should the M-Pesa callback use the generic `data` envelope, or must it remain
   exactly the provider-required acknowledgement body?
4. Is the raw `StaffMfaEnrollment.secret` intentionally exposed only during
   enrollment, and should it be marked as a one-time sensitive response field?
5. Should `GatePass.token` ever be returned after issuance, or should only a QR
   payload/code be exposed?
6. What are the exact successful authenticated fixtures/credentials for testing
   bidder profile, admin roles, and a valid 201 registration in the Docker test
   environment?
7. What is the intended final error mapping for bid outcomes such as
   `below_increment`, `lot_closed`, and `not_eligible`? Static code identifies
   the reasons, but a full authenticated live flow was not verified here.
8. Should `/me/stream` be converted to a dependency-based bidder auth check, or
   is its query/header token handling an intentional SSE exception?
9. Are the integer catalogue IDs and UUID operational IDs intentionally mixed in
   the public API, or should path annotations be tightened route by route?
10. Should `payments/schemas.py:31-32` statement-line `Any` fields be included in
    this response-contract phase or handled in a separate input-schema phase?

