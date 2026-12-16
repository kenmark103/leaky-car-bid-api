# R2.7 bid-rejection report

## A. Test counts before/after

- Before R2.7: `56 passed`.
- After R2.7 implementation and contract tests: `59 passed`.
- Scope was limited to the bidding response path, bidder bid contract, and tests. `lb.place_bid` was not changed.

## B. Final reason → status/code table

The mapping is defined once in `app/modules/bidding/router.py` as `BID_REJECTION_ERRORS`. The route returns `error_response()` normally, so the dependency transaction can commit.

| Reason/code | HTTP status | Message | Test coverage |
|---|---:|---|---|
| `auction_not_live` | 409 | Bidding is not live for this auction. | `test_all_bid_reasons_have_the_decided_mapping_and_error_contract` |
| `auction_paused` | 409 | This auction is paused. | same parametrized contract test; existing phase-6 scenario |
| `lot_closed` | 409 | This lot is closed. | same parametrized contract test |
| `lot_withdrawn` | 409 | This lot has been withdrawn. | same parametrized contract test |
| `already_leading` | 409 | You are already the leading bidder on this lot. | same parametrized contract test; concurrent-bid scenario |
| `price_changed` | 409 | The price changed. Refresh and bid again. | same parametrized contract test; concurrent-bid scenario |
| `suspended` | 403 | Your bidder account is suspended. | same parametrized contract test |
| `not_eligible` | 403 | You are not eligible to bid on this lot. | same parametrized contract test |
| `deposit_missing` | 403 | A cleared deposit is required before bidding. | `test_eligibility_reasons_and_no_deposit_rejection` |
| `phone_not_verified` | 403 | Verify your mobile number before bidding. | same parametrized contract test |
| `terms_not_accepted` | 403 | Accept the current terms before bidding. | same parametrized contract test |
| `deposit_full` | 403 | Your deposit is already securing the maximum number of lots. | same parametrized contract test |
| `deposit_insufficient` | 403 | Your deposit does not have enough left for this lot. | same parametrized contract test |
| `below_increment` | 422 | Your bid is below the next allowed increment. | same parametrized contract test |

The DB-authoritative reason set is checked against the `lb.bids.reject_reason` constraint by `test_bid_db_reason_check_matches_the_reason_inventory`.

The error body is:

```json
{
  "error": {
    "code": "below_increment",
    "message": "Your bid is below the next allowed increment.",
    "details": {
      "bid_id": 42,
      "high_amount": "100000.00",
      "close_at": "2026-01-01T12:00:00+00:00",
      "min_next_bid": "105000.00"
    },
    "request_id": null
  }
}
```

## C. `min_next_bid` findings

The eligibility path already computes the value in `app/modules/bidding/service.py:41-63`:

```python
high = ctx.get("high_amount")
increment = ctx.get("increment")
next_min = ctx["opening_bid"] if high is None else Decimal(str(high)) + Decimal(str(increment or 0))
```

R2.7 reuses `_context_view(ctx)["minimum_next_bid"]` in `service.place_bid()` at `app/modules/bidding/service.py:161`, rather than introducing a second increment rule. The route adds it to error details only for `below_increment` and `price_changed`, formatting it as a decimal string.

No SQL change was required. If the DB later changes increment semantics independently, the safer long-term option is to extend `lb.place_bid`/`lb.bid_answer` to return the authoritative minimum directly; that remains deferred because the current eligibility computation is already available and the DB remains the rejection authority.

## D. Tests changed from the old 200 behavior

- `tests/test_phase6.py:108-124`: the bid helper now accepts 403/409/422 rejection responses and normalizes them for existing scenario assertions.
- `tests/test_phase6.py:275-293`: the no-deposit rejection now asserts HTTP 403, the error envelope, replay equality, and persistence in `lb.bids` using a separate database connection.
- Existing scenarios for paused auctions, concurrent price changes, and already-leading bids continue to pass through the helper.
- `tests/test_r2_7_contract.py` adds mapping coverage for all 14 public reason codes, decimal-string error details, DB-reason drift, and bid OpenAPI examples.
- The accepted branch remains HTTP 200 and is still validated by `BidResponse`, whose `accepted` and `status` fields now describe accepted bids only.

Replay behavior is now identical for a rejected key: the second call returns the same status and JSON body because `lb.place_bid` returns the stored answer through `lb.bid_answer` (`db/LeakeyBid_schema.sql:2403-2405`). A fresh attempt requires a fresh idempotency key. Reusing a key for another lot or bidder still raises the existing database exception from `db/LeakeyBid_schema.sql:2389-2390`; that behavior was not changed.

## E. Open questions

1. Runtime fixtures cover `deposit_missing` persistence and replay directly, while the remaining rejection reasons are covered by mapping/DB-drift tests rather than one independent integration fixture each. Should the suite add dedicated fixture builders for every DB branch?
2. The DB persists `not_eligible`, `auction_not_live`, and `lot_closed`, while the API can expose `deposit_missing`, `auction_paused`, and `lot_withdrawn` as service remaps. Should future audit tooling assert both the persisted reason and public code for every branch?
3. Should a reused idempotency key for a different lot/bidder become a structured 409 error instead of retaining the current mapped DB exception behavior?
4. `min_next_bid` is reused from the existing service context calculation. Should the database eventually return it directly from `lb.place_bid` to make the error detail fully DB-authoritative?

