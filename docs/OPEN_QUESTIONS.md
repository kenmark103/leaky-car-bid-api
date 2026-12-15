
# Decisions taken (15 Dec 2026)

- Staff auth: interim invite + email one-time code + TOTP. No password. To confirm with the senior (SSO or other).
- Bidder auth: phone OTP on every login (purpose `new_device`).
- M-Pesa: fake/sandbox only until production credentials exist.
- Images: local-disk Storage behind a Protocol until the senior's server is ready.
- Notifications: per-user channel, SMS fake + in-app rows now, email stub.
- Live updates: resolved with SSE + LISTEN/NOTIFY via `db/extensions/realtime.sql`; the senior schema was not edited.
- Seeding: raw SQL; vehicles CSV supplied later.
- Retention (`bidder_retention_years`): deferred, not enforced.
- Reports: overview tiles and sales CSV are implemented; exact future role-specific figures remain open.

# Still open for the senior

1. Confirm staff authentication approach.
2. OK to add `db/extensions/realtime.sql` triggers?
3. Final SMS provider and sender id.
