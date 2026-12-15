# Operation-Specific OpenAPI Response Schema Guide

## Purpose

Replace the current generic `SuccessEnvelope` response schema with explicit,
operation-specific response models so frontend developers can generate types
and integrate without reading service implementation code.

This work is intentionally separate from the completed OpenAPI metadata
hardening. The existing database schema, endpoint URLs, authentication rules,
and business workflows remain unchanged.

## Current state

The application uses `app.core.http.ok(...)` to return an envelope containing
the service result. Most routes do not declare `response_model=...`, so the
generated contract currently documents successful responses as:

```json
{"data": "operation-specific result"}
```

The exact shape is still determined by the service layer. The generic contract
is a safe baseline, but it is not sufficient for generated frontend types.

## Target convention

Every JSON operation should declare a response model matching the runtime
envelope:

```python
class AuctionResponse(ApiModel):
    data: Auction
```

For paginated operations:

```python
class AuctionListResponse(ApiModel):
    data: Paginated[Auction]
```

The response model must describe the public JSON response, not the database row
or internal service object. Do not expose encrypted, hashed, raw-provider,
secret, audit-internal, or implementation-only fields.

## Model organization

Create a small shared contract package, preferably:

```text
app/api_contracts/
  __init__.py
  common.py
  auth.py
  catalogue.py
  auctions.py
  bidding.py
  payments.py
  admin.py
  gate.py
```

Keep request models in their existing module `schemas.py` files unless a model
is genuinely shared. Response models should be named by public resource or
action, for example `AuctionResponse`, `AuctionListResponse`,
`BidPlacementResponse`, and `PaymentIntentResponse`.

Use Pydantic v2 models with explicit fields and strict public types where
practical:

- UUIDs: `UUID` or the project’s public identifier type.
- Timestamps: timezone-aware `datetime`.
- Money: the project’s chosen serialized representation, documented once and
  used consistently.
- Nullable values: explicit `T | None` fields.
- Status fields: `Literal[...]` or enums when the set is stable.
- Lists: typed item models, never bare `list`.

## Envelope and common models

Define these once and reuse them:

- `ApiResponse[T]` with `data: T`.
- `Paginated[T]` with `items` and `next_cursor`.
- `ErrorEnvelope` matching `app.core.http.error_body()`.
- `TokenPair`, `ActionResult`, and other truly shared action payloads.
- Shared public identifiers, money, timestamps, and status types.

Do not add a second runtime envelope. The models must match the existing
`ok(...)` output exactly.

## Implementation order

### Phase 1: inventory and contract fixtures

Create a route inventory from `app.routes` containing method, path, tag,
request model, current service function, representative success payload, and
expected status code. Store representative payloads in test fixtures rather
than copying database rows into the OpenAPI generator.

Prioritize these surfaces:

1. Public catalogue, yards, auctions, lots, FAQs, and terms.
2. Bidder authentication and `/me` resources.
3. Bidding, deposits, payments, refunds, sales, and bookings.
4. Gate and yard operations.
5. Admin and reporting operations.
6. Hooks and CSV/file responses.

Record ambiguous or inconsistent service outputs as implementation issues;
do not silently widen a model to `dict[str, Any]`.

### Phase 2: shared and public models

Add common models and apply `response_model` to public read endpoints first.
For each route:

1. Capture the current successful response.
2. Define the smallest public model that describes it.
3. Add `response_model=...` to the decorator.
4. Run the endpoint contract test.
5. Regenerate OpenAPI and review the schema.

### Phase 3: bidder and financial flows

Model authentication, deposits, bids, payment intents, payments, refunds,
sales, and bookings next. These are the highest-value frontend contracts and
the most sensitive area for accidental field exposure.

Explicitly document replay results, for example whether a repeated request
returns the original resource, an action result, or a conflict. Keep the
existing 200/201 behavior unless a deliberate API change is approved.

### Phase 4: staff, yard, gate, and admin

Complete the remaining protected routes. Separate list, detail, mutation, and
action-result models even when they currently share similar dictionaries.
Admin-only fields may be modeled in admin-specific types rather than widening
public models.

### Phase 5: artifact and frontend review

Regenerate `docs/openapi.json`, inspect `/docs`, and validate the contract with
the frontend team or generated TypeScript client. Resolve naming, nullability,
date, money, and pagination disagreements before calling the contract final.

## Testing requirements

Add contract tests that:

- Assert every application operation has a non-empty success response schema.
- Assert every JSON route has an operation-specific `$ref`, not only
  `SuccessEnvelope`.
- Validate representative successful responses with the declared Pydantic
  model.
- Assert sensitive names such as `*_enc`, `*_hash`, provider `raw` payloads,
  secrets, and internal database columns are absent.
- Verify list responses contain typed items and cursor metadata.
- Verify CSV/file routes retain their non-JSON media types.
- Verify 401/403/404/409/422 responses remain present where applicable.
- Verify idempotency headers remain required on replay-sensitive operations.

Use service-level fixtures or mocked repository results for schema tests. Do
not make the OpenAPI unit tests depend on a running database. Continue running
the full Docker-backed suite for integration coverage.

## Compatibility rules

- Do not change endpoint paths, HTTP methods, authentication schemes, or
  status codes as part of model work.
- Do not add database columns or alter stored procedures.
- Do not make previously optional response fields required unless the runtime
  always supplies them and the change is reviewed.
- Preserve `null` versus omitted-field behavior deliberately.
- If a service returns inconsistent shapes, fix the service at its boundary or
  introduce separate response models; do not use `Any` to hide the problem.
- Keep provider callbacks and CSV responses separately modeled.

## Suggested commit sequence

1. `contract: add shared response model primitives`
2. `contract: document public response payloads`
3. `contract: document bidder and payment responses`
4. `contract: document admin, yard, and gate responses`
5. `contract: add response schema contract tests`
6. `contract: regenerate OpenAPI artifact`

Each commit should keep the API importable, include focused tests, and state
which routes remain generic.

## Definition of done

The work is complete when:

- Every JSON operation references an operation-specific response model.
- Generated schemas accurately describe successful payloads and nullability.
- No sensitive or internal fields appear in the public contract.
- Frontend types can be generated without inspecting service code.
- The Docker-backed test suite passes.
- `docs/openapi.json` is regenerated and reviewed.
- The generic `SuccessEnvelope` is retained only as a shared base or removed
  if no route still needs it.
