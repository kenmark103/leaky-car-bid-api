# Task 21 — Live events, bids, and incident controls

## Security findings

Bid acceptance, idempotency, anti-sniping, reserve handling, and incident
pause/resume are database-authoritative. The previous realtime layer had a
process-local SSE sequence and ignored `Last-Event-ID`, so reconnects could not
reliably resume an ordered stream.

## Changes

- Added durable `lb.live_events` with an identity-backed `event_id`, scoped lot
  and auction identifiers, safe public payloads, and replay indexes.
- Reworked bid, lot, and incident realtime triggers to persist an event before
  notifying listeners.
- Hub sequences now preserve database event IDs instead of creating a
  process-local ordering.
- SSE streams accept `Last-Event-ID`, replay scoped events in order, and skip
  duplicate queued events after reconnect.
- Existing database controls remain authoritative: bid idempotency and lot
  locking, anti-sniping extension, stable refusal reasons, reserve deadlines,
  and approval-bound incident resume.

## Tests and evidence

- `tests/acceptance/test_phase21_live_controls.py`: **PASS (4)**; MOCK/static
  contract and realtime sequencing checks.
- Full current acceptance suite: **PASS (44)**.
- Focused OpenAPI/R3A/auth regressions: **PASS (22)**.
- PostgreSQL 16 existing-mode migration including extension 016: **PASS (REAL
  local container)**.
- PostgreSQL replay/concurrent bid journey: **NOT RUN**; the current acceptance
  checks do not claim a seeded multi-session database race.
- Peak fan-out p95 measurement: **NOT RUN**; requires agreed production peak
  and a staging load environment.

## UI handover

Use the initial snapshot as authoritative, then consume SSE `id` values as the
database event cursor. Send the last received ID as `Last-Event-ID` when
reconnecting. A reconnect may replay updates; apply snapshots idempotently.
Render stable bid refusal codes such as `price_changed`, `deposit_full`,
`deposit_insufficient`, and `auction_paused` as state transitions, not generic
errors. Never display private bidder fields from the public event payload.
