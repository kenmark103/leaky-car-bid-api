# TASK-01 packaging sub-step

## Security findings

- Package discovery is now explicit and limited to `app*`; the `db` directory is
  not installed as an accidental namespace package.
- No secrets or runtime behavior changed.

## Changes

- Added explicit setuptools build metadata.
- Restricted the supported interpreter to Python 3.12.
- Replaced lower-bound runtime and development dependencies with exact pins.
- Added explicit package discovery with `namespaces = false` and `include = ["app*"]`.

## Verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| `pip wheel` under host Python 3.14 | Refuse unsupported interpreter | Refused because project requires Python 3.12 | PASS, expected guard |
| Wheel build with `--ignore-requires-python --no-cache-dir` | Build only `app*` | Build log included `app`, `app.api_contracts`, `app.core`, `app.integrations`, and `app.modules`; no `db` package | PARTIAL: final wheel copy was blocked by sandbox temp-cache permissions |
| Application tests | Existing suite remains green | NOT RUN; database service is not available in this environment | NOT RUN |

## Remaining Phase 1 work

- Validate `pip install .[dev]` inside the pinned Python 3.12 Docker image.
- Pin Docker image tags/digests.
- Add migration/readiness checks, Keycloak Compose service, production guards,
  and CI.

Integration label: `NOT RUN` for database-dependent checks; no external
integration was contacted.
