# Task 22 — Gate pass scanning and one-time release

## Security findings

The database already locked the sale before scanning, required zero outstanding
balance and paid sale state, checked collector ID and plate, recorded every scan,
revoked active passes after payment reversal, and prevented a second active pass
for the same sale. The missing boundary was binding the requested gate yard to
the sale's actual vehicle yard; the issue response also did not satisfy its full
DTO.

## Changes

- Added a database trigger that rejects gate-pass issuance or reissue when the
  pass yard differs from the sale's listing yard.
- Gate issuance now returns the complete pass resource plus the one-time token,
  rather than only an ID.
- Gate-pass reads expose sale status and authoritative outstanding amount while
  continuing to omit raw collector identity and QR token hashes.
- Issue and reissue validate that collector ID last-four matches the supplied
  collector ID number.

## Tests and evidence

- `tests/acceptance/test_phase22_gate_release.py`: **PASS (4)**; MOCK/static
  contract checks.
- Full current acceptance suite: **PASS (48)**.
- OpenAPI/R3A/auth regressions: **PASS (22)**.
- PostgreSQL 16 existing-mode migration with extension 017: **PASS (REAL
  local container)**.
- Seeded two-yard release, concurrent double scan, payment reversal, and old QR
  after reissue: **NOT RUN** in this phase suite.

## UI handover

Gate screens must show the sale's `sale_status` and exact
`amount_outstanding`. Issue/reissue must use the assigned sale yard. A scan is
released only on `result: valid`; handle `already_used`, `revoked`, `expired`,
`id_mismatch`, `plate_mismatch`, `checks_missing`, and wrong-yard refusal as
expected states. Never display raw collector IDs or QR token hashes.
