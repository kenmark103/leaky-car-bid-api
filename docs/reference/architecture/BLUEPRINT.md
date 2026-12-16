# LeakeyBid API — Blueprint

Repossessed-vehicle auction backend (Kenya, KES). FastAPI + PostgreSQL 16.
The database schema is the source of truth. The API is a thin, strict transport layer over it.

## 0. Agent rules (read first, obey always)

1. Source of truth: `db/LeakeyBid_schema.sql`. Never invent tables, columns or statuses. Before writing any repository, open the schema and read that table's columns and CHECK constraints.
2. Do NOT use ORM models. No SQLAlchemy declarative models, no `Base.metadata.create_all`, no Alembic autogenerate. Use SQLAlchemy 2.0 async **Core with `text()`** and the `asyncpg` driver.
3. Do NOT reimplement rules the DB enforces (bidding, deposits, ledger, approvals, gate passes, refunds, audit). Call the DB function and translate its result or its exception.
4. Money tables are never written directly. Money moves only through DB functions.
5. Every request runs in ONE transaction on ONE connection, with the session context set first (section 4).
6. Minimal comments in code. Clear names instead. Docstrings only on public service methods.
7. Do not ask questions. If something is ambiguous, pick the simplest option consistent with the schema, and record it in `docs/DECISIONS.md` as one line.
8. After each phase: run the phase's verify commands and fix failures before moving on.

## 1. Stack

- Python 3.12, FastAPI, Pydantic v2, pydantic-settings
- SQLAlchemy 2.0 async (Core only) + asyncpg
- Postgres 16 (extensions: pgcrypto, citext, btree_gist come from the schema file)
- PyJWT (access tokens), argon2-cffi (only if a password flow is added later), cryptography (Fernet/AES-GCM for `*_enc` columns)
- httpx (M-Pesa Daraja, SMS provider), structlog, uvicorn[standard]
- pytest, pytest-asyncio, httpx.AsyncClient
- Docker + docker compose (api + postgres)

## 2. Layout

```
app/
  main.py                  app factory, router registration, middleware
  core/
    config.py              Settings (env), no defaults for secrets
    db.py                  three engines: app, backoffice, worker; get_tx dependencies
    context.py             RequestContext dataclass (actor, role, ip, request_id...)
    security.py            JWT encode/decode, token hashing, crypto helpers
    errors.py              DomainError hierarchy + handlers (DB error mapping)
    deps.py                auth dependencies, permission dependency
    pagination.py          cursor/page params + envelope
    ids.py                 uuid helpers
  modules/
    <module>/
      router.py            HTTP only: parse, call service, return schema
      schemas.py           Pydantic in/out models
      service.py           orchestration, calls repo, maps errors
      repo.py              SQL only (text()), returns dict rows
  integrations/
    mpesa.py  sms.py  storage.py  (each behind a Protocol, with a fake for tests)
  workers/
    scheduler.py           lot closing, auction finishing, refunds, outbox, audit seal
db/
  LeakeyBid_schema.sql     the senior's file, untouched
  seed/                    raw SQL seeds (roles, permissions, approval types, ledger accounts, tiers, vehicles)
tests/
docs/ BLUEPRINT.md PHASES.md DECISIONS.md OPEN_QUESTIONS.md
```

Modules: `auth_staff`, `auth_bidder`, `catalogue`, `listings`, `media`, `imports`, `auctions`, `lots`, `bidding`, `deposits`, `payments`, `sales`, `gate`, `refunds`, `approvals`, `consignors`, `statements`, `yards`, `bookings`, `settings`, `content`, `notifications`, `staff`, `bidders`, `reports`, `audit`.

Rule: router -> service -> repo, never skipping a layer. Repos contain all SQL. Services contain no SQL. Routers contain no logic.

## 3. Database access and security (the important part)

The schema defines five Postgres roles. The API uses three connection pools, one per role, and each module declares which pool it uses.

| Pool           | Postgres role            | Used by                                      |
| -------------- | ------------------------ | -------------------------------------------- |
| `app`        | `leakeybid_app`        | public and bidder endpoints                  |
| `backoffice` | `leakeybid_backoffice` | staff/admin endpoints                        |
| `worker`     | `leakeybid_worker`     | scheduler, M-Pesa callbacks, refunds, outbox |

- `leakeybid_reporting` is used by the `reports` module for read-only analytics queries.
- `leakeybid_auditor` is used only by the `audit` module (`audit.verify()`, audit log reads).
- Each role gets its own login user: `lb_app_login`, `lb_backoffice_login`, `lb_worker_login`, `lb_reporting_login`, `lb_auditor_login`, each `GRANT`ed its NOLOGIN role. Created in `db/seed/00_logins.sql`, passwords from env.
- A bug in a bidder endpoint therefore cannot touch money or staff tables, because Postgres refuses it.
- The schema owner role is used ONLY for migrations and seeds. The API never connects as owner.

## 4. Session context (required on every transaction)

The schema's triggers read these settings. The API sets them at the start of each transaction with `set_config(name, value, true)` (transaction-local):

- `app.actor_id` (uuid: staff id or bidder id)
- `app.actor_type` (`staff` | `bidder` | `system` | `consignor`)
- `app.actor_role` (role code, staff only)
- `app.request_id` (uuid, generated per request, also returned as `X-Request-ID`)
- `app.ip`
- `app.reason` (set when the endpoint takes a reason)
- `app.approval_id` (set when acting under an approval)

Implement once in `core/db.py`: `async def tx(pool, ctx)` yields a connection with these set. All repos receive that connection. No repo opens its own connection.

## 5. Conventions (built for expansion and later data analysis)

Naming (matches the schema, keep it for anything new):

- snake_case, plural table names, singular column names
- `id` uuid PK; foreign keys `<entity>_id`
- timestamps `<event>_at` (timestamptz), actors `<event>_by`, reasons `<event>_reason`
- money is `numeric(14,2)` in KES, never float; ids and money are strings in JSON
- statuses are lowercase text with CHECK constraints; the API exposes them as Pydantic `Literal`s read from the schema
- `row_version` on mutable tables: updates are `... WHERE id = :id AND row_version = :v`; zero rows -> HTTP 409 `stale_version`

API:

- Base path `/api/v1`. Three surfaces by prefix:
  - `/api/v1/public/...` no auth (catalogue, lots, FAQs, terms)
  - `/api/v1/me/...` and bidder actions: bidder JWT
  - `/api/v1/admin/...` staff JWT + permission check
  - `/api/v1/yard/...` and `/api/v1/gate/...` staff JWT with yard assignment check
  - `/api/v1/hooks/...` provider callbacks (M-Pesa), signature or IP check, worker pool
- Plural nouns, no verbs except for state-changing actions on a resource: `POST /admin/auctions/{id}/publish`.
- Every list endpoint: `?limit=&cursor=` plus filters; response `{ "items": [], "next_cursor": null }`.
- Errors, one shape: `{ "error": { "code": "deposit_required", "message": "...", "details": {}, "request_id": "..." } }`.
- Idempotency: any money or bid endpoint requires an `Idempotency-Key` header and passes it to the DB function (`p_key`).
- Soft delete only: the DB forbids deletes. Use status and `*_at` columns.
- Time: the DB is the only clock (`server_received_at`). The API never decides who bid first.
- Never return `*_enc`, `*_hash`, `mfa_secret_enc`, `invite_token_hash`, `raw` provider payloads.

Analytics readiness:

- Do not rename or reshape columns. Reporting reads the `lb` schema directly via `leakeybid_reporting`.
- The `reports` module exposes read-only SQL views/queries; any new analytical view goes in `db/views/*.sql` under schema `lb`, named `v_<subject>`, and is granted to `leakeybid_reporting` only.

## 6. Authentication

Bidder (mobile + OTP, per schema):

### Bidder login (decided)

- OTP is required on EVERY login. No trusted-device skip.
- Registration: `lb.issue_otp(mobile, 'register', bidder_id, code)` then `lb.verify_otp`.
- Every later login: `lb.issue_otp(mobile, 'new_device', bidder_id, code)` then `lb.verify_otp`. (The schema's purpose CHECK has no 'login' value; 'new_device' is used for all logins.)
- OTP delivery goes through `sms.py`. The `Fake` sender logs the code and, when `ENV=dev`, also returns it in the response as `dev_code` so the web flow can be tested without an SMS provider. Never return it outside dev.
- Still upsert `bidder_devices` on each successful login (last_seen_at) for audit; it no longer affects whether OTP is asked.

## 9. Real-time bidding (decided: SSE + LISTEN/NOTIFY)

- Bids: `POST /me/lots/{lot_id}/bids` -> `lb.place_bid`.
- Streams (SSE, `text/event-stream`):
  - `GET /public/lots/{lot_id}/stream`  (price, bid count, close time, status)
  - `GET /public/auctions/{auction_id}/stream` (pause/resume, lot closed)
  - `GET /me/stream` (my lots: leading, outbid, won, lost; bidder JWT)
- Support `Last-Event-ID`; send a heartbeat comment every 15s; every stream starts with a snapshot event, then deltas.
- Source: `db/extensions/realtime.sql` (NOT the senior's file) adds AFTER INSERT/UPDATE triggers on `lb.bids`, `lb.lots`, `lb.incidents` that call `pg_notify('lb_events', json)` with ids and event type only (no personal data, under 8000 bytes).
- `core/realtime.py`: one dedicated asyncpg connection (not from the pool) runs `LISTEN lb_events` and publishes to an in-memory `Hub` (topic -> set of asyncio queues). SSE handlers subscribe to the Hub, and on each event re-read the current state with the `app` pool and send it. If the LISTEN connection drops, reconnect with backoff and send a `resync` snapshot to all subscribers.
- Interface: `Hub.subscribe(topic)` / `Hub.publish(topic, event)`. A Redis implementation can replace it later without touching routers.
- Tell the senior the extension file exists, since it adds triggers to his tables.

Staff (schema has NO password column — see OPEN_QUESTIONS Q1):

- Interim implementation: invite token (`invite_token_hash`) -> activate -> email OTP code sent as a one-time login code, plus TOTP when `mfa_enabled`. Sessions recorded in `lb.staff_sessions`; JWT carries `sid`; revoked sessions are rejected.
- Authorization: `require_permission("listings.review")` loads the staff member's active roles (`staff_roles` where `revoked_at IS NULL`), their permissions via `role_permissions`, and checks the permission code. Yard-scoped actions also check `staff_yards`.
- Second-person actions (`permissions.needs_second_approver`, `approval_types`): the API creates an `approval_requests` row, a different staff member approves via `approval_steps`, and the action endpoint passes `approval_id` (also set as `app.approval_id`). The DB checks the approval is real, unexpired, unconsumed and not the requester. The API never decides this itself.

## 7. Error mapping

The DB raises `P0001` with readable messages for rule violations. `core/errors.py` maps:

- unique violation -> 409 `already_exists`
- check/FK violation -> 422 `invalid_reference` or `invalid_value`
- `P0001` message patterns -> a stable `code` (keep a small dict; unknown ones become 409 `rule_violation` with the DB message)
- insufficient privilege -> 403 `forbidden` (this indicates a wrong pool; log at error level)
- zero rows on a `row_version` update -> 409 `stale_version`
- Bid functions return rows (`accepted`, `reason`), not exceptions: map `reason` to a response body with 200 for a rejected-but-recorded bid.

## 8. Domain rules to respect (from the schema comments)

- Auctions are created by a manager role; individuals can still be consignors/sellers, but the primary seller is a repossession client (`consignors`, `reference_format` like `STB/REPO/yyyy/nnnn`).
- An auction is not live on creation: draft -> published (`published_at`) -> bidding opens at `bidding_opens_at`; rules are frozen at publish via `settings_version_id`.
- Anti-snipe: extend close by the auction's window/extension settings; that lives inside `place_bid`.
- A lot's reserve: `reserve_snapshot` set when bidding opens; below-reserve outcomes go through `decide_reserve` (seller accepts or declines).
- Deposits: tiers by valuation; one deposit can cover `lots_per_deposit` lots; holds in `deposit_lot_holds`.
- Payments: M-Pesa (`payment_intents` -> `confirm_mpesa`) and bank transfer (`bank_transfers` -> statement line match -> `confirm_bank_transfer` with approval). Money allocation and the ledger are internal to DB functions.
- Sale payment: 25% within 24h, balance within 7 days (`sale_instalments`).
- Release: gate pass issued only when nothing is owed; used once via `use_gate_pass`.
- Listings: one consignment of a vehicle; reviewer is never the creator; publishing needs required shots unless a supervisor approves the missing-shots exception.
- Files are never replaced in place; a new document version points to the old.
- Notifications: written by the worker; templates in `notification_templates`.

## 10. Integrations (behind Protocols, fakes for tests)

- `sms.py`: `send(mobile, text)`; real provider TBD, fake logs to stdout.
- `mpesa.py`: STK push (Daraja), callback verification, B2C for refunds. Sandbox first.
- `storage.py`: `put(stream, key) -> url`, `signed_url(key)`. Default: local-disk implementation (the senior plans his own image server); keep the interface so Azure Blob or the senior's server can be swapped in. Strip EXIF location on upload (`media.exif_stripped`).

## 11. Configuration

Env only: `DATABASE_URL_APP`, `DATABASE_URL_BACKOFFICE`, `DATABASE_URL_WORKER`, `DATABASE_URL_REPORTING`, `DATABASE_URL_AUDITOR`, `JWT_SECRET`, `FIELD_ENCRYPTION_KEY`, `MPESA_*`, `SMS_*`, `STORAGE_*`, `CORS_ORIGINS`, `ENV`.
Fail startup if a secret is missing. `.env.example` committed, `.env` ignored.

## 12. Testing

- Test database is created from `db/LeakeyBid_schema.sql` plus `db/seed/*.sql` in a fixture.
- Every endpoint has at least one happy-path test and one failure test.
- The money and bidding tests assert the DB's behaviour through the API: duplicate Idempotency-Key, bid below increment, bid without deposit, deposit hold limits, gate pass refused when money is owed, pass used twice.
- Exported OpenAPI (`openapi.json`) is regenerated at the end of every phase into `docs/`.

## 13. Out of scope for today

Landing pages (mockup marks them outside Phase 1), SMS/M-Pesa production credentials, WORM storage export of the outbox (publish step stubbed), push notifications.
