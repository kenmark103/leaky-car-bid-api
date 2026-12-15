
# Decisions taken (15 Dec 2026)

- Staff auth: interim invite + email one-time code + TOTP. No password. To confirm with the senior (SSO or other).
- Bidder auth: phone OTP on every login (purpose `new_device`).
- M-Pesa: fake/sandbox only until production credentials exist.
- Images: local-disk Storage behind a Protocol until the senior's server is ready.
- Notifications: per-user channel, SMS fake + in-app rows now, email stub.
- Live updates: SSE + LISTEN/NOTIFY via an extension file.
- Seeding: raw SQL; vehicles CSV supplied later.
- Retention (`bidder_retention_years`): deferred, not enforced.
- Reports: overview tiles only; more later.

# Still open for the senior

1. Confirm staff authentication approach.
2. OK to add `db/extensions/realtime.sql` triggers?
3. Final SMS provider and sender id.
