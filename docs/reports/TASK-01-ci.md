# TASK-01 CI sub-step

## Security findings

- CI uses development-only fake provider values and labels the job `MOCK`.
- CI secrets are test values, not production credentials.
- The workflow runs the non-destructive existing migration after the fresh
  migration, proving the two paths execute in one job.
- Services are stopped with volume cleanup after the job.

## Changes

- Added `.github/workflows/ci.yml` for Python 3.12.8, PostgreSQL 16.6, local
  Keycloak, fresh/existing migrations, readiness, and backend tests.

## Verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| Workflow YAML inspection | Valid job structure and ordered gates | File added; GitHub runner not available locally | NOT RUN |
| Local Compose config | Exit 0 | Exit 0 | PASS |
| GitHub CI execution | Clean install, migration, readiness, tests | Not available from this workstation | NOT RUN |

Integration label: all identity/provider checks in this workflow are `MOCK`.
