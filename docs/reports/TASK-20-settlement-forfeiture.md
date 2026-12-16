# Task 20 — Settlement, overdue balances, and forfeiture controls

## Security findings

Sale instalments and fund allocations are authoritative in the database. The
existing ledger triggers recalculate instalment and sale state and reject
over-allocation. Automatic forfeiture or re-auction would be unsafe because
forfeitures require an approved second-person decision.

## Changes

- Sale API responses now expose exact instalments, due timestamps, paid amount,
  outstanding amount, paid-in-full time, and masked collector fields.
- Added additive migration `014_task20_settlement_read_model.sql` with a worker
  function that marks unpaid, due instalments `overdue`.
- The scheduler runs that overdue transition as an isolated retryable job.
- The job is deliberately non-destructive: default, forfeiture, and re-auction
  remain approval-controlled.

## Tests and evidence

- `tests/acceptance/test_phase20_settlement_contract.py`: **PASS (3)**; MOCK,
  contract/static safety checks.
- Full current acceptance suite: **PASS (36)**.
- OpenAPI drift and focused contract regressions: **PASS (22)** in the latest
  focused run.
- PostgreSQL 16 migration, overdue transition, late payment/reversal, exact
  ledger totals, and approved forfeiture journey: migration **PASS (REAL local
  PostgreSQL 16 existing-mode container)**; the data journey is **NOT RUN**.

## Remaining gap

The product must confirm the approved default/re-auction workflow: which staff
action creates the approval request, what sale/lot status changes follow
approval, and whether any balance or deposit exception is refundable. Those
choices must be encoded before an automatic forfeiture endpoint is added.

## UI handover

Sale responses expose `instalments[]`, `amount_paid`, and
`amount_outstanding`. Render the exact `due_at` and `status`; do not derive a
24-hour or 7-day deadline from the browser clock. `overdue` is a finance state,
not proof that forfeiture or re-auction has occurred. Collector name and ID are
masked fields only.
