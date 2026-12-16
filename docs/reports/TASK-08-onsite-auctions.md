# Task 08 — Keep 1A onsite auctions out of the online engine

## Outcome

Added an explicit auction mode: `onsite` or `online`. New auctions default to
`onsite` through the API, which is the safe 1A behavior. Existing baseline
auctions are migrated as `online` for backwards compatibility. Onsite auctions remain visible in the
public catalogue so bidders can see the vehicle, auction date/time, and yard,
but they cannot enter the online bidding or deposit engine.

## Enforcement

- The scheduler cannot transition an onsite auction to `live`.
- The bidder deposit quote and create paths refuse onsite lots with the stable
  `online_bidding_disabled` error.
- The bidding eligibility path reports `onsite_auction` and `can_bid: false`.
- PostgreSQL triggers protect the actual write boundary for direct or retried
  deposit and bid attempts, including calls that bypass the service layer.
- Auction mode is included in public/admin auction projections and bidder
  eligibility/deposit projections.
- The mode is not editable after creation, preventing a published 1A event
  from being converted into an online event through a draft edit.

## Acceptance evidence

`tests/acceptance/test_phase8_onsite_auction.py` covers safe defaulting,
explicit online opt-in, onsite bid refusal, and onsite deposit refusal. These
are mock-backed checks of the service boundary. The migration is additive and
is designed for both fresh and existing databases under `scripts/migrate.py`.

## Required final rehearsal

Run the new migration against PostgreSQL 16, seed an onsite auction with lots,
publish it, advance the staging clock, and assert that the scheduler leaves it
published. Then call the deposit and bid endpoints and assert stable refusal
codes plus unchanged auction/lot rows. Repeat publication and lot ordering to
prove idempotent refusal behavior.
