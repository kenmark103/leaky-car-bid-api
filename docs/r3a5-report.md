# R3a.5 report — verification hardening

## A. Security findings

The requested whole-application parametrised authorization harness was not executed in this step. It requires authenticated fixtures for every permission-bearing route and the supplied phase file does not define the remaining execution/reporting requirements. Therefore no claim of “none” is made. Existing R3a contract tests still pass, and the known scoped permission dependencies are unchanged.

## B. Operation inventory

The inventory is generated from `build_route_inventory(app)` in `tests/test_r3a_contract.py`. The reconciliation is:

- 19 distinct scoped paths.
- 20 HTTP operations, because `/api/v1/admin/staff` has both GET and POST.

The inventory test asserts both counts and requires a non-empty explicit response model for every operation. The models are `StaffOtpResponse`, `StaffAuthResponse`, `StaffActivationResponse`, `StaffTokenResponse`, `StaffActionResponse`, `StaffProfileResponse`, `StaffMfaEnrollmentResponse`, `StaffMfaStatusResponse`, `StaffSessionListResponse`, `RoleListResponse`, `StaffInviteResponse`, `StaffListResponse`, `StaffDetailResponse`, `StaffRoleGrantResponse`, `StaffRoleRevokeResponse`, `StaffYardAssignmentResponse`, `StaffDeactivateResponse`, `AuditListResponse`, and `AuditVerificationResponse`.

## C. Fallback-drop diff per route

The scoped routers now return through `wrap()` and FastAPI filters against the following DTO fields. The service/repository projections were inspected directly; the full fixture-driven per-operation diff requested by the phase was not run.

| Route | Service/repository output keys | Declared keys | Undeclared keys |
|---|---|---|---|
| staff login | challenge token, expiry, MFA flag, development code previously | challenge token, expiry, MFA flag | `dev_code` intentionally removed |
| staff verify | access/refresh tokens, token metadata, safe staff profile | same safe fields | none observed |
| staff sessions | id, IP, user agent, timestamps, revoked_at, current | same | none observed |
| staff invite | safe staff row plus raw invite token in development | id, email, status, expiry, invite token | internal safe-row columns such as mobile, invite hash are filtered |
| staff list | safe user columns, roles, yard IDs, pagination | corresponding list item/page fields | none business-relevant observed |
| staff detail | safe user columns, role JSON, yard JSON | corresponding detail/role/yard fields | none business-relevant observed |
| role grant/revoke | assignment and audit columns | corresponding grant/revoke fields | none observed |
| yard assignment | staff ID and yard IDs | same | none observed |
| audit list | selected audit columns and pagination | corresponding audit event/page fields | none observed |
| audit verify | `problem`, `ref` rows | typed verification problem/page wrapper | none |

## D. Secret-exposure and filtering tests

The seven R3a contract tests pass. They verify explicit models, staff bearer security, error-envelope references, the 19/20 inventory, staff status literals, and the absence of `dev_code`, invitation hashes, encrypted MFA secrets, refresh hashes, and raw provider payloads from the scoped OpenAPI schemas. Runtime secret-exposure tests for MFA enrollment, every GET route, and injected extra service fields remain open; they were not claimed as complete.

## E. audit.verify typing and literals

`db/LeakeyBid_schema.sql:2038-2049` defines `audit.verify()` as `RETURNS TABLE (problem text, ref bigint)`. `AuditVerificationProblem` now declares those exact fields in `app/api_contracts/admin.py`, and `AuditVerification.problems` is typed as a list of that model.

The staff status literal is `invited | active | deactivated`, matching `db/LeakeyBid_schema.sql:19`. The drift test verifies those database values. Role and permission codes remain strings as required.

## F. Invitation delivery findings

`app/modules/staff/service.py:10-21` generates a random invitation token, stores only its SHA-256 hash through `staff.repo.insert_invited`, and sends the raw token to the invitee’s mobile number through the SMS integration. The message is: `You are invited to LeakeyBid staff. Activation token: ... (expires in 72 hours).`

There is no separate activation-link builder. The activation token comes from the SMS message and, in development mode, also appears in the POST `/admin/staff` 201 response for tests. `app/modules/auth_staff/service.py:106-117` hashes the submitted token, activates the account, and clears the stored hash. No GET staff response includes the token.

## G. Test counts

| Point | Result |
|---|---:|
| Before R3a.5 | 63 passed |
| Targeted R3a contract tests | 7 passed |
| After R3a.5 | 66 passed |

## H. Open questions

- The supplied phase file ends mid-sentence at “Stale-version (optimistic”; the remainder of the R3b requirements is unavailable.
- Should the whole-application authorization harness be added now with fixture creation for every permission, or in a separate security phase?
- Should raw `invite_token` remain in development responses when SMS already delivers it?
- Should the runtime extra-field and secret-exposure tests be expanded before starting R3b?
