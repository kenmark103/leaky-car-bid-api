# Task 10 — Make listing writes versioned and retry-safe

## Outcome

Hardened the listing lifecycle as the dependency boundary for Tasks 11 and 12.
Draft creation now requires `Idempotency-Key`; the same key and payload replay
the original listing, while the same key with a different payload returns
`409 idempotency_conflict`.

## Lifecycle changes

- Listing creation uses a durable, actor-scoped idempotency table with a
  request hash and advisory transaction lock.
- Draft edits already use row versions; submit, review, publish, withdraw, and
  discard now use row-version predicates as well.
- A stale transition returns `409 stale_version` and does not mutate the row.
- Listing detail responses now include `blockers` and `permitted_actions` so
  the UI can explain why a draft cannot be submitted or what the next legal
  operation is.
- Status history and missing-shot approval binding remain part of the same
  transaction boundary.

## Acceptance evidence

`tests/acceptance/test_phase10_listing_lifecycle.py` covers idempotent replay,
conflicting key reuse, row-version propagation/stale refusal, and workflow
actions. The focused acceptance set has 18 passing tests. OpenAPI/R3A
regressions have 20 passing tests.

## Handoff to Tasks 11 and 12

Import must call the idempotent listing-create boundary and preserve
`import_row_id`. Media/capture must use the current listing row version and
yard-scoped resource checks; neither task should create an alternate listing
lifecycle or bypass these transitions.
