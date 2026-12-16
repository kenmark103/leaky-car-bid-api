# Task 17 — Mocks-off release rehearsal

## Release contract

CI installs the package, validates Compose, runs PostgreSQL 16 fresh and
existing migrations, checks API readiness, executes backend tests, and checks
OpenAPI drift. The critical path is:

`staff sign-in → create/import draft → capture → review → publish → catalogue → book → check in → audit`

## Verification

| Check | Result | Classification |
|---|---|---|
| Current acceptance suite | PASS (31) | MOCK backend acceptance |
| OpenAPI/R3A/auth regressions | PASS (22) | Contract regression |
| CI migration/readiness gates | PRESENT | Review evidence |
| PostgreSQL 16 fresh/existing rehearsal | NOT RUN | CI/staging required |
| Real Keycloak staff/bidder browser journey | NOT RUN | Staging required |
| Real SMS/provider delivery | NOT RUN | Provider handover required |

The mocks-off release remains blocked until the named identity, database,
provider, and browser rehearsals are completed with redacted request IDs and
database/audit assertions.
