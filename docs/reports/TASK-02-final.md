# TASK-02 final report — HTTP/OpenAPI contract

## Security findings

- JSON business responses now use the single `{"data": ...}` envelope.
- The provider callback remains an explicit non-business exception; it retains
  its provider-defined JSON shape and media type.
- Error responses retain `request_id`, stable codes, details, and now preserve
  `HTTPException` headers such as `Retry-After`.
- Decimal values are normalized to fixed-point strings at the response boundary.
- The existing sensitive-field response models and filtering tests remain in
  place; no OTP work was performed in this phase.

## Changes

- Ported the existing local response-contract work from `dev` for public,
  bidder, financial, gate, staff, admin, and audit surfaces.
- Replaced remaining JSON business-route `ok()` responses with `wrap()`;
  `POST /api/v1/hooks/mpesa` is the only intentional `ok()` exception.
- Preserved static 201 and dynamic replay status behavior.
- Added runtime response-field registration for dynamically assigned admin
  contracts and removed the generic `SuccessEnvelope` operation references.
- Added 429 and 500 error responses to the generated contract.
- Added exact checked-in OpenAPI drift testing and CI execution.
- Added shared test payload compatibility for the new envelope shape.

## Verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| Focused OpenAPI/contract suite | Contract metadata and runtime fixtures pass | 14 passed | PASS |
| Full backend suite excluding pre-existing untracked refund test | Existing backend behavior remains green | 81 passed | PASS |
| Checked-in OpenAPI drift | Fresh export equals `docs/openapi.json` | Exact equality passed | PASS |
| Business-route `ok()` inventory | No legacy success helper remains | One provider callback only | PASS / documented exception |
| Decimal response assertions | Money is a JSON string | Reserve/opening-bid and financial tests passed | PASS |
| Error header preservation | HTTP exception headers survive envelope handling | Handler now forwards headers | PASS |
| Real Entra/SMS integrations | Production identity/provider verification | Not run; owned externally | NOT RUN / EXTERNAL |

## Interim contract note

The remaining admin/yard routes now have operation-specific OpenAPI component
names and envelope validation while their domain payloads are still represented
by a dict-backed transition model. This preserves all service fields during the
batch migration and avoids silent data loss. Dedicated per-operation DTO
field refinement remains a follow-up hardening item before generated frontend
types are treated as fully field-complete.

## UI handover

- All JSON success consumers must read `body.data`.
- Paginated consumers read `body.data.items` and `body.data.next_cursor`.
- Error consumers read `body.error` and may use `request_id` for support logs.
- Money fields are strings and must not be parsed as binary floating-point
  values.
- CSV, SSE, health, and provider callback exceptions retain their documented
  media-specific behavior.

## Remaining blocker

The untracked `tests/test_p1_5_refund_flows.py` remains user-owned and was not
changed; it still has a missing fixture and is excluded from the verified count.
