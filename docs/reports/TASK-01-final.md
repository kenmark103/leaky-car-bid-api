# TASK-01 final report

## Scope

Reproducible setup for OPS-01, OPS-02, OPS-03, and QA-01. Provider and
identity integrations remain local `MOCK` infrastructure as required by the
senior review.

## Changes

- Pinned the Python runtime, direct dependencies, PostgreSQL image, and
  Keycloak image.
- Fixed setuptools discovery to package `app` without accidentally packaging
  `db` as a Python namespace.
- Added PostgreSQL 16, Keycloak, and API Compose topology.
- Added separate importable staff and bidder Keycloak realms with PKCE.
- Added environment placeholders and production startup refusal for fake
  providers, local storage, placeholder secrets, and missing enabled issuers.
- Added safe `fresh` and `existing` migration modes with checksum tracking.
- Added CI gates for clean installation, Compose validation, migrations,
  readiness, and tests.
- Stabilized the async integration-test harness with one session event loop;
  this is test infrastructure only and does not change application behavior.

## Verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| Clean package build | Wheel builds from `pyproject.toml` | Built in Python 3.12.8 container | PASS |
| Dependency integrity | No broken requirements | `pip check`: no broken requirements | PASS |
| Compose validation | Valid service graph | `docker compose config --quiet` | PASS |
| Keycloak import | Both realms load | Staff and bidder realms imported; service healthy | PASS / MOCK |
| Fresh migration | Baseline and extensions apply | Completed in isolated PostgreSQL 16 database | PASS |
| Existing migration and rerun | Additive and idempotent | Both completed successfully | PASS |
| API readiness | HTTP 200 and all pools healthy | Health endpoint returned 200; all five pools `ok` | PASS |
| Setup unit tests | Configuration guards pass | 7 passed | PASS |
| Phase 0–1 integration tests | Existing behavior remains green | 13 passed | PASS |
| Phase 2–6 integration tests | Existing behavior remains green | 22 passed | PASS |
| GitHub Actions execution | CI completes remotely | Not available from this workstation | NOT RUN |

## Known baseline items

- The full repository run still contains the pre-existing response-contract
  assertion for `GET /api/v1/admin/roles`; that is Phase 2 scope.
- The untracked `tests/test_p1_5_refund_flows.py` is user-owned and was not
  staged or changed. It has a missing fixture and is outside TASK-01.
- Pydantic emits existing protected-namespace warnings for `model_*` fields;
  these do not fail the Phase 1 checks.
- Entra and SMS credentials/provider behavior are not real integrations here;
  those remain `MOCK` or `EXTERNAL` and are documented for later phases.

## Status

TASK-01 implementation is complete on `tasks-01-05`. No API OTP code was
changed; OTP replacement is TASK-04 and remains intentionally pending.
