# OpenAPI Contract Hardening Plan

Status: planned only. No runtime or API implementation changes are included in this document's creation.

## Goals

Make `docs/openapi.json` useful to frontend developers and reviewers by documenting:

1. Response payloads for every operation.
2. Authentication requirements for bidder, staff, and public endpoints.
3. The important non-success responses, especially for bidding and payments.
4. Required `Idempotency-Key` headers on replay-sensitive operations.

The database schema remains unchanged. Existing endpoint behavior remains the source of truth; this work documents and, where necessary, aligns the existing behavior rather than inventing new business operations.

## Implementation order

### 1. Establish shared API contract types

Add reusable Pydantic response models under `app/core` or a small `app/api_contracts` package:

- A standard success envelope matching the current `ok(...)` response shape.
- Pagination metadata and cursor fields.
- Standard error envelope matching the current exception handlers.
- Common identifiers, timestamps, money values, status strings, and nullable fields.
- Explicit models for empty/action responses instead of an uninformative `{}` schema.

Use explicit field names and types. Do not expose `*_enc`, `*_hash`, provider raw payloads, secrets, or internal database columns.

### 2. Add response models operation by operation

Apply `response_model=` to every route, grouped by surface:

- Public catalogue, yards, auctions, lots, FAQs, and terms.
- Bidder registration, OTP, sessions, deposits, payments, bids, wins, gate passes, bookings, watchlist, notifications, and terms.
- Admin listings, imports, auctions, lots, payments, refunds, approvals, reports, users, consignors, settings, yards, audit, statements, and notification templates.
- Yard photo/viewing endpoints.
- Gate checks and QR/pass endpoints.
- M-Pesa and other provider hooks.

For list endpoints, define item models and paginated envelopes. For mutation endpoints, define the returned resource or a named action-result model. Add tests asserting representative OpenAPI response schemas and that sensitive fields are absent.

### 3. Document authentication and authorization

Add OpenAPI security schemes:

- `BearerBidder`: JWT bearer token for bidder sessions.
- `BearerStaff`: JWT bearer token for staff sessions.

Attach security metadata per operation:

- Public routes: no security requirement.
- `/me/*`: `BearerBidder`.
- Admin, yard, and gate routes: `BearerStaff`; permission details remain documented in descriptions and enforced by the existing dependencies.
- Hooks: explicit hook authentication/signature description, with no bearer token unless the endpoint already requires one.

Where the implementation uses one JWT format for both staff and bidders, document the appropriate logical scheme while preserving the existing runtime checks. Add contract tests for public, bidder, and staff route metadata.

### 4. Add common error responses

Create reusable OpenAPI response definitions for:

- `401 Unauthorized`: missing, expired, or invalid authentication.
- `403 Forbidden`: missing permission, suspended bidder, or yard access denial.
- `404 Not Found`: missing or inaccessible resource.
- `409 Conflict`: stale row version, duplicate/idempotency conflict, auction state conflict, already-used gate pass, or payment state conflict.
- Existing `422 Validation Error`.

Attach only relevant responses to each route, while ensuring all protected and state-changing routes include 401/403 where applicable. Add operation-specific descriptions for bid and payment outcomes, including:

- Bidder not eligible.
- Lot closed, paused, withdrawn, or below the minimum increment.
- Price changed or superseded bid.
- Missing/insufficient deposit.
- Duplicate or conflicting payment request.

The runtime error envelope must be checked against the documented schema; documentation alone must not claim fields the handlers do not return.

### 5. Add idempotency requirements

Introduce a reusable required `Idempotency-Key` header parameter and apply it to all replay-sensitive operations:

- Bid placement.
- Deposit creation/payment intent creation.
- M-Pesa STK/payment initiation.
- Bank-transfer claim creation where it creates a financial record.
- Refund creation and payout initiation.
- Other money-mutating operations identified during the route inventory.

First inventory actual route behavior and database function support. If an endpoint currently accepts the header but does not enforce it, add enforcement and tests before documenting it. Do not add the requirement to read-only, callback, or ordinary CRUD endpoints unless they create a financial or otherwise replay-sensitive action.

The contract must show the header as required, with a description explaining that retries using the same key return the original result and conflicting reuse is rejected with `409`.

### 6. Regenerate and review artifacts

Run `make openapi` and review:

- Every operation has a non-empty response schema.
- Security metadata appears on the correct operations.
- Required error responses are present.
- Required idempotency headers are visible.
- Sensitive fields are absent.
- The Postman collection is regenerated or updated from the final contract and retains folders: `public`, `me`, `admin`, `yard`, `gate`, `hooks`.

## Verification plan

1. Add an automated OpenAPI contract test that fails on empty/default response schemas for application operations.
2. Assert the expected security scheme names and route-level security metadata.
3. Assert 401/403/404/409 coverage for protected and state-changing operations.
4. Assert `Idempotency-Key` is required on every replay-sensitive operation.
5. Exercise duplicate requests for bids, deposits, payment intents, bank claims, refunds, and payout initiation; verify the same result or a deterministic conflict.
6. Run `make db-reset && make test`.
7. Run `make openapi`, inspect `/docs`, and confirm `/health` remains green.

## Planned commit sequence

- `contract: add shared response schemas`
- `contract: document authentication and errors`
- `contract: enforce idempotency headers`
- `contract: regenerate OpenAPI and Postman`

Each commit should include its focused tests and an end-of-phase note stating what remains, what comes next, and what is deferred.

## Deferred until this plan is approved

- Runtime implementation changes.
- New business endpoints.
- Database schema changes.
- Real M-Pesa, SMS, email, or image-server integrations.
