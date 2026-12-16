# Task 14 — Staff booking list and clerk actions

Implemented yard-scoped staff booking reads, clerk assignment, check-in,
completion, no-show, undo-no-show, and cancellation. Mutations use row-version
checks and return `409 stale_version` when the state changed.

Evidence: `tests/acceptance/test_phase13_15_bookings_notifications.py`, the
authorization regression suite, and the generated OpenAPI contract. Yard
Operations’ final assignment/no-show policy and a real two-yard journey remain
external handoff items.
