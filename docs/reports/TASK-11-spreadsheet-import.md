# Task 11 — Spreadsheet import

## Security findings

- Uploaded rows are reduced to the approved import fields before persistence;
  common identity, banking, contact, storage, and private-note columns are not
  retained in `import_rows.raw`.
- Imported listings use the Task 10 listing-create boundary and a deterministic
  `import:{batch_id}:{row_id}` idempotency key. Direct listing SQL is not used by
  the import commit path.
- Existing chassis numbers and duplicates within the same batch are reported as
  row-level duplicates and are not imported.

## Changes

- Added first-worksheet XLSX parsing using the standard library, alongside CSV.
- Preserved column mapping, row validation, duplicate detection, and correction
  workflow for both formats.
- Made an already-imported batch commit replay-safe by returning its recorded
  imported listings.
- Linked successfully created listings back to their import rows after the
  shared listing-create boundary returns.

## Verification

| Check | Result | Classification |
|---|---|---|
| `pytest -q tests/acceptance/test_phase11_spreadsheet_import.py` | PASS | MOCK/unit boundary |
| `pytest -q tests/acceptance/test_phase10_listing_lifecycle.py tests/test_dto_hardening.py` | PASS (8) | Task 10 regression / contract regression |
| PostgreSQL import journey | NOT RUN | Requires PostgreSQL fixture |
| Real XLSX upload through API | NOT RUN | Requires PostgreSQL fixture and storage setup |

## Remaining gap

The PostgreSQL-backed mixed-good/bad-row journey should be rerun in CI or a
seeded staging environment. The UI must consume the batch status and row-level
`error`/`duplicate` results before enabling commit.
