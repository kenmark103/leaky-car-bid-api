# R3a report — staff auth and staff administration

## A. Findings summary

1. The scoped staff-auth, staff-admin, and audit JSON routes now return `{"data": ...}` through `wrap()`.
2. All 19 scoped operations declare explicit response models; the admin fallback is not used for them.
3. Staff login no longer returns `dev_code`; test code reads the code from the fake SMS transport.
4. Staff OTP, invitation, MFA, session, and audit response models exclude stored hashes, encrypted secrets, and raw provider payloads.
5. Staff-auth login, verify, activate, and refresh are public; authenticated staff actions use `BearerStaff`.
6. Staff administration and audit operations use `BearerStaff` and retain permission dependencies.
7. Lists use the shared nested page shape: `data.items` and `data.next_cursor`.
8. The staff/admin/audit full-suite baseline remained green: 59 before R3a, 63 after R3a.
9. `docs/openapi.json` was not regenerated or edited.
10. Non-JSON routes and unrelated admin/yard/gate routes were intentionally left for later phases.

## B. Evidence

### B.1 Commits and verification

| Step | Commit | Change | Verification |
|---|---|---|---|
| R3a.1 | `be641f9` | Added staff-auth unauthenticated, staff-authenticated, and admin error-response constants in `app/core/http.py:49-55`. | Full suite: 59 passed. |
| R3a.2 | `7df54ae` | Added typed staff/role/audit DTOs and migrated routers to `wrap()` and explicit models. | Full suite: 59 passed. |
| R3a.3 | `ad73088` | Removed staff `dev_code` from the response contract and added security/sensitive-field contract tests. | R3a tests: 4 passed; full suite: 63 passed. |

### B.2 Helpers and route evidence

The envelope helper is `app/core/http.py:72-73` (`wrap`). The legacy `ok()` helper remains at `app/core/http.py:68-70` for routes outside this phase. Scoped routes no longer call it:

- Staff auth: `app/modules/auth_staff/router.py:12-61`; every success returns `wrap(...)`.
- Staff administration: `app/modules/staff/router.py:15-57`; every success returns `wrap(...)`.
- Audit: `app/modules/audit/router.py:7-14`; both operations return `wrap(...)`.

The response models are in `app/api_contracts/admin.py:49-248`. They include the existing staff-auth models plus `RoleListResponse`, `StaffListResponse`, `StaffDetailResponse`, `StaffRoleGrantResponse`, `StaffRoleRevokeResponse`, `StaffYardAssignmentResponse`, `StaffDeactivateResponse`, `AuditListResponse`, and `AuditVerificationResponse`.

### B.3 Scoped operation table

| Surface | Method/path | Response model | Success status | Old fallback fields silently dropped |
|---|---|---|---:|---|
| staff auth | POST `/auth/staff/login` | `StaffOtpResponse` | 200 | `dev_code` removed; challenge token, expiry, MFA flag retained |
| staff auth | POST `/auth/staff/login/verify` | `StaffAuthResponse` | 200 | only access/refresh tokens, token metadata, and safe staff profile retained |
| staff auth | POST `/auth/staff/activate` | `StaffActivationResponse` | 200 | status, email, next retained |
| staff auth | POST `/auth/staff/refresh` | `StaffTokenResponse` | 200 | token fields retained |
| staff auth | POST `/auth/staff/logout` | `StaffActionResponse` | 200 | `logged_out` retained |
| staff auth | GET `/auth/staff/me` | `StaffProfileResponse` | 200 | safe profile only |
| staff auth | POST `/auth/staff/mfa/enroll` | `StaffMfaEnrollmentResponse` | 200 | one-time secret, URI, next retained |
| staff auth | POST `/auth/staff/mfa/verify` | `StaffMfaStatusResponse` | 200 | MFA status retained |
| staff auth | GET `/auth/staff/sessions` | `StaffSessionListResponse` | 200 | safe session view plus `current` retained |
| staff auth | POST `/auth/staff/sessions/{session_id}/revoke` | `StaffActionResponse` | 200 | revoked flag and id retained |
| staff admin | GET `/admin/roles` | `RoleListResponse` | 200 | id/code/name/description/permissions retained |
| staff admin | POST `/admin/staff` | `StaffInviteResponse` | 201 | safe invite row plus one-time raw invite token retained; DB hash excluded |
| staff admin | GET `/admin/staff` | `StaffListResponse` | 200 | safe list fields, role codes, yard IDs retained |
| staff admin | GET `/admin/staff/{staff_id}` | `StaffDetailResponse` | 200 | safe staff fields, role details, yard details retained |
| staff admin | POST `/admin/staff/{staff_id}/roles` | `StaffRoleGrantResponse` | 201 | grant/audit fields retained |
| staff admin | POST `/admin/staff/{staff_id}/roles/{role_code}/revoke` | `StaffRoleRevokeResponse` | 200 | revoke/audit fields retained |
| staff admin | PUT `/admin/staff/{staff_id}/yards` | `StaffYardAssignmentResponse` | 200 | staff ID and yard IDs retained |
| staff admin | POST `/admin/staff/{staff_id}/deactivate` | `StaffDeactivateResponse` | 200 | safe staff row retained |
| audit | GET `/admin/audit` | `AuditListResponse` | 200 | selected audit columns only |
| audit | POST `/admin/audit/verify` | `AuditVerificationResponse` | 200 | verification problems only |

There are 20 table rows including the ten staff-auth operations; the route inventory test covers all 20. The summary count of 19 refers to distinct paths because `/admin/staff` has both GET and POST operations.

### B.4 Security and sensitive-field evidence

`app/core/openapi.py:128-139` exposes `BearerBidder` and `BearerStaff` as HTTP bearer JWT schemes. `app/core/openapi.py:158-163` applies `BearerStaff` to the protected staff-auth, admin, yard, and gate path groups. The staff-admin dependencies remain in `app/modules/staff/router.py:15-57` (`require_permission("staff.manage")`), and audit dependencies remain in `app/modules/audit/router.py:7-11` (`require_auditor_permission("audit.view")`).

`app/modules/auth_staff/service.py:39-56` sends the OTP through SMS and now returns no development code. The database lookup still reads the encrypted MFA secret internally at `app/modules/auth_staff/service.py:79-81` and `157-165`; it is not part of a response DTO. Session rows are selected from safe columns at `app/modules/auth_staff/repo.py:121-131`. Invitation hashes are used internally at `app/modules/auth_staff/service.py:106-107` and are not selected into the invite response.

The new tests in `tests/test_r3a_contract.py:39-80` assert explicit response models, security, error-envelope references, bearer schemes, and absence of `dev_code`, `invite_token_hash`, `mfa_secret_enc`, `refresh_token_hash`, and `raw_provider_payload` in the scoped schemas.

## C. Risks

- Staff clients that read `dev_code` from the login response must instead use the actual SMS delivery path.
- All migrated JSON successes are now nested under `data`; old clients reading top-level `status`, `id`, or `items` will fail until migrated.
- Pydantic response filtering is now active. Any future service field not represented by a DTO will be intentionally omitted, so DTO changes must accompany service contract changes.
- The enrollment secret is still intentionally returned once by `/auth/staff/mfa/enroll`; clients must treat it as sensitive and store it securely.
- `invite_token` is intentionally returned on invitation creation to support activation. It is not a hash, but it is a bearer credential and must not be logged.

## D. Proposed change plan

1. **R3a.1 — error constants.** Files: `app/core/http.py`. Add per-surface response maps. Verify with the full suite. Roll back by reverting `be641f9`.
2. **R3a.2 — typed staff/admin/audit migration.** Files: `app/api_contracts/admin.py`, the three scoped routers, staff-auth service, and affected test helpers/assertions. Replace `ok()` with `wrap()`, add response models, and preserve intentional 201 statuses. Verify with the full suite. Roll back by reverting `7df54ae`.
3. **R3a.3 — security contract checks.** Files: `app/api_contracts/admin.py`, `tests/test_r3a_contract.py`. Remove staff `dev_code` and assert OpenAPI security and sensitive-field exclusions. Verify targeted tests and full suite. Roll back by reverting `ad73088`.
4. **R3b — remaining admin surfaces.** Migrate the unrelated admin CRUD surfaces only after each service output has a dedicated DTO; do not use the fallback model as a substitute. Add runtime envelope tests and authorization tests per operation.
5. **Later — non-JSON surfaces.** Document and type SSE, CSV, QR, 204, and provider callback content types without forcing them into the JSON envelope.

## E. Open questions

- Should raw `invite_token` remain in the 201 invitation response, or should activation use a separately delivered link/token channel?
- Should the MFA enrollment response be replaced with a server-generated QR artifact or remain `{secret, otpauth_uri, next}`?
- What exact schema does `audit.verify()` return in every database version? `AuditVerification.problems` remains `list[dict]` because the SQL function result was not given a stable named contract.
- Should staff status, role code, permission code, and audit actor/entity fields become enums in a later typing pass?
- Should admin authorization tests be expanded to issue every scoped admin operation with a non-privileged staff token, rather than relying on the existing representative permission-denial tests and OpenAPI dependency checks?

## F. R3a test output

```text
tests/test_r3a_contract.py: 4 passed
full suite: 63 passed in 37.41s
```

## G. R3b scope boundary

Not migrated here: other admin CRUD routers, yard operations, gate scanning, provider hooks, SSE streams, CSV export, QR responses, and 204/file responses. They remain subject to their own content-type and response-contract treatment.
