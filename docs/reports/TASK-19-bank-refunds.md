# Task 19 — Bank matching and refund controls

## Security findings

The database already enforces one live refund payout, confirmed-failure-only
retry, immutable payout attempt identity, and one journal posting on successful
completion. The API had two gaps: bidder refund creation returned only an ID
despite a full response model, and the payout idempotency key was ignored.

## Changes

- Refund creation now checks that the requested deposit belongs to the current
  bidder before invoking the `SECURITY DEFINER` database function.
- Refund creation reads back and returns the complete refund resource, including
  masked destination, status, and exact deadline.
- Payout start now uses the shared idempotency store scoped to the refund and
  returns the original attempt on replay.
- `Refund.due_by` is now an exact `date-time`, preserving the database's 24-hour
  deadline for frontend countdowns.

## Tests and evidence

- `tests/acceptance/test_phase19_refund_contract.py`: **PASS (2)**; MOCK,
  provider-independent contract checks.
- `tests/test_openapi_contract.py`, `tests/test_r3a_contract.py`, and
  `tests/test_r3a6_authorization.py`: **PASS (22 combined in the focused run)**.
- Full current acceptance suite: **PASS (36)**.
- Live PostgreSQL refund creation, payout replay, bank statement matching, and
  provider settlement: **NOT RUN** in this environment.
- PostgreSQL 16 existing-mode migration: **PASS (REAL local container)**.

## Remaining gap

The review's bank maker-checker journey still needs a PostgreSQL-backed test
proving exact statement-line/amount matching, independent approval, mismatch and
unknown-refund handling, and payout acceptance only after verified settlement.
No provider success is simulated as REAL.

## UI handover

`POST /api/v1/me/refunds` now returns `data` containing the complete refund and
an exact `due_by` timestamp. Payout screens must treat `initiated`, `sent`,
`failed`, `exception`, and `completed` as distinct states. Reuse the same
`Idempotency-Key` for a network retry; do not create a second payout attempt.
Never display unmasked destination data.
