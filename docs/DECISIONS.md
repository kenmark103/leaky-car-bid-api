# Decisions

One line per ambiguity resolved while implementing; schema wins over blueprint/mockup.

- Seed files run with `session_replication_role = replica` (owner only) so reference/bootstrapping triggers (approval/role/audit) do not block deterministic seeding.
- Staff sign-in uses a short-lived signed JWT challenge containing the hashed email OTP plus optional TOTP; no extra table is invented for email OTPs.
- Bidder access/refresh token revocation (logout/rotation) is an in-memory JTI set; single API process only, documented in README.
- Bidder OTP purpose `new_device` is used for every login (per blueprint; schema has no `login` purpose); OTP is required on every login and devices are still recorded.
- Bidder OTP verification binds the challenge to the mobile number via extension helper `lb.api_otp_context(uuid)` because the app pool has no SELECT grant on `lb.otp_challenges`.
- Admin corrections to bidder identity fields use SECURITY DEFINER helper `lb.api_correct_bidder(...)`; admin anonymisation uses `lb.api_anonymise_bidder(uuid)` (both granted only to `leakeybid_backoffice`).
- Staff email validation uses a simple string type instead of `EmailStr` because seeded/example `.test` domains are rejected by email-validator's reserved-domain check.
- Role grants for `admin`/`finance` require an approved `role_grant` request (schema trigger only requires it after the first holder; the seeded admins make `admin` the approval-gated path).
- One transaction/connection per request for app/backoffice/worker endpoints; reports and audit authenticate staff through the backoffice pool and then query the read-only reporting/auditor pool because those DB roles cannot read staff tables.
