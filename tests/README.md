# Test layout

`tests/acceptance/` contains the current hardening/release acceptance suite.
Run it with:

```text
pytest -m acceptance tests/acceptance
```

The full inventory and history is documented in
`docs/TEST_CLASSIFICATION.md`. In particular, `test_r1_*` is Phase 2 contract
hardening, while plain `test_phase0.py` through `test_phase6.py` are initial
build-stage tests.

The older `test_phase*.py` files are historical build-phase regression tests.
They are not the acceptance definition for the current phase. A failure caused
by an intentionally removed route or contract is recorded as `STALE` or
`NOT APPLICABLE`; deprecated behavior must not be restored to satisfy it.
