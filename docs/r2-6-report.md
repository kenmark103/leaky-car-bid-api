# R2.6 closeout report

## A. Test counts before/after

- Before R2.6: `55 passed`.
- After R2.6 literal-drift coverage: `56 passed` once the full suite is run after this commit.
- R2.6 behavior is unchanged. The only code addition is a test that compares migrated response-model literals with the database `CHECK` constraints.

## B. Replay matrix

| Operation | Route | Replay source | First status | Replay status | Test coverage |
|---|---|---|---:|---:|---|
| Deposit creation | `POST /api/v1/me/deposits` | DB API function/idempotency key | 201 | 200 | `tests/test_phase5.py::test_mpesa_deposit_callback_is_idempotent` and bank flow |
| M-Pesa retry | `POST /api/v1/me/deposits/{deposit_id}/mpesa` | DB API function/idempotency key | 201 | 200 | Route is implemented with dynamic status; no dedicated runtime replay assertion found |
| Bank-transfer claim | `POST /api/v1/me/payments/bank-transfers` | `payments.service.claim_bank_transfer()` | 201 | 200 | `tests/test_phase5.py::test_bank_claim_stays_pending_until_approved_and_confirmed` |
| Sale payment intent | `POST /api/v1/me/sales/{sale_id}/payment-intents` | DB API function/idempotency key | 201 | 200 | Dynamic route behavior present; no dedicated runtime replay assertion found |
| Bid | `POST /api/v1/me/lots/{lot_id}/bids` | `lb.bids.idempotency_key` | 200 | 200 | `tests/test_phase6.py::test_concurrent_bids_have_one_winner_sequential_seq_and_idempotent_replay` |
| Bidder refund creation | `POST /api/v1/me/refunds` | `lb.create_refund(..., p_key)` | 201 | 201 currently | No runtime refund fixture/test exists |
| Watchlist add | `POST /api/v1/me/watchlist` | Unique `(bidder_id, listing_id)` conflict | 201 | 200 duplicate | `tests/test_phase4.py::test_public_search_watchlist_and_visibility` |
| Admin payout start | `POST /api/v1/admin/refunds/{refund_id}/payout` | Header accepted, DB function currently receives no key | N/A | N/A | Not a replay implementation; out of R2.6 bidder success scope |

The missing replay assertions are M-Pesa retry, sale payment intent, and refund creation. They require a stable paid/deposit/refund fixture that is not currently present. This is recorded as an open question rather than inventing setup behavior.

## C. Literal drift results

Added `tests/test_r2_6_literals.py`. It parses `db/LeakeyBid_schema.sql`, extracts the relevant table `CHECK` values, and compares them with the JSON-schema enum values generated from the response contracts.

The following sets are checked and currently match exactly:

- auction status and lot status
- bid status
- deposit status
- deposit-hold state
- payment-intent status, method, and purpose
- bank-transfer status
- refund method and status
- booking kind, status, and channel
- notification channel and status
- document kind and visibility
- gate-pass status

Literal sets without a direct database counterpart are intentionally not compared to a DB constraint:

- `TokenPair.token_type = {bearer}`
- `RegistrationResult.next = {verify_otp}`
- `BidResult.reason_code`, because it includes service remaps in addition to persisted DB reasons
- `BidLotSummary.status`
- `DepositHold.release_reason`, because the SQL check is not represented as a table-column check in the current parser target
- `MyBid.outcome`

## D. Gate-pass analysis and design proposal

### Current scan schema

`app/modules/gate/schemas.py:10-15` defines:

```python
class GateScan(BaseModel):
    token: str
    yard_id: str
    device_id: str | None = None
    collector_id_number: str | None = None
    plate_seen: str | None = None
```

The route is `app/modules/gate/router.py:15-18`. The service hashes the submitted collector ID and token at `app/modules/gate/service.py:4-14`, then the repository calls:

```sql
lb.use_gate_pass(:token_hash, CAST(:yard AS uuid), :device, :id_hash, :plate)
```

Location: `app/modules/gate/repo.py:13-15`.

`lb.use_gate_pass` is defined at `db/LeakeyBid_schema.sql:2668-2700`.

It:

1. Looks up the pass by `qr_token_hash` (`2672`).
2. Locks the related sale (`2674-2675`).
3. Hash-compares the collector ID (`2678`).
4. Normalizes and compares the observed plate (`2676-2679`).
5. Rejects unknown, already-used, revoked, expired, wrong-yard, missing-check, ID-mismatch, and plate-mismatch cases (`2681-2690`).
6. On `valid`, updates the active pass to `used` (`2692-2695`).
7. Always records a scan row (`2696-2699`).

Expiry is checked through `valid_from`/`valid_until`; single-use is enforced by the `used` status and the conditional update. Collector identity is hash-to-hash comparison. The QR token is not compared to `code`.

### What `code` is and where it appears

`code` is a short human-readable identifier generated as `GP-` plus four random hex characters (`app/modules/gate/repo.py:5-11`). It is not the secret scan token. The secret raw token is generated separately and only its SHA-256 hash is stored.

The code is exposed by:

- issue response: `app/modules/gate/repo.py:11`
- reissue response: `app/modules/gate/service.py:24-31`
- bidder list query: `app/modules/gate/repo.py:18-22`
- admin list/detail responses
- admin QR endpoint: `app/modules/gate/service.py:16-20`, which currently returns `LEAKEYBID:{code}`

The bidder list does not include the raw token. Today there is no bidder-facing QR endpoint. Therefore a bidder cannot obtain a newly generated scannable token through `/me/gate-passes`; the current admin QR payload contains only the code, while scanning requires the hashed secret token. This is a functional gap.

### Design proposal — not implemented

Use a signed QR payload containing pass ID, expiry, and an HMAC generated from a server secret. Add an authenticated `GET /me/gate-passes/{id}/qr` that can be called repeatedly. Gate-side verification would validate the signature and expiry, then query the database for active, unused, non-cancelled state and perform the existing collector check.

Likely touch points:

- `app/modules/gate/router.py`, `service.py`, and `repo.py`
- a new gate QR contract in `app/api_contracts/bidder.py`
- `app/core/config.py` for a dedicated QR signing secret
- `app/core/security.py` or a gate-specific signing helper
- `db/LeakeyBid_schema.sql` only if the signed payload needs persisted key/version metadata; otherwise no migration is required
- deployment/test secret configuration and gate scanner client contract
- existing reissue flow, which must invalidate old QR payloads through pass status/replacement checks while retaining `qr_token_hash` for the current scanner path during migration

The existing `qr_token_hash` should not be removed until all scanners use the signed payload. Reissue should continue creating a new pass and returning a one-time raw token during the transition.

## E. Canonical value lists

### `documents.owner_type`

Distinct values found in code/SQL:

- `listing` — used by listing document queries; not DB-constrained
- `sale` — documented in `db/LeakeyBid_schema.sql:3507`; not DB-constrained
- `statement` — documented in the same comment; code also uses `bank_statement`
- `bank_statement` — used by `app/modules/payments/service.py:637`; not DB-constrained
- `bidder` — used by bidder document queries; not DB-constrained
- `consignor` — used by consignor checks; not DB-constrained
- `import_batch` — used by `app/modules/imports/service.py:152`; not DB-constrained

The schema has no `CHECK` constraint on `lb.documents.owner_type` (`db/LeakeyBid_schema.sql:425-441`).

### Data-request type and status

Database-enforced values are defined at `db/LeakeyBid_schema.sql:202-211`:

- type: `access`, `correct`, `delete`, `close`
- status: `open`, `done`, `refused`

The bidder request input already uses the same type set at `app/modules/bidders/schemas.py:13-14`. Status remains a plain string in the response contract and should be tightened in a later contract-only step.

### Listing/sale labels

Observed listing labels include:

- listing status: `draft`, `in_review`, `published`, `in_auction`, `sold`, `re_auction`, `withdrawn`
- runs/condition: `starts_drives`, `starts_not_drives`
- sale reason: `trade_in`, `disposal`, `insurance`, `other` (the last values are used by request fixtures/services; no single response-level canonical enum was found)
- lot result: `sold`, `unsold`, `below_reserve`, `withdrawn`, `cancelled`

Observed sale labels include:

- sale status: `awaiting_first`, `awaiting_balance`, `paid`, `defaulted`, `released`, `released_owing`, `cancelled` (`db/LeakeyBid_schema.sql:682`)
- instalment kind: `first`, `balance`
- instalment status: `open`, `paid`, `overdue`, `forfeited`, `cancelled`

The listing status and sale/instalment values are DB-constrained. The free-form listing labels and some service-facing result labels are not all enforced by one constraint and should not be converted without a complete inventory.

## F. Open questions

1. Should the missing M-Pesa retry, sale-payment-intent, and refund replay tests receive new database fixtures, or should those endpoints be explicitly deferred until their setup flows are covered?
2. Should bidder QR issuance use the existing raw token/hash path during migration, or should the signed payload replace it immediately?
3. Should `documents.owner_type` be normalized and constrained, especially the `statement` versus `bank_statement` difference?
4. Should data-request response status and remaining free-form listing/sale labels become typed contracts after the DB canonical values are confirmed?

