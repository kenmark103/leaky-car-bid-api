# Test classification

This classification is the active test map for hardening and release work. Test
filenames from earlier work are historical evidence; they do not redefine the
current phase acceptance criteria.

## Current acceptance

| Path | Meaning | Use |
|---|---|---|
| `tests/acceptance/test_phase6_tasks_01_05.py` | Phase 6 acceptance for tasks 01–05 using explicitly mocked Keycloak/policy inputs | Current acceptance command: `pytest -m acceptance tests/acceptance` |

## Phase 2 contract hardening

The `r1` tests were created during Phase 2 HTTP/OpenAPI contract hardening:

| Path | Coverage |
|---|---|
| `tests/test_r1_foundation.py` | Typed response-model foundation and decimal serialization |
| `tests/test_r1_contract.py` | Migrated public response contract and envelope behavior |
| `tests/test_openapi_contract.py` | OpenAPI route/schema contract and artifact drift |
| `tests/test_dto_hardening.py` | Field-level DTO and sensitive-field projections |
| `tests/test_task02_contract.py` | Runtime HTTP error/envelope contract |

These are contract-hardening regressions, not initial build tests.

## Initial build-stage tests

The plain numbered phase files were written during the initial build stage:

| Path | Build coverage |
|---|---|
| `tests/test_phase0.py` | Baseline health and database setup |
| `tests/test_phase1_setup_unit.py` | Setup/configuration unit checks |
| `tests/test_phase1.py` | Legacy bidder/staff authentication flow |
| `tests/test_phase2.py` | Catalogue and seed flow |
| `tests/test_phase3.py` | Listing, media, and capture flow |
| `tests/test_phase3_oidc.py` | Early OIDC validator checks |
| `tests/test_phase4.py` | Auction/listing build flow |
| `tests/test_phase5.py` | Deposit/payment build flow |
| `tests/test_phase6.py` | Live bidding/realtime build flow |

These remain useful regression evidence where their routes still exist. Tests
that call intentionally removed legacy authentication routes are stale for the
current target and must be reported as `STALE` or `NOT APPLICABLE`, never fixed
by restoring retired behavior.

## Later hardening and focused regression

| Path | Classification |
|---|---|
| `tests/test_r2_6_literals.py` | Later response-contract literal alignment hardening |
| `tests/test_r2_7_contract.py` | Later bidding refusal/error contract hardening |
| `tests/test_r3a_contract.py` | Later identity/authorization contract hardening |
| `tests/test_r3a6_authorization.py` | Later authorization hardening |
| `tests/test_r3a6_filtering.py` | Later sensitive-field filtering hardening |
| `tests/test_r3a6_secrets.py` | Later secret exposure hardening |
| `tests/test_auth_hardening.py` | Focused rate-limit/auth hardening |
| `tests/test_p1_5_refund_flows.py` | Focused post-build refund regression |

## Support files

`tests/conftest.py`, `tests/utils.py`, `tests/contract_fixtures.py`, and package
`__init__.py` files provide fixtures or shared data. They are not acceptance
suites themselves.

## Selection rules

- Phase acceptance: run only the current `tests/acceptance/` suite plus the
  specifically named contract-hardening regressions required by the phase.
- Phase 2 contract regression: `pytest -q tests/test_r1_*.py tests/test_openapi_contract.py tests/test_dto_hardening.py tests/test_task02_contract.py`.
- Initial-build regression: run plain `tests/test_phase*.py` only when the
  relevant historical behavior is intentionally in scope.
- Do not run all historical tests as a release gate without classifying each
  failure against the current target.
