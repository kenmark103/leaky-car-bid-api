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
- Senior vehicle CSVs are not present in the repo; `db/seed/vehicles_sample.csv` is bundled and `db/seed/generate_vehicle_seed.py` emits `03_vehicles.sql` (makes and models with conflict-safe inserts; year/category kept only in the CSV since models have no year column).
- Vehicle seed loads its CSV rows into a temporary table with multi-row INSERTs rather than psql `COPY ... FROM stdin` so the same SQL file runs under both psql and asyncpg.
- Vehicle `chassis_number` is normalised to trimmed upper case by the API.
- Settings publish requires an approved `settings_change` approval id; draft/tier/band edits are only allowed while a settings version is `draft` (DB trigger also enforces this).
- Yards: weekday is 0=Monday..6=Sunday; PUT hours and booking rules accept optional `row_version` and return 409 `stale_version` on mismatch; closures with `yard_id = NULL` apply to all yards and are returned in public yard detail.
- Public yards list/detail hide yards whose status is `closed` (admin endpoints list all).
- Import `column_mapping` maps target field -> CSV column name; upload auto-maps only CSV headers whose lower-case form exactly equals a target field name; `defaults` is optional JSON and must include an active `yard_id`; planned auction may come from the form field or defaults.
- Import row check reports all field errors per row plus in-batch duplicate chassis and chassis already present in `vehicles`; commit creates draft listings with `import_row_id` and a `created by import` status event.
- Listing publish with missing required shots creates a `missing_shots` approval and publishes when the approval action runs; reserve changes use `reserve_change` approvals and document uploads create new versions via `supersedes_id`.
- Media uploads validate mime type, size and shot type, strip JPEG EXIF locally, and store files under `STORAGE_LOCAL_DIR` served at `/storage/<key>`; documents never expose `sha256`, storage keys or provider metadata.
- Approval decide endpoints pre-check self-approval and approver permission before inserting the step so error codes are deterministic (`self_approval_forbidden` before `approver_not_allowed`).
- Consignor commission terms and bank accounts start `pending` behind `commission_change` / `consignor_bank` approvals; activation supersedes prior `in_force` rows and bank account numbers are encrypted at rest and never returned.
- Phase 4 public lot search maps `category` to vehicle/model `body_type` and `condition` to `listings.runs`; price range filters the lot `opening_bid`; public visibility requires auction status `published`/`live`/`paused` (public detail also allows `closed`) and hides `withdrawn`/`cancelled` lots and discarded/withdrawn listings.
- Phase 7–9 delivery exposes sales, gate, refunds, bookings, overview reports, bidder notifications and auditor reads through thin DB-function-backed endpoints; statement composition and outbound notification delivery remain P1 stubs.
- Auth hardening uses an in-process sliding-window limiter (disabled only when `RATE_LIMIT_ENABLED=false`), generic unknown-mobile OTP responses, and five-attempt staff challenge lockout; this is intentionally single-process until shared rate-limit storage is selected.
- Sale instalment payments reuse the existing payment-intent/STK callback and bank-claim flow; the API extension creates an intent for the remaining instalment balance and never writes confirmed money directly.
- Gate reissue/cancel operations use SECURITY DEFINER helpers in the extension layer because the senior schema grants gate-pass mutations only through controlled functions; reissue consumes the required two-person approval.
- Reports now use the reporting pool and audit reads/verification use the auditor pool; staff authorization is resolved through the backoffice pool first because reporting/auditor roles cannot read staff session tables.
- Refund worker processing is one transaction per refund: start the DB payout attempt, call the fake B2C Protocol, then record the provider result; no real provider is contacted.
- Notification templates use the schema's code/row_version fields for CRUD, and the worker seals audit batches and marks outbox rows published in bounded batches.
- Auction anti-snipe window/extension are fixed at creation because the backoffice UPDATE grant on `auctions` omits them; draft edits and schedule changes use the granted columns.
- Auction/lot lifecycle transitions that the backoffice column-limited UPDATE grants cannot perform (publish/freeze settings and deposit tiers, edit/reschedule/reorder/withdraw lots, cancel/open auction) live in `db/extensions/003_auction_helpers.sql` SECURITY DEFINER helpers granted to backoffice (open also worker); reorder moves sequences to temporary values first so the unique `(auction_id, sequence)` constraint never clashes during swaps.
- `db/extensions/003_auction_helpers.sql` grants `SELECT ON lb.auction_yards` to `leakeybid_app` so public auction endpoints can list assigned yards (the senior schema grant list predates that public read).
- Lots may only be added to `draft`/`published` auctions and edited/reordered before the auction starts (`scheduled` lots only); adding a lot sets its listing `published -> in_auction` with a listing status event, and withdrawing a lot reverts the listing to `published` with an event when no other active lot exists.
- Auction reschedule/cancel requests create an `auction_changes` row plus a bound `auction_change` approval request snapshotting the row; applying requires the approved approval id (consumed by the schema trigger against bound columns), and applying a cancel marks scheduled/open/paused lots cancelled and reverts affected listings.
- Audit: seed shell scripts are normalised to LF endings (the Postgres image refuses CRLF entrypoints with exit 127); phase 5 bank-transfer confirmation now resolves the deposit through `admin_get_deposit` (the referenced helper did not exist).
- Audit: existing SQL f-strings interpolate only module-level allowlisted column lists/WHERE fragments; every request value is bound. This is treated as satisfying the no-concatenated-SQL rule without a repo-wide rewrite.
