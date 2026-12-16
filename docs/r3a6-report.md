# R3a.6 report — security verification

## A. Authorization findings

No failures were found in the executed generated category: all protected operations exercised without a bearer token returned a JSON 401 error envelope. The complete requested matrix was not executed because the repository has no generic fixture for a no-role staff user and no route-independent request-body generator for safely exercising bidder/staff token substitutions.

Executed counts:

- Protected operations without a token: generated from `build_route_inventory(app)`, including protected SSE/CSV-style operations: passed.
- BearerStaff with bidder token: not executed.
- BearerStaff with no-role staff token: not executed.
- BearerBidder with no token: not executed separately; protected-operation no-token coverage ran.
- BearerBidder with staff token: not executed.
- Public dependency assertions: generated metadata assertion passed.

No persistent harness failure remains. During development, the first generated run found that `/api/v1/admin/refunds/{refund_id}/payout` evaluated its missing `Idempotency-Key` dependency before authentication and returned 400. Supplying the documented key allowed the authentication denial to be exercised; this ordering is a security-test finding, not an application fix.

## B. Operations excluded from the harness

- `/api/v1/hooks/mpesa`: excluded by requirement because provider signature authentication defines its contract.
- Provider hooks generally: excluded from token denial checks.
- Public routes: not sent synthetic requests because the harness verifies their OpenAPI security metadata and dependency presence instead.

SSE and CSV routes were not excluded from the generated protected-operation pass; their protected operations were included where OpenAPI marked them as secured. Streaming routes that are public were covered only by metadata, not by opening long-lived streams.

## C. Secret-exposure and filtering results

`tests/test_r3a6_secrets.py` passed:

- MFA enrollment returns `secret`.
- `/auth/staff/me`, sessions, admin staff list/detail, login, and login/verify did not expose the MFA secret or stored secret/hash field names.
- Login and login/verify did not expose `dev_code`, including fake SMS mode.
- Scoped response bodies contained none of `mfa_secret_enc`, `refresh_token_hash`, or `invite_token_hash`.

`tests/test_r3a6_filtering.py` passed the HTTP extra-field filtering checks for staff-auth and staff-admin responses. The audit router is direct SQL and has no service function to monkeypatch; only its typed model boundary was checked. A runtime audit extra-field injection test remains open.

## D. invite_token gating finding

The setting is `ENV`, exposed through `Settings.is_dev` in `app/core/config.py`. `app/modules/staff/service.py:18-21` removes `invite_token` when `is_dev` is false. The production-like test set `ENV=production` and confirmed the service value is absent, but the optional `StaffInvite.invite_token` field is serialized by FastAPI as JSON `null`.

Therefore the current production response contains the key with a null value, not a completely absent key. No behavior was changed in R3a.6 because this phase requested verification only. Removing the key requires either response-model exclusion of `None` or a separate DTO/route change.

## E. Real fallback-drop table

The requested fixture-driven real-service diff for all 20 operations was not completed. The existing R3a.5 section C remains an inspection-based table and has not been falsely replaced. A real diff needs operation-specific valid request fixtures, valid IDs, and safe handling for side-effecting operations such as role changes, deactivation, and MFA enrollment.

## F. Test counts

| Step | Result |
|---|---:|
| Before R3a.6 | 66 passed |
| R3a.6.1 targeted | 2 passed |
| R3a.6.2 targeted | 2 passed |
| R3a.6.3 targeted | 3 passed |
| Full suite after R3a.6.1 | 68 passed |
| Full suite after R3a.6.2 | 70 passed |
| Full suite after R3a.6.3 | 73 passed |

## G. Open questions

- Should the authorization phase add a reusable no-role staff fixture and permission-derived request factory to complete the bidder/staff token matrix?
- Should idempotency-key dependencies run after authentication so unauthenticated callers consistently receive 401 rather than 400?
- Should production invitation responses omit `invite_token` entirely rather than serialize it as null?
- Should audit SQL be moved behind a service seam, or should the audit runtime filtering test patch the database connection/query result directly?
- When should the 20-operation real fallback diff be run, given that several operations mutate state?
