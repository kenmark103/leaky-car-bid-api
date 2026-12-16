# Task 12 — Safe media and offline capture

## Outcome

Hardened listing media uploads and public delivery for yard capture and offline
reconnect. Uploads now validate file content against the declared MIME type,
retain the existing size and EXIF protections, and carry a durable capture
identity plus revision number.

## Capture safety

- `capture_id` makes a retry replay the original media instead of writing a
  second row or storage object.
- Reusing a capture ID with different bytes returns
  `409 idempotency_conflict`.
- A database trigger rejects an older revision when a newer non-rejected shot
  for the same listing and shot type already exists.
- Photo EXIF is stripped before hashing and storage.
- Client-declared MIME is checked against JPEG, PNG, WebP, and MP4 signatures;
  client headers alone are not trusted.
- Private/admin media responses expose signed URLs rather than raw storage
  keys.
- Public catalogue delivery now returns only processed, watermarked media.

## Acceptance evidence

`tests/acceptance/test_phase12_media_capture.py` covers MIME mismatch refusal,
same-capture replay without a second storage write, and changed-byte conflict.
The complete current acceptance set has 23 passing tests. OpenAPI/R3A contract
regressions remain the release gate.

## External handoff

The repository still needs a production malware scanner/video processor and a
storage/CDN signer with expiry semantics. The database migration is additive;
run fresh and existing PostgreSQL migration rehearsals before release.
