# R1 response-contract report

## A. Baseline result (R1.0)

The baseline was made runnable by adding `.env.test` with local Docker database
URLs and non-production dummy credentials. `tests/conftest.py` loads that file
before constructing settings. Production settings code was not changed.

Command:

```text
docker compose up -d db
pytest -q
```

R1.0 result: **47 passed, 52 warnings** in 32.45 seconds. The warnings are
PyJWT `InsecureKeyLengthWarning` warnings caused by the short test JWT secret.
No unrelated test failures were fixed.

After R1.1-R1.4, the full command completed with **52 passed, 52 warnings** in
31.68 seconds.

## B. R1.1 findings

### Fallback response models

The fallback models are real route-level FastAPI response models, not merely
OpenAPI-only patches:

- `app/api.py:46-64` walks routes and assigns
  `route.response_model = response_model_for(...)` for unannotated admin/yard
  JSON routes.
- `app/api_contracts/admin.py:143-196` creates the fallback model.
- The test confirmed `/admin/roles` has a real route-level model named
  `ApiV1AdminRolesGetResponse`.
- `app/core/openapi.py:179-182` separately supplies `SuccessEnvelope` only when
  an operation has no response content/schema in the generated document.

The important trap is that a route returning a `Response` object bypasses
FastAPI response validation even when `route.response_model` exists. R1.1's
test demonstrated that a route declaring `response_model=DecimalBody` can still
return invalid JSON unchanged when it returns `JSONResponse` directly. This is
why R1.3 public routes return ordinary dictionaries through `wrap()`.

### Decimal behavior

The focused FastAPI test produced:

```json
// response_model containing Decimal
{"amount":"12.30"}

// no response_model
{"amount":12.3}
```

The first result preserves scale and is a JSON string. The second result is a
JSON number and loses the fixed two-decimal textual representation. The project
rule therefore requires response models for money fields and string-valued
Decimal serialization. No new shared Decimal base was added because the
existing Pydantic Decimal response fields already provide the needed modeled
behavior.

## C. Migrated operations

All migrated handlers return `wrap(await service...)`, except `/health`, which
intentionally remains an unwrapped probe response. The test names below are the
contract/integration coverage for each operation group.

| Method | Path | Response model | Test coverage |
|---|---|---|---|
| GET | `/api/v1/public/makes` | `MakeListResponse` | `test_every_r1_public_operation_has_typed_success_and_error_contracts`, `test_public_catalogue_and_seed_idempotent` |
| GET | `/api/v1/public/models` | `ModelListResponse` | same |
| GET | `/api/v1/public/vehicles` | `VehicleListResponse` | `test_admin_catalogue_crud_and_stale_version` |
| GET | `/api/v1/public/vehicles/{vehicle_id}` | `VehicleResponse` | same |
| GET | `/api/v1/public/auctions` | `AuctionListResponse` | `test_public_search_watchlist_and_visibility` |
| GET | `/api/v1/public/auctions/{auction_id}` | `AuctionResponse` | same |
| GET | `/api/v1/public/lots` | `LotListResponse` | same |
| GET | `/api/v1/public/lots/{lot_id}` | `LotResponse` | same |
| GET | `/api/v1/public/terms` | `TermsListResponse` | existing content integration coverage |
| GET | `/api/v1/public/terms/current` | `TermsResponse` | `test_terms_acceptance_and_faqs` |
| GET | `/api/v1/public/terms/{version_id}` | `TermsResponse` | existing content integration coverage |
| GET | `/api/v1/public/faqs` | `FAQListResponse` | `test_terms_acceptance_and_faqs` |
| GET | `/api/v1/public/settings` | `SettingsResponse` | `test_settings_draft_tiers_bands_and_publish_needs_approval` |
| GET | `/api/v1/public/settings/versions` | `SettingsListResponse` | OpenAPI contract coverage; no dedicated runtime scenario existed |
| GET | `/api/v1/public/yards` | `YardListResponse` | `test_yards_admin_crud_and_public_read` |
| GET | `/api/v1/public/yards/{yard_id}` | `YardResponse` | same |
| GET | `/api/v1/public/lots/{lot_id}/deposit-quote` | `DepositQuoteResponse` | `test_mpesa_deposit_callback_is_idempotent` |
| GET | `/api/v1/public/lots/{lot_id}/live` | `LiveLotSnapshotResponse` | bid/live integration tests |
| GET | `/api/v1/public/auctions/{auction_id}/live` | `LiveAuctionSnapshotResponse` | worker/live integration tests |
| GET | `/health` | `HealthResponse` (unwrapped) | `test_health_reports_all_pools_ok` |

The route-level `responses=COMMON_ERROR_RESPONSES` metadata documents the
existing `ErrorEnvelope` for 401/403/404/409/422 on migrated JSON operations.
The R1 contract test confirms no migrated operation contains
`HTTPValidationError`, `SuccessEnvelope`, or `AdminResource` in its operation
schema.

## D. Model mismatches found and fixed

1. `Make` and `Model` inherited `IdVersioned.id: UUID`, but the database returns
   integer/smallint catalogue IDs. They now declare `id: int` while retaining
   timestamp and row-version fields.
2. Public lot detail service output adds `media`, `condition_items`, and
   `damage_points` in `app/modules/lots/service.py:183-192`. `PublicLot` now
   declares typed public-safe nested models for those arrays. Internal storage
   fields such as `storage_key` and `sha256` remain excluded.
3. Lot live snapshots return a reduced auction object without `auction_date` and
   `lots`, while auction live snapshots return the full `LiveAuction`. A separate
   `LiveLotAuction` contract now models the reduced lot-snapshot shape.
4. Existing integration tests expected unwrapped public payloads. Public-route
   assertions now use the response `data` member through `tests.utils.response_data`.
   Admin/me routes were not changed by this phase.
5. `/health` remains unwrapped as required. `HealthResponse` now models the
   unwrapped `HealthStatus` shape, and the handler returns a normal dictionary
   so FastAPI validates it.

No sensitive columns were added to the migrated public models. Response models
continue to use explicit fields and `ApiModel(extra="ignore")`; no encrypted ID,
hash, MFA secret, token hash, or provider raw payload appears in these contracts.

## E. Anything not migrated

- `/me`, bidder authentication, staff authentication, admin, yard, and gate JSON
  routes remain outside R1.3, even where they already have response models.
- `POST /hooks/mpesa` was not touched; its provider-defined callback contract is
  unchanged.
- All three SSE streams remain `text/event-stream` and are not enveloped.
- `GET /admin/reports/sales.csv` remains `text/csv` and is not enveloped.
- The custom `ok()`, `LBJSONResponse`, and `error_response()` implementations
  remain unchanged for non-migrated code.
- `docs/openapi.json` was not regenerated or edited.

## F. Open questions

1. Should the existing `ok()` helper eventually be deprecated after R2, or remain
   for non-migrated routes until the final phase?
2. Should `COMMON_ERROR_RESPONSES` eventually be attached centrally to all
   protected routers, or remain explicit per migrated route?
3. Should `/public/settings/versions` receive a dedicated database-backed
   runtime test in R2, or is its current OpenAPI/fixture coverage sufficient?
4. Should the one-time staff MFA enrollment secret and gate-pass token receive
   dedicated security-contract decisions before R2 migrates staff/gate routes?
5. Should the test JWT secret be lengthened to remove the 52 warnings, or should
   the warnings remain as an explicit reminder that `.env.test` is non-production?

## G. Proposed R2 scope

R2 should migrate bidder-facing `/me` resources and bidder authentication:

1. Convert bidder auth and `/me` handlers from `ok()` to `wrap()` while preserving
   replay-sensitive dynamic 200/201 statuses.
2. Apply explicit `response_model` contracts to every bidder-auth and `/me` JSON
   operation, retaining the existing bidder contracts where they match service
   output.
3. Add runtime envelope/filtering tests for profile, devices, data requests,
   deposits, payments, bids, refunds, sales, bookings, watchlist, documents,
   notifications, terms acceptance, and gate-pass bidder reads.
4. Verify all money fields remain JSON strings and all sensitive bidder fields
   remain excluded.
5. Keep `/me/stream`, M-Pesa hooks, CSV, and other non-JSON responses as explicit
   exceptions.
