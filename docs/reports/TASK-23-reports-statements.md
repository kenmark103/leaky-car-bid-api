# Task 23 — Reconciled reports and consignor statements

## Security findings

Ledger entries, payments, reversals, sale balances, and statement version
records are database-owned. The previous statement preview used sale status as
a proxy for payment completion, which could disagree with allocations or a
reversal. Sent statements also lacked a database immutability guard and durable
delivery handoff.

## Changes

- Statement preview now derives buyer-paid-in-full from
  `lb.sale_outstanding(s.id) = 0`, including late payment and reversal effects.
- Added an advisory lock around statement version allocation for one consignor
  and auction, preventing concurrent duplicate versions.
- Added `/admin/reports/ledger-reconciliation`, restricted to reporting
  permission, exposing ledger debit/credit totals, payment/reversal totals, and
  sale due/outstanding totals.
- Added `statement_delivery_outbox`, queued when a statement becomes sent.
- Sent statements are immutable; corrections must create a new version.
- The worker claims delivery queue attempts with `SKIP LOCKED` and retry limits.
  PDF rendering and email transport remain an external adapter and are not
  represented as fake delivery success.

## Tests and evidence

- `tests/acceptance/test_phase23_reports_statements.py`: **PASS (4)**; MOCK/static
  contract and safety checks.
- Full current acceptance suite: **PASS (52)**.
- OpenAPI/R3A/auth regressions: **PASS (22)** after artifact regeneration.
- PostgreSQL 16 existing-mode migration with extension 018: **PASS (REAL local
  container)**.
- Seeded ledger/reversal report values, statement PDF rendering, and real inbox
  delivery: **NOT RUN**.

## UI handover

Use `/admin/reports/ledger-reconciliation` for finance reconciliation; do not
recompute totals from CSV rows in the browser. A sent statement is immutable.
Display its version and supersession chain; corrections appear as a new version.
Delivery is asynchronous: show queued, retrying, failed, or delivered based on
backend state, and do not claim inbox delivery until the external adapter
acknowledges it.
