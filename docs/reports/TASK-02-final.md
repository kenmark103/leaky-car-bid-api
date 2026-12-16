# TASK-02 final report — HTTP/OpenAPI contract

## Security findings

- JSON business responses now use the single `{"data": ...}` envelope.
- The provider callback is now returned through the same `data` envelope while
  retaining its provider-specific fields and media type.
- Error responses retain `request_id`, stable codes, details, and now preserve
  `HTTPException` headers such as `Retry-After`.
- Decimal values are normalized to fixed-point strings at the response boundary.
- The existing sensitive-field response models and filtering tests remain in
  place; no OTP work was performed in this phase.

## Changes

- Ported the existing local response-contract work from `dev` for public,
  bidder, financial, gate, staff, admin, and audit surfaces.
- Replaced the final provider-callback `ok()` response with `wrap()` and
  removed the unused `ok()` helper and router imports.
- Preserved static 201 and dynamic replay status behavior.
- Added runtime response-field registration for dynamically assigned admin
  contracts and removed the generic `SuccessEnvelope` operation references.
- Added 429 and 500 error responses to the generated contract.
- Added exact checked-in OpenAPI drift testing and CI execution.
- Added shared test payload compatibility for the new envelope shape.

## Verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| Focused OpenAPI/contract suite | Contract metadata and runtime fixtures pass | 20 passed | PASS |
| Full backend suite excluding pre-existing untracked refund test | Existing backend behavior remains green | 81 passed | PASS |
| Checked-in OpenAPI drift | Fresh export equals `docs/openapi.json` | Exact equality passed | PASS |
| `ok()` inventory | No runtime `ok()` helper or imports remain | Zero application call sites | PASS |
| Decimal response assertions | Money is a JSON string | Reserve/opening-bid and financial tests passed | PASS |
| Error header preservation | HTTP exception headers survive envelope handling | Handler now forwards headers | PASS |
| Real Entra/SMS integrations | Production identity/provider verification | Not run; owned externally | NOT RUN / EXTERNAL |

## DTO hardening note

The remaining admin/yard routes now use field-level operation/family DTOs for
approvals, imports, media, auction changes, live-control snapshots/actions,
reconciliation, reports, notifications, statements, yard closures, and
viewings. `AdminResource`, `Page[AdminResource]`, and `SuccessEnvelope` are no
longer present in the generated contract. PostgreSQL-backed endpoint execution
is still required before claiming runtime field-completeness for every family.

## UI handover

- All JSON success consumers must read `body.data`.
- Paginated consumers read `body.data.items` and `body.data.next_cursor`.
- Error consumers read `body.error` and may use `request_id` for support logs.
- Money fields are strings and must not be parsed as binary floating-point
  values.
- CSV and SSE retain their documented media-specific behavior; the provider
  callback uses the shared JSON envelope.

## Remaining blocker

The untracked `tests/test_p1_5_refund_flows.py` remains user-owned and was not
changed; it still has a missing fixture and is excluded from the verified count.

## Task 02 completion follow-up

- Added runtime HTTP probes for real 200, 201, 401, 403, 404, 409, 422, 429,
  and 500 responses, asserting the exact success/error top-level shape,
  request ID propagation, and rate-limit details.
- Replaced FastAPI's default `HTTPValidationError` response in the generated
  contract with the application `ErrorEnvelope` for every operation.
- Resolved deferred response DTO references before schema generation and
  regenerated `docs/openapi.json` from `app.openapi()`.
- The new probes and focused DTO/OpenAPI checks pass in the local ASGI run.
- The focused database-backed contract run passed 20 tests. The full suite
  reached PostgreSQL and reported unrelated Keycloak-cutover compatibility
  failures plus the user-owned refund test fixture gap; those are tracked
  separately and are not Task 02 contract failures.
