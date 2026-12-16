# Task 09 — Serve the published catalogue

## Outcome

Hardened `/public/lots` and `/public/lots/{lot_id}` as the published catalogue
boundary. Only lots attached to published/live/paused auctions, with
non-withdrawn and non-discarded listings, are searchable or directly visible.
Withdrawn lots and unpublished auction inventory remain absent.

## Catalogue contract

The search endpoint now supports the agreed server-side filters:

- make and model;
- running condition and vehicle category;
- yard;
- auction date range;
- year range; and
- price-guide range, using the listing's `price_guide_min`/`price_guide_max`,
  not the opening bid.

It retains deterministic closing/newest/price sorting and pagination, and adds
matching facet counts for makes, models, yards, conditions, categories, and
auction dates.

## Public data safety

Public lot projections do not select reserve, valuation, consignor, chassis,
private documents, or staff-only fields. Detail responses expose processed
public media through storage URLs and expose only signed, public PDF documents
whose newer public version does not supersede them. Storage keys are removed
from the response.

## Acceptance evidence

`tests/acceptance/test_phase9_catalogue.py` covers filter forwarding and date
validation, true price-guide inputs, and signed public media/PDF response
shaping. The Phase 9 suite is mock-backed; the existing database-backed Phase 4
catalogue tests remain initial-build history and are not counted as hardening
evidence.

## Remaining release rehearsal

Seed published, draft, and withdrawn fixtures in PostgreSQL 16; verify the
same filters and facet counts through the browser, confirm a withdrawn URL's
approved response, and attach a redacted response snapshot. Review the query
plan once catalogue volume is representative.
