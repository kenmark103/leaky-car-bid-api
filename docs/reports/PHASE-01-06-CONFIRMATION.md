# Phase 01 06 confirmation

## Security findings

Phases 1–6 are technically represented and their current acceptance path passes
against local PostgreSQL 16. The evidence deliberately does not close the
external identity, SMS, Product/Legal, Entra, or browser gates. Historical
`test_phase0.py` through `test_phase6.py` files are treated as regression
evidence only, per `docs/TEST_CLASSIFICATION.md`.

## Confirmation matrix

| Phase | Implementation evidence | Current test evidence | Result |
|---|---|---|---|
| 1 | `pyproject.toml`, `docker-compose.yml`, `.github/workflows/ci.yml`, `app/core/config.py`, migration scripts | `tests/test_phase1_setup_unit.py`; current acceptance/release checks | PASS / REAL local PostgreSQL 16 container for this session. CI remote execution and clean external checkout NOT RUN. |
| 2 | `app/core/http.py`, `app/core/openapi.py`, `app/api_contracts/`, route response models, `docs/openapi.json` | `tests/test_openapi_contract.py`, `tests/test_r3a_contract.py`, `tests/test_r3a6_authorization.py` | PASS: 22 focused contract/authorization tests. |
| 3 | `app/core/oidc.py`, `app/core/deps.py`, `app/modules/auth_staff/`, staff identity migration | `tests/test_phase3_oidc.py` and R3A authorization regression | PASS / MOCK token fixtures. Real Keycloak/Entra tenant, MFA, binding and browser cookie checks EXTERNAL/NOT RUN. |
| 4 | `infra/keycloak/sms-extension/`, bidder realm flow, provider guards, removed API OTP routes | provider design report, realm/provider source inspection, contract route-removal regression | PARTIAL / MOCK provider compiles/loads. Identity-owner policy approval, realm acceptance with test sink, and real Africa's Talking delivery EXTERNAL/NOT RUN. |
| 5 | `db/extensions/008_bidder_onboarding.sql`, `app/modules/auth_bidder/`, documents routes/services and terms transaction | `tests/acceptance/test_phase6_tasks_01_05.py`; current acceptance suite | PASS / MOCK verified Keycloak-shaped claim and seeded terms; Product/Legal policy and real Keycloak remain EXTERNAL. |
| 6 | Integrated acceptance fixture and reports | `pytest -q -m acceptance tests/acceptance` | 52 passed. PASS / REAL local PostgreSQL fixture, MOCK identity/provider/policy. |

## Phase-specific requirements and gaps

### Phase 1

Packaging/dependency pinning, fresh/existing migration modes, readiness, CI
definitions, least-privilege database settings, and production refusal guards
are present. The report evidence is `TASK-01-*`. Remote CI execution and an
independent clean checkout remain NOT RUN.

### Phase 2

The success/error envelope, decimal-string serialization, explicit DTOs,
special media-type exceptions, status/error coverage, and checked-in OpenAPI
drift check pass in the focused suite. This is current contract regression
evidence, not browser evidence.

### Phase 3

Issuer, audience, signature, expiry, realm, and database-derived role/yard
paths are implemented. Token exchange/cookie placement is intentionally at the
application-server boundary. Entra tenant, MFA policy, first-login binding, and
real browser logout/session tests remain EXTERNAL.

### Phase 4

The API-owned OTP routes and response dependencies are removed from the active
target path, and the Keycloak SPI/provider boundary exists. The flow is not
release-complete: provider policy, sender configuration, extension approval,
realm import acceptance, and real SMS are EXTERNAL.

### Phase 5

Onboarding is retry-safe, resumable, private-document aware, and validates the
displayed terms version in the write transaction. The acceptance fixture proves
one profile and one acceptance on retry and rejects unseen terms. ID timing,
company evidence, terms ownership, and bidder recovery/phone-change behavior
remain Product/Legal/identity decisions.

### Phase 6

The complete 01–05 backend path passes in the current acceptance suite. It uses
a verified Keycloak-shaped mock claim, seeded terms, and local test fixtures;
it is not a real Keycloak, Entra, SMS, or UI sign-off.

## Tests and exact counts

- `pytest -q -m acceptance tests/acceptance`: **52 passed**.
- `pytest -q tests/test_openapi_contract.py tests/test_r3a_contract.py tests/test_r3a6_authorization.py`: **22 passed**.
- `python -m compileall -q app tests/acceptance`: **PASS**.
- `git diff --check`: **PASS**.
- `ruff check .`: **573 diagnostics after the safe first pass**; no unsafe
  fixes applied.

## Frontend/UI handover

The UI must use the Keycloak application-session boundary, `/auth/staff/me`,
the bidder onboarding/terms/document endpoints, and the response/error envelope
already documented in `docs/ui-handover.md`. It must expose unresolved identity,
provider, policy, and terms states as pending or blocked states rather than fake
success. No UI application was edited.

