# Task 15 — Booking notifications

Implemented committed booking confirmation enqueueing, reminder enqueueing,
notification templates, provider references, retryable failures, and worker
claiming with `FOR UPDATE SKIP LOCKED`. Delivery is recorded only after the
provider call succeeds; local SMS remains `MOCK`.

Evidence: `tests/acceptance/test_phase13_15_bookings_notifications.py` and
`pytest -m acceptance tests/acceptance` (`26 passed`). Real provider
acknowledgement, restart, and delivery-latency rehearsal are `NOT RUN`.
