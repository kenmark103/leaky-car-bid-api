# Standing rules (read before every phase)

GOAL: every JSON endpoint returns {"data": ...}, is validated by an explicit
FastAPI response_model (no generic fallback models), and is documented
accurately in OpenAPI, so docs/openapi.json can be regenerated as a
trustworthy contract.

CONTRACT
- Success = {"data": resource}; lists = {"data": {"items": [], "next_cursor": null}}.
- Errors = {"error": {"code","message","details","request_id"}}.
- Decimal = JSON string everywhere, including inside error details.
- /health stays unwrapped. hooks/mpesa keeps the provider shape. SSE and CSV
  are outside the envelope.
- Never return a Response object from a JSON success route. Sole exception:
  the bid rejection branch returns error_response() deliberately.

PROCESS
- One commit per sub-step, message prefixed with the sub-step id.
- Full suite green after every commit; report counts before/after.
- If something is ambiguous or you cannot verify it, STOP that item and list
  it under Open questions. Do not guess. Never claim a test or check you did
  not run. "Not run" is an acceptable answer; a false "passed" is not.
- No refactors, no formatting-only changes, no new dependencies.
- docs/openapi.json is not edited or regenerated until the ENDGAME phase.
- Migrations only when a phase says so; show the SQL in the report.
- Reports go in docs/reports/<phase>.md. The top of every report is the
  findings section, security findings first. Print only the sections the
  phase asks for.

MIGRATING AN ADMIN/YARD ROUTE (used from the batch phases on)
In ONE commit per module: ok() -> wrap(); explicit response_model replacing
the fallback; status code in the decorator (dynamic status via an injected
Response parameter); per-surface error constants; diff what the service
returns against the model and list every field dropped. Fix the model to
match real output; never strip output to pass validation.

SENSITIVE (must never appear in any response body)
id_number_enc, id_number_hash, mfa_secret_enc, refresh-token hashes,
invite_token_hash, qr_token_hash, collector_id_hash, source_account_enc,
raw provider payloads, idempotency keys, storage keys, sha256 columns,
secrets/API keys of any kind.