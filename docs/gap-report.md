# Tasks 01–05 baseline gap report

Baseline branch: `tasks-01-05` from `origin/dev` at `769e447`.

Review source: `LeakeyBid_Prioritized_Backend_Tasks.docx` supplied by the
senior developer. Statuses are baseline findings only; they are not completion
claims.

## Task 01 — Reproducible setup

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Package discovery supports `app` and `db` | MISSING | `pyproject.toml:1-24` has no setuptools package-find configuration | Clean install must be proven and package selection must be explicit. |
| Dependencies and images are pinned | MISSING | `pyproject.toml:6-19` uses `>=`; `docker-compose.yml:5` pins only PostgreSQL major version | Choose reviewed exact versions and record upgrade procedure. |
| Fresh and existing PostgreSQL 16 migrations | PARTIAL | `docker-compose.yml:5`; `db/LeakeyBid_schema.sql`; `db/seed/docker_init.sh` | No versioned migration runner or existing-fixture migration check is established. |
| Keycloak is reproducible with the API and PostgreSQL | MISSING | `docker-compose.yml` contains `db` and `api`, but no Keycloak service | Add importable staff/bidder realms and readiness dependency. |
| API uses least-privilege database credentials | PARTIAL | `docker-compose.yml:40-50`; `db/LeakeyBid_schema.sql:3425-3448` | Verify runtime pool selection and migration-only owner access. |
| Production rejects development services and fake keys | MISSING | `app/core/config.py:8,25,34`; `docker-compose.yml:37,56,64` default to dev/fake values | Add startup validation and explicit production tests. |
| CI installs, migrates, checks readiness | MISSING | No CI workflow is present in the repository baseline | Add a reproducible CI workflow and commands. |

## Task 02 — HTTP/OpenAPI contract

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| One success envelope | PARTIAL | `app/core/http.py:36-38` returns raw `ok()` content; `app/core/http.py:40-47` defines `wrap()` | Migrate runtime JSON success routes to `wrap()` plus normal FastAPI validation. |
| One error envelope with request ID | PARTIAL | `app/core/http.py:51-59`; `app/main.py` exception handlers | Audit every protected route’s declared error responses and headers. |
| Explicit operation-specific response models | PARTIAL | `app/api.py:47-64` supplies generic fallback models | Remove fallback assignment and declare models on every JSON operation. |
| Decimal values as strings | PARTIAL | `app/core/http.py:11-24` serializes `Decimal` as fixed-point text | Prove the policy through every financial response model and runtime fixture. |
| Stable error codes, field errors, pagination, request ID | PARTIAL | `app/core/errors.py`, `app/core/pagination.py`, `app/core/http.py` | Complete route coverage and real payload tests. |
| OpenAPI declares errors and checked-in export cannot drift | DONE | `app/core/openapi.py`; `docs/openapi.json`; `tests/test_openapi_contract.py::test_checked_in_openapi_artifact_matches_fresh_export`; CI drift gate | Keep the export check mandatory for future route changes. |
| Required status coverage | MISSING | Existing tests and route metadata are partial | Add real payload checks for 200, 201, 401, 403, 404, 409, 422, 429, and one 5xx. |

## Task 03 — Keycloak staff sign-in

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Separate Keycloak staff/bidder realms and clients | DONE / MOCK | `infra/keycloak/realms/staff-realm.json`; `infra/keycloak/realms/bidder-realm.json`; `docker-compose.yml` | Real realm sign-in remains MOCK until a staff user is provisioned. |
| Authorization Code with PKCE and secure app session | PARTIAL | Realm clients enable public PKCE; `docs/reports/TASK-03-keycloak-staff-identity.md` records the application-server cookie boundary | Application-server callback/cookie implementation is external to this API. |
| Issuer, audience, signature, expiry, wrong-realm validation | DONE / MOCK | `app/core/oidc.py`; `tests/test_phase3_oidc.py` | Live Keycloak token exchange is not REAL-tested. |
| Immutable issuer+subject binding to staff row | DONE / MOCK | `db/LeakeyBid_schema.sql`; `db/extensions/006_staff_oidc_identity.sql`; `app/core/deps.py` | First-login binding rule remains external and explicit binding is required. |
| Current roles and yards loaded from DB | DONE / MOCK | `app/core/deps.py:current_staff` reloads roles and permissions per request | Live cross-yard Keycloak journey remains MOCK. |
| Entra broker placeholders and MFA policy | PARTIAL / EXTERNAL | `.env.example`; `app/core/config.py`; `docs/handover.md` | Tenant and MFA policy must be supplied and verified by the senior. |

## Task 04 — Bidder phone OTP

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| OTP belongs in Keycloak | PARTIAL / BLOCKED | `docs/reports/TASK-04-keycloak-bidder-phone-design.md`; bidder OIDC scaffolding and additive identity migration are prepared; API OTP is refused when `KEYCLOAK_BIDDER_PHONE_ENABLED=true` | Identity-owner approval and the Keycloak extension are still required. |
| Single use and durable failed-attempt limits | PARTIAL / BLOCKED | Current `lb.verify_otp` is legacy; approved Keycloak design is documented | Reimplement and test in the approved Keycloak extension/provider boundary. |
| Resend invalidates older codes | MISSING / BLOCKED | `lb.issue_otp` does not invalidate older active challenges | Implement and test in Keycloak after approval. |
| No codes in responses, logs, or traces | PARTIAL / BLOCKED | API legacy path still has `dev_code`; new flow flag refuses it but is disabled | Remove the legacy path during Keycloak cutover and use a test-only sink. |
| Africa’s Talking Keycloak extension | MISSING / EXTERNAL | No extension exists; design and provider-specific placeholders are documented | Extension approach requires senior approval before implementation; provider credentials are external. |

## Task 05 — Onboarding and terms

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| One profile per verified phone and retry-safe onboarding | PARTIAL | `db/LeakeyBid_schema.sql:119-135,1786`; bidder registration in `app/modules/auth_bidder/service.py:41-56` | Move profile creation behind verified Keycloak identity and prove retry behavior. |
| Individual/company onboarding can resume | MISSING | Current registration collects initial profile/company fields in one API flow | Add explicit resumable state and tests. |
| Private document staging | PARTIAL | `db/LeakeyBid_schema.sql:425-450`; document modules exist | Verify private storage, ownership checks, masking, and no sensitive leakage. |
| Displayed terms checked inside write transaction | PARTIAL | `db/LeakeyBid_schema.sql:1357-1385`; bidding checks terms at `2430-2431` | Add onboarding acceptance transaction and unseen/superseded-version tests. |
| ID timing and company evidence policy | EXTERNAL | No approved policy is encoded in the baseline | Leave configurable; product/legal must supply and verify the decision. |

## Current local work preserved separately

The response-contract hardening work remains on the original local `dev` branch.
It is not discarded or merged into this baseline until Phase 2 selects and
ports the compatible commits. The current branch is the `tbgcollab` `origin/dev`
baseline requested by the review process.

## Baseline blockers

- Docker/PostgreSQL readiness is not claimed from this baseline.
- Keycloak, Entra, and Africa’s Talking are not real integrations yet.
- The Phase 1 CI and migration runner design must be implemented before setup can
  be marked complete.
- No API-side OTP implementation is acceptable as the final target.
