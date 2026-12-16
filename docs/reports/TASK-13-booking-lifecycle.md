# Task 13 — Viewing availability and booking lifecycle

Implemented public slot availability, capacity-aware booking creation,
bidder cancellation, atomic move-in-place, and retry-safe booking creation.
The booking ID and selected lots remain stable across a successful move.

Evidence: `tests/acceptance/test_phase13_15_bookings_notifications.py` and
`tests/test_openapi_contract.py`. Current acceptance is `MOCK`; PostgreSQL
capacity-race and Nairobi-time browser checks are `NOT RUN`.
