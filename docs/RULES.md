# Active rules

- Preflight requires `app/`, `db/`, and `pyproject.toml`.
- Start task 01–05 work from the latest pushed remote commit on `tasks-01-05`.
- Preserve local work; do not reset, discard, or overwrite it without approval.
- Write `docs/gap-report.md` before application edits.
- Follow the senior review in `LeakeyBid_Prioritized_Backend_Tasks.docx`.
- Backend only. Do not edit UI applications.
- Never invent external keys, tenants, policies, limits, or product rules.
- Production refuses fake providers, development services, and placeholder keys.
- Mark every mocked check `MOCK`; never expose OTPs in responses, logs, or traces.
- Bidder OTP belongs in Keycloak. Remove the FastAPI OTP implementation; do not
  preserve it as a target-state legacy path.
- JSON success uses `{"data": ...}` and explicit FastAPI response models.
- Errors use `{"error": {"code", "message", "details", "request_id"}}`.
- Decimal values are JSON strings.
- Health, provider callbacks, SSE, CSV, and file/204 routes require explicit
  media-type exceptions.
- Do not claim a test passed unless it was run.
- Historical build-phase tests do not define hardening scope. Classify tests
  before relying on them; stale tests for intentionally removed routes are not
  blockers and must not cause deprecated behavior to be restored.
- Test classification is authoritative in `docs/TEST_CLASSIFICATION.md`:
  `test_r1_*` is Phase 2 contract hardening; plain `test_phase0.py`–
  `test_phase6.py` is initial build-stage evidence.
