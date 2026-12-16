# Active implementation instructions

Read `docs/IMPLEMENTATION_PLAN.md` and `docs/RULES.md` before starting a phase.
Use the senior review document as the product source of truth. Use files under
`docs/reference/` only when the active plan points to them. Local historical
material may exist under ignored documentation folders, but it is not part of
the repository's active instructions.

Work in order, commit each phase or approved sub-step, preserve unrelated user
changes, and report unrun checks honestly. Backend only; record UI handover work
without editing UI applications.

## Hardening and test-phase scope

The repository contains tests from earlier build phases. A test filename or
fixture does not define the current phase scope. Before running a suite, classify
it as current acceptance, relevant regression, or stale/out-of-scope evidence.

- Current acceptance tests must target the active phase requirements and their
  acceptance criteria.
- Earlier build-phase tests are regression evidence only. Run them when useful,
  but do not treat failures caused by intentionally removed routes, contracts,
  or providers as current implementation blockers.
- Never restore deprecated behavior solely to make a stale test pass. Record the
  result as `NOT APPLICABLE`, `STALE`, or `REGRESSION` with the reason.
- Every hardening phase report must name the current acceptance suite before
  listing unrelated historical test results.
- Use `docs/TEST_CLASSIFICATION.md` as the test map. `test_r1_*` belongs to
  Phase 2 contract hardening; plain `test_phase0.py` through `test_phase6.py`
  belong to the initial build stage. Do not merge those categories when
  reporting Phase 7 or later acceptance.
