# Task 18 — Provider-backed deposit payments

## Security and payment-safety finding

The current deposit and sale payment paths create an intent and dispatch M-Pesa
STK inside the same request transaction. A process failure during provider
dispatch can therefore roll back the intent, which does not satisfy the review's
commit-before-dispatch requirement. The provider interface also has no approved
STK-query or paybill operation.

## Status

**IMPLEMENTED / MOCK.** The approved design decision is now the contract:

1. Commit the intent as `created` with a dispatch outbox row and return the
   committed pending intent.
2. A worker claims it as `dispatching` and commits before calling the provider.
3. The provider call runs with no transaction open.
4. The result is committed as `pending`, `failed` only for definite rejection,
   or `unknown` for timeout/unclear outcomes.
5. A verified callback or status query moves the intent to `succeeded` or
   `failed`, with the existing ledger posting key preventing double posting.

An intent that reached `dispatching` is never automatically resent. Reconciliation
marks a stuck dispatch `unknown`; a new charge for the same obligation is blocked
until that outcome is reconciled. Each intent has a callback token. STK query is
now part of the provider interface, and signed paybill confirmation is supported.

## Tests

- `tests/acceptance/test_phase18_payment_dispatch.py`: **PASS (4)**; MOCK,
  including crash-before-provider and crash-after-provider-call boundaries,
  STK query, callback token, and no-resend assertions.
- Current acceptance suite: **PASS (40)**, MOCK/provider-independent.
- OpenAPI/R3A/auth regressions: **PASS (22)**.
- PostgreSQL 16 existing-mode migration including extension 015: **PASS
  (REAL local container)**.
- Real provider dispatch/callback/query: **NOT RUN**; configured provider
  credentials/sandbox are not part of this environment.

## UI handover

Frontend must treat the initial response as pending and poll the payment intent
resource. Render `created`/`dispatching`/`pending` as awaiting provider,
`succeeded` as cleared, `failed` as rejected, and `unknown` as “payment outcome
needs reconciliation”; do not offer a blind retry while unknown.
