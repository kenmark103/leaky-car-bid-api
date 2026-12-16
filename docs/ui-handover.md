# UI handover

This file is maintained as backend phases change. It records only the UI work
required by the approved backend contract; UI applications are out of scope for
this implementation.

## Pending

- Response-envelope adoption after Phase 2.
- Keycloak staff callback, secure-session, logout, and error states after Phase 3;
  the application server owns PKCE and HttpOnly cookies, while `/auth/staff/me`
  supplies current DB-derived roles and permissions.
- Keycloak bidder phone-verification states after Phase 4. The removed API
  routes `/auth/bidder/register`, `/auth/bidder/otp/*`, `/auth/bidder/refresh`,
  `/auth/bidder/logout`, and legacy staff login/session/MFA routes must not be
  called; use the Keycloak PKCE/application-session flow instead.
- Resumable onboarding, terms-version refresh, and private-document states after
  Phase 5.

Each entry must include the endpoint, expected status/body, error codes, and the
phase report that proves the backend behavior.
