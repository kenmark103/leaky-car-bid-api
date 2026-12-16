# Next Session Brief — Coverage Sweep and Repository Cleanup

## Copy/paste prompt

Continue work in `C:\dev\leaky-car-bid-api`.

Read these first:

- `docs/AGENTS.md`
- `docs/RULES.md`
- `docs/IMPLEMENTATION_PLAN.md`
- `docs/TEST_CLASSIFICATION.md`
- `docs/gap-report.md`
- `docs/ui-handover.md`
- all reports under `docs/reports/`
- `docs/NEXT_SESSION_COVERAGE_AND_CLEANUP.md`

Do not reset, discard, or overwrite existing work. Backend only; do not edit UI
applications. Preserve the existing reporting style and clearly label every
result as `REAL`, `MOCK`, `NOT RUN`, `PARTIAL`, `BLOCKED`, or `EXTERNAL`.

The 23 implementation phases are already present in the workspace. This session
is a verification and hardening sweep before repository cleanup. Do not claim a
phase is complete merely because a route or module exists.

## Work order

### 1. Build the coverage inventory

Compare the senior review requirements, implementation, tests, and reports for
all phases 1–23.

For every requirement, record:

- implementation file/function;
- current test file and test classification;
- whether the test is current acceptance, regression, historical, MOCK, or REAL;
- whether PostgreSQL, Keycloak, provider, browser, or staging verification is
  still missing;
- the exact report/gap/UI-handover evidence.

Pay special attention to requirements deferred with wording such as “remains
external”, “not run”, “blocked”, “provider handover”, “staging required”, or
“product decision”. Do not silently convert those into DONE.

### 2. Test these modules explicitly

Inspect and test each of the following:

- `audit`
  - auditor-only authorization;
  - audit redaction and sensitive-field exclusion;
  - audit verification failures/success;
  - append-only behavior and export visibility.

- `auth_staff`
  - identity/session binding;
  - role and yard refresh;
  - revoked/expired sessions;
  - wrong issuer/realm/audience;
  - safe logout and no token leakage.

- `consignors`
  - ownership and permission boundaries;
  - yard scoping;
  - commission terms;
  - masked bank/contact fields;
  - deactivated consignor behavior.

- `imports`
  - CSV/XLSX limits and parsing;
  - private-column removal;
  - stable row errors;
  - duplicate detection;
  - inline corrections;
  - replay-safe commit and concurrent replay.

- `staff`
  - permission enforcement;
  - yard assignments;
  - activation/deactivation;
  - role changes;
  - sensitive-field masking;
  - cross-yard refusal.

- `watchlist`
  - bidder ownership;
  - create/list/remove;
  - duplicate/idempotent behavior;
  - unpublished/withdrawn lot behavior;
  - cross-bidder access refusal.

Use separate focused files where that makes classification clearer. Do not
force unrelated tests into the financial Phase 23 test file. If a test supports
an earlier phase, label it as supplemental or regression evidence and map it to
that phase.

### 3. Confirm Phases 1–6

Create a dedicated confirmation report for Phases 1–6. Confirm separately:

- Phase 1: packaging, dependencies, PostgreSQL migration modes, readiness, CI,
  production guards.
- Phase 2: response envelope, error envelope, decimal serialization, explicit
  DTOs, OpenAPI drift, status coverage.
- Phase 3: staff Keycloak/OIDC validation, issuer/audience/realm checks, local
  identity binding, roles and yards.
- Phase 4: bidder phone verification ownership, OTP removal, Keycloak extension
  boundary, resend/attempt policy, provider dependency.
- Phase 5: onboarding retry safety, resumability, private documents, terms
  versioning, policy-dependent ID/company evidence.
- Phase 6: integrated 01–05 journey and which steps are MOCK versus REAL.

Use evidence from existing tests and reports, but do not classify historical
`test_phase0.py`–`test_phase6.py` as current hardening acceptance unless the test
classification explicitly permits it.

### 4. Run the appropriate test suites

At minimum, run and record:

```powershell
pytest -q -m acceptance tests/acceptance
pytest -q tests/test_openapi_contract.py tests/test_r3a_contract.py tests/test_r3a6_authorization.py
python -m compileall -q app tests/acceptance
git diff --check
```

Run relevant historical tests only as regression evidence. If PostgreSQL is
available, run the existing migration mode and any safe database-backed tests.
Do not claim provider, Keycloak, email, SMS, browser, or load tests as REAL
without the required environment.

### 5. Update documentation using the established pattern

Create:

- `docs/reports/CROSS-MODULE-COVERAGE-SWEEP.md`
- `docs/reports/PHASE-01-06-CONFIRMATION.md`

Each report must contain:

1. security findings;
2. implementation evidence;
3. tests run and classifications;
4. passed/failed/not-run results;
5. remaining gaps and external decisions;
6. frontend/UI handover.

Update `docs/gap-report.md` with separate entries for each inspected module and
for the Phase 1–6 confirmation. Update `docs/ui-handover.md` with only the
frontend-relevant contracts and unresolved states. Do not edit UI applications.

### 6. Perform cleanup only after coverage is stable

After tests and reports are complete:

- run `ruff check .` diagnostically if Ruff is installed;
- do not auto-apply or commit Ruff changes;
- inspect DTO arrangements manually;
- remove only clearly dead imports, duplicate helpers, and accidental clutter;
- keep response models and related DTOs grouped consistently;
- avoid broad formatting rewrites;
- rerun the acceptance, OpenAPI, regression, compile, and diff checks.

Record cleanup findings separately. Functional changes and style-only changes
must remain distinguishable.

## Stop conditions and design decisions

Stop and ask for direction if any test or cleanup requires inventing:

- a product policy;
- an external provider contract;
- a Keycloak/Entra rule;
- a PDF/email/SMS delivery behavior;
- a watchlist retention or notification policy;
- a new permission or tenant boundary;
- a status transition not already defined by the schema/review.

When blocked, document the exact decision needed and mark the result
`BLOCKED` or `EXTERNAL`; do not guess.

## Final handoff format

End with:

- concise list of implementation changes;
- tests and exact counts;
- PostgreSQL/Keycloak/provider status;
- Phase 1–6 confirmation summary;
- module coverage summary;
- cleanup findings and whether Ruff changes were applied;
- links to the two new reports, gap report, UI handover, and any new tests.
