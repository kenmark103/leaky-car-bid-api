# Remaining response-contract work

Read-only inventory generated from the registered FastAPI routes on 2026-12-16. No application, test, migration, or existing-document files were changed. The untracked `docs/response-contract-audit.md` was preserved.

## 1. Remaining migration inventory

### 1a. Generated counts

The route walk found 247 `/api/v1` operations:

| Category | Count | Meaning |
|---|---:|---|
| Migrated | 78 | `wrap()` plus an explicit response model |
| Still calls `ok()` | 165 | Includes both fallback and explicit-model routes; `LBJSONResponse` bypasses normal FastAPI validation |
| Fallback-model routes | 158 | `app/api.py` assigns `response_model_for(...)`; these are a subset of the 165 `ok()` routes |
| Explicit model but still `ok()` | 7 | Mostly gate/provider routes; explicit documentation exists but runtime validation is still bypassed |
| Special/non-JSON `other` | 4 | Three SSE streams and one CSV response |

Reconciliation: `78 + 165 + 4 = 247`; fallback routes are not added again because they are included in the 165 `ok()` routes. Excluding the four special routes, there are 243 JSON-style operations: `78 migrated + 165 legacy`.

### 1b. Unmigrated router modules

All rows below are generated route operations still calling `ok()`. `fallback` means the response model is supplied by `response_model_for`; `explicit` means a decorator model exists but the handler still returns `LBJSONResponse`. The status is the decorator status currently registered. Permission names are derived from route dependency names; `—` means the route has no visible permission dependency in the route tree and requires separate authorization review.

| Module | Operations: method path — handler — model source — status — permission |
|---|---|
| `approvals/router.py` | GET `/admin/approval-types` — `approval_types` — fallback — 200 — `approvals.view`; GET `/admin/approvals` — `list_requests` — fallback — 200 — `approvals.view`; POST `/admin/approvals` — `create_request` — fallback — 201 — `approvals.request`; GET `/admin/approvals/{request_id}` — `get_request` — fallback — 200 — `approvals.view`; POST `.../{request_id}/approve` — `approve` — fallback — 200 — —; POST `.../reject` — `reject` — fallback — 200 — —; POST `.../withdraw` — `withdraw` — fallback — 200 — `approvals.request` |
| `auctions/router.py` | 11 operations: `/admin/auctions` GET/POST; `/{auction_id}` GET/PATCH; `/{auction_id}/schedule`, `/publish`, `/yards`; `/{auction_id}/changes` GET/POST; `/{auction_id}/changes/{change_id}/apply`, `/reject` POST — all fallback; 200/201 — mainly `auctions.manage`, with list/detail operations showing — |
| `bidders/router.py` | 9 operations: `/admin/bidders` GET; `/{bidder_id}` GET; `/{bidder_id}/suspend`, `/reinstate`, `/correct`, `/close`, `/anonymise`; `/admin/data-requests` GET; `/admin/data-requests/{request_id}/resolve` POST — all fallback; 200 — `bidders.manage` or `bidders.manage/data_requests.manage` |
| `bookings/router.py` | 4 operations: `/admin/bookings` GET/POST; `/{booking_id}/cancel`, `/reminder` POST — fallback; 200/201 — `bookings.manage` |
| `catalogue/router.py` | 8 operations: admin makes POST/PATCH, models POST/PATCH, vehicles GET/POST/detail GET/PATCH — fallback; 200/201 — `catalogue.manage` |
| `consignors/router.py` | 13 operations covering consignors, commission terms, and bank accounts — fallback; 200/201 — `consignors.manage` for writes; list/detail operations show — |
| `content/router.py` | 8 admin terms/FAQ list/create/detail/update/publish operations — fallback; 200/201 — `content.manage` |
| `deposits/router.py` | 2 admin deposits list/detail operations — fallback; 200 — `deposits.view` |
| `documents/router.py` | 4 admin document upload/list/detail/update operations — fallback; 200/201 — no permission dependency visible in route tree; requires authorization review |
| `gate/router.py` | 6 operations still use `ok()` but already have explicit models: issue, scan, admin list, reissue, cancel, QR — 200/201 — `gate.issue` or `gate.scan` |
| `imports/router.py` | 8 import create/list/detail/rows/mapping/check/commit/abandon operations — fallback; 200/201 — `imports.manage` |
| `listings/router.py` | 14 listing CRUD/state/review/publish/reserve-change operations — fallback; 200/201 — create/review/publish/manage permissions depending on operation; list/detail/status reads show — |
| `live/router.py` | 10 admin live/incident/reserve/lot operations — fallback; 200 — bidding-control or lots-manage permissions; several reads show — |
| `lots/router.py` | 6 admin auction-lot/list/detail/reorder/withdraw operations — fallback; 200/201 — `lots.manage` for writes; reads show — |
| `media/router.py` | 8 admin/yard media, damage-point, and condition-item operations — fallback; 200/201 — `media.manage` or `yard.media` |
| `notifications/router.py` | 3 admin notification-template list/create/update operations — fallback; 200/201 — `notifications.manage` |
| `payments/router.py` | 14 admin payment, transfer, reconciliation, statement-line operations — fallback; 200/201 — `payments.view` or `payments.confirm` |
| `refunds/router.py` | 3 admin refund get/payout/result operations — fallback; 200 — `refunds.manage`; payout also has `idempotency_key` before auth |
| `reports/router.py` | GET `/admin/reports/overview` — `overview` — fallback — 200 — `reports.view`; CSV is special and not included here |
| `sales/router.py` | GET `/admin/sales` — `admin_sales` — fallback — 200 — `sales.view` |
| `settings/router.py` | 9 settings version/tier/increment-band list/create/update/publish operations — fallback; 200/201 — `settings.manage` |
| `statements/router.py` | 5 statement list/preview/detail/check/send operations — fallback; 200/201 — `statements.manage` |
| `yards/router.py` | 10 admin yard CRUD/hours/rules/closures plus yard viewings — fallback; 200/201 — `yard.manage` or `bookings.manage` |

The route generator also found 7 `ok()` operations with explicit models: the 6 gate operations above and `POST /hooks/mpesa`. The hook has a provider-defined response and is not a normal business-envelope migration target.

### 1c. Special routes

| Route | Current contract | Remaining work |
|---|---|---|
| `GET /public/lots/{lot_id}/stream` | `StreamingResponse` | Keep only `text/event-stream`; test auth/media behavior without JSON envelope |
| `GET /public/auctions/{auction_id}/stream` | `StreamingResponse` | Same |
| `GET /me/stream` | `StreamingResponse` | Keep `text/event-stream` and bidder auth |
| `GET /admin/reports/sales.csv` | `PlainTextResponse` | Keep `text/csv` and `Content-Disposition`; no JSON model |
| `GET /admin/gate-passes/{pass_id}/qr` | JSON `GateQrResponse`, currently `LEAKEYBID:{code}` | Decide whether this remains JSON or becomes an image/signed payload; current QR cannot complete a scan flow |
| `POST /hooks/mpesa` | Provider callback JSON, `HookResponse` | Preserve provider-defined shape; document whether it is intentionally outside the generic envelope |
| `GET /health` | Explicit `HealthResponse`, currently returned unwrapped | Decide whether health is an explicit non-business exception or wrap it before final contract generation |
| 204/file routes | No 204 or `FileResponse` route was found | If added later, document empty 204 or actual file media type rather than JSON envelope |

### 1d. Migration batches

| Batch | Modules | Operations | Why grouped |
|---|---|---:|---|
| B1 catalogue/settings/content/yard/approvals | `catalogue`, `settings`, `content`, `yards`, `approvals` | 42 | R3b scope; shared admin error map, settings money fields, approval fixtures, and catalogue/yard CRUD patterns |
| B2 auctions/lots/live/listings | `auctions`, `lots`, `live`, `listings` | 41 | Shared auction/lot state machines, optimistic versions, approval/review fixtures, and many related nested responses |
| B3 consignors/statements/imports/documents/media | `consignors`, `statements`, `imports`, `documents`, `media` | 38 | Shared backoffice ownership/document/media fixtures and sensitive-field review |
| B4 bidders/bookings/deposits/payments/refunds/sales/notifications/reports/gate | `bidders`, `bookings`, `deposits`, `payments`, `refunds`, `sales`, `notifications`, `reports`, `gate` | 44 | Financial/replay and reporting contracts share Decimal/idempotency fixtures; gate remains a small explicit-model cleanup |

The counts total 165 legacy `ok()` operations. Special routes and the provider hook remain separate decisions.

### 1e. Typed-contract status by module

| Module | Existing contract situation | Candidate response-model shapes to write or verify |
|---|---|---:|
| approvals | No dedicated admin approval DTOs | 4 |
| auctions | Public auction DTOs exist; admin rows need diff | 6 |
| bidders | Bidder DTOs exist; admin/sensitive rows need diff | 5 |
| bookings | Bidder booking DTOs exist; admin output needs diff | 3 |
| catalogue | Public make/model/vehicle DTOs exist; admin fields need diff | 6 |
| consignors | No dedicated admin consignor DTO set identified | 7 |
| content | Public FAQ/terms DTOs exist; admin fields need diff | 4 |
| deposits | Bidder deposit DTOs exist; admin output needs diff | 2 |
| documents | Public document list DTO exists; admin upload/detail/update need diff | 2 |
| gate | Explicit gate DTOs already exist; migration is helper/runtime validation work | 0 new, 6 operations to migrate |
| imports | No dedicated import DTO set identified | 8 |
| listings | No complete dedicated admin listing DTO set identified | 7 |
| live | Public live DTOs exist; admin incident/action DTOs needed | 8 |
| lots | No complete dedicated admin lot DTO set identified | 4 |
| media | No complete dedicated admin media DTO set identified | 5 |
| notifications | No dedicated admin notification DTO set identified | 2 |
| payments | Bidder payment DTOs exist; admin/reconciliation DTOs needed | 11 |
| refunds | Bidder refund DTO exists; admin payout DTOs needed | 3 |
| reports | No typed overview DTO identified; CSV has no JSON DTO | 1 |
| sales | Bidder sale DTO exists; admin sale list DTO needed | 1 |
| settings | Public settings DTOs exist; admin version/tier/band DTOs needed | 5 |
| statements | No dedicated admin statement DTO set identified | 5 |
| yards | Public yard DTOs exist; admin yard rows need diff | 7 |

These are candidate shape counts from the existing audit, not a claim that every candidate has been validated against live service output.

## 2. Shared infrastructure still needed

- `ADMIN_ERROR_RESPONSES` exists and is currently aliased to the ME error set. A dedicated yard/gate variant should be decided before those surfaces are migrated; current OpenAPI security uses `BearerStaff` for admin, yard, and gate.
- A reusable test fixture for a staff user with no roles is still missing. A fixture for staff with every permission is also missing.
- A generated permission-to-route harness is needed for bidder-token-to-staff, staff-token-to-bidder, and no-role staff denial cases.
- Each batch needs seed builders for valid UUID/int resources, side-effecting approval/state transitions, stale row versions, financial replay state, and safe Decimal values.
- The real fallback-drop diff is blocked by the absence of operation-specific valid request fixtures and by mutating operations such as create, approve, publish, deactivate, payout, and MFA enrollment.
- A service seam or controlled SQL-result fixture is needed to inject undeclared fields into the direct-SQL audit router.
- A final OpenAPI artifact check is needed: generate from `app.openapi()`, compare/update `docs/openapi.json`, and fail tests on drift. The artifact has intentionally not been regenerated so far.

## 3. Consolidated issue register

| ID | Source report/section | Issue | Category | Severity / reason | Status |
|---|---|---|---|---|---|
| I-01 | response audit A/B | 165 JSON operations still call `ok()`; 158 use generic fallback models | CONTRACT | high — response validation and filtering are bypassed | open |
| I-02 | response audit B; R2 C | `docs/openapi.json` has not been regenerated from the live app contract | CONTRACT | high — published contract can drift from runtime | open |
| I-03 | R3a6 A | Bidder→staff, staff→bidder, and no-role-staff authorization matrix not fully executed | SECURITY | high — cross-surface authorization is unverified | partly resolved; no-token generated category passes in `1ff7e76` |
| I-04 | R3a6 A/G | Idempotency dependency can return 400 before authentication returns 401 | SECURITY | medium — unauthenticated behavior is inconsistent and leaks dependency ordering | open |
| I-05 | R3a6 D | Production `invite_token` is serialized as `null` instead of omitted | SECURITY | medium — credential-shaped field remains visible in production schema/body | open |
| I-06 | R3a6 C | Runtime audit extra-field filtering test is missing | TEST-GAP | medium — direct SQL response filtering is not runtime-proven | open |
| I-07 | R3a6 E; R3a5 C | Real fallback-drop diff for all 20 scoped operations was not run; table is inspection-based | CONTRACT | high — undeclared business fields may be silently removed | open |
| I-08 | R2-6 B | Admin refund payout accepts an idempotency key but DB function receives no key | MONEY-BUG | high — payout replay safety may be false | open |
| I-09 | R2-6 B/F | Refund creation replay currently returns 201/201 and has no runtime fixture | MONEY-BUG | medium — clients cannot rely on normal 201/200 replay semantics | open |
| I-10 | R2-6 B/F | Dedicated M-Pesa retry replay test missing | TEST-GAP | medium — payment retry contract is not runtime-proven | open |
| I-11 | R2-6 B/F | Dedicated sale payment-intent replay test missing | TEST-GAP | medium — financial replay contract is not runtime-proven | open |
| I-12 | R2-6 B/F | Dedicated refund creation replay test missing | TEST-GAP | medium — refund idempotency behavior is not runtime-proven | open |
| I-13 | R2-7 E | Bid rejection branches lack one dedicated integration fixture per DB reason | TEST-GAP | medium — mapping/DB drift tests do not cover every runtime branch | open |
| I-14 | R2-7 E | Persisted bid reason and public remapped reason can differ | CONTRACT | medium — audit consumers may see different codes for one rejection | open |
| I-15 | R2-7 E | Reusing a bid idempotency key for another lot/bidder is not a structured 409 | CONTRACT | medium — conflict behavior is not a stable error contract | open |
| I-16 | R2-7 C/E | `min_next_bid` is computed in service rather than returned authoritatively by DB | MONEY-BUG | low — increment detail could drift if DB semantics change | open |
| I-17 | R2-6 D; R2 I | Gate QR contains code only and cannot satisfy the scanner’s secret-token requirement | MISSING-FEATURE | high — current QR flow cannot complete a scan | open |
| I-18 | R2-6 F | `documents.owner_type` has no CHECK constraint; `statement` vs `bank_statement` is unresolved | CONTRACT | medium — document routing and schemas can diverge | open |
| I-19 | R2 F/I | Some path parameters remain annotated `str` instead of UUID | CONTRACT | medium — invalid-ID behavior and OpenAPI typing are inconsistent | open |
| I-20 | R1 F; R2 I; R3a F | Raw invitation token/MFA enrollment secret policy remains a product decision | DECISION-NEEDED | medium — both are bearer/sensitive credentials | open |
| I-21 | R1 F | Common error responses are not centrally attached to every protected router | CONTRACT | medium — OpenAPI error coverage may vary during migration | open |
| I-22 | R1 F | Public settings versions lack a dedicated DB-backed runtime test | TEST-GAP | low — public settings contract is less exercised | open |
| I-23 | R1 F | Test JWT secret produces security-length warnings | CLEANUP | low — test-only warning, not production behavior | open |
| I-24 | R2 I | Public duplicate registration conflict is not documented as 409 | CONTRACT | low — client conflict semantics remain ambiguous | open |
| I-25 | R2 I | Free-form owner/data-request/listing/sale labels lack canonical enums | CONTRACT | medium — clients cannot rely on stable literal sets | open |
| I-26 | R2 C; R3a C | Migrated clients must move top-level fields under `data`; legacy routes still differ | CONTRACT | high — mixed wire shapes are a compatibility hazard | partly resolved; migrated groups committed through `bc9f187` |
| I-27 | R2 G; R3a D | Raw gate/invite credentials are returned on issuance/reissue or development flows | SECURITY | medium — one-time credentials can leak through logs/clients | open |
| I-28 | R3a E/H | Audit verification shape was typed from current SQL, but cross-version stability is unverified | CONTRACT | medium — schema could change without a migration test | partly resolved; current SQL typed in `ad73088`/`062271b` |
| I-29 | R3a6 A | Public routes were checked through metadata rather than runtime auth-dependency calls | TEST-GAP | low — public exposure is not fully behavior-tested | open |
| I-30 | R3a6 C | Filtering was runtime-tested for staff-auth/admin but not audit | TEST-GAP | medium — one scoped surface lacks runtime proof | open |
| I-31 | R3a G | Non-JSON routes and health/provider envelope exceptions remain undecided | DECISION-NEEDED | medium — final “every JSON endpoint” boundary is not explicit | open |

## 4. Claims versus evidence

The following report claims explicitly mark work as unrun, deferred, representative, or not verified:

| Source/section | Claim | Contract impact if left unresolved |
|---|---|---|
| response-contract-audit A/B | Full pytest was blocked in the original audit shell; successful authenticated calls were not completed | Historical baseline evidence is weaker, although later phase suites ran successfully |
| response-contract-audit B | Successful public samples were representative; authenticated/registration success samples were unavailable | Does not establish every runtime success shape |
| response-contract-audit C | Service/model compatibility was not proven for every field/nullability/ID | High risk of response validation failures or silent filtering during migration |
| r1 E/F | Admin/yard/gate JSON and nonstandard routes were not migrated; several policy decisions deferred | Mixed envelopes and unresolved special-route boundary remain |
| r2 C/G/I | `ok()` family remains legacy; path IDs, free-form labels, QR payload, common errors, and remaining admin migration deferred | Final OpenAPI cannot yet be trusted as a complete contract |
| r2 H | Generated-operation loop and dedicated gate issuance test recommended, not complete | Authorization and one-time-token behavior remain partly unverified |
| r2-6 B/F | M-Pesa retry, sale payment intent, and refund replay fixtures/tests missing | Financial replay behavior is not fully evidenced |
| r2-6 D/F | Gate QR design is a proposal only; bidder-facing QR is absent | Current gate QR functional gap remains |
| r2-6 F | `owner_type` and related canonical values unresolved | Literal typing cannot safely be completed |
| r2-7 E | Only deposit-missing rejection persistence/replay was directly integrated; other reasons use mapping/drift tests | Bid rejection branch behavior is only partly runtime-proven |
| r3a C/E | Non-migrated admin/yard/gate routes remain; some field typing/open questions deferred | The final response contract is incomplete |
| r3a5 A/C/D | Whole-app auth harness, fixture fallback diff, and all runtime secret/filter tests were not run | Security and filtering evidence is incomplete |
| r3a5 H | R3b requirements were unavailable because the supplied file ended mid-sentence | Work sequencing and scope remained incomplete |
| r3a6 A | Token-substitution/no-role matrix was not executed | High-priority authorization gap remains |
| r3a6 B/C | Public streams were metadata-only; audit extra-field injection was not run | Runtime behavior is not fully proven for those surfaces |
| r3a6 D/E | Production token key is null rather than absent; real 20-operation fallback diff was not completed | Sensitive-field and contract filtering remain unresolved |

The items most directly capable of making the final contract untrustworthy are I-01, I-02, I-03, I-07, I-08, I-17, and I-26.

## 5. Endgame checklist

| Requirement | Status | Evidence |
|---|---|---|
| Zero `ok()` calls on JSON success routes | NOT DONE | Generated inventory: 165 `ok()` operations remain |
| Zero generic fallback models | NOT DONE | 158 routes still receive `response_model_for` models in `app/api.py` |
| Every JSON success has explicit response model and `data` envelope | NOT DONE | 78 migrated of 243 JSON-style operations |
| No `SuccessEnvelope`/`AdminResource` fallback refs in generated spec | NOT DONE | Fallback routes remain; existing OpenAPI tests only protect migrated groups |
| No `HTTPValidationError` on every JSON operation | NOT DONE | Needs final generated-spec assertion after migration |
| Every JSON operation has explicit error responses | NOT DONE | Constants exist for migrated surfaces; legacy routes vary |
| Every protected route has correct security and runtime authorization | PARTLY DONE | OpenAPI metadata is broad; R3a6 only exercised generated no-token denials |
| Bidder/staff/no-role authorization matrix passes | NOT DONE | R3a6 report records three unexecuted matrix categories |
| Sensitive fields absent from every scoped response | PARTLY DONE | Staff runtime tests pass; audit runtime injection and other legacy modules remain |
| All money fields are Decimal and wire-format strings | PARTLY DONE | R2 bidder/public coverage exists; remaining admin financial DTOs unverified |
| UUID path annotations are complete | NOT DONE | Some route parameters remain `str` by design |
| Replay contracts have dedicated tests for all financial writes | NOT DONE | M-Pesa retry, sale intent, refund creation, payout issues remain |
| Gate QR contract is functional and documented | NOT DONE | Current code-only QR cannot be scanned with the secret-token flow |
| `docs/openapi.json` regenerated from `app.openapi()` | NOT DONE | Explicitly not edited in prior phases |
| Drift test fails when checked-in OpenAPI differs from generated OpenAPI | NOT DONE | Presence is tested, equality/drift is not |
| Special routes have explicit media types and documented envelope exceptions | PARTLY DONE | SSE/CSV/hook metadata exists; health/QR boundary still needs decision |
| Full fallback-drop diff completed with real fixtures | NOT DONE | R3a5/R3a6 explicitly report inspection-only evidence |
| Normal test suite green after final migration | DONE FOR CURRENT BASELINE | Latest recorded suite: 73 passed after `bc9f187` |

## 6. Effort

| Work item | Relative size | Main risk |
|---|---|---|
| B1 catalogue/settings/content/yard/approvals | Large | Settings money, approval payload sensitivity, and stale-version/status behavior |
| B2 auctions/lots/live/listings | Large | State-machine transitions, nested rows, approvals, and optimistic versions |
| B3 consignors/statements/imports/documents/media | Large | Sensitive documents/bank fields and many heterogeneous service outputs |
| B4 bidder/admin financials/reports/gate cleanup | Large | Replay semantics, Decimal serialization, payout idempotency, and QR behavior |
| Authorization fixtures and full matrix | Large | Creating valid all-permission/no-role identities without bypassing runtime dependencies |
| Real fallback-drop diff | Large | Requires safe, valid fixtures for 165 mutating/read operations and output capture before filtering |
| Final OpenAPI regeneration/drift gate | Medium | Generated schema must reflect every migrated route and special media exception |
| Endgame validation | Large | Cross-cutting failures can appear only after all routes stop returning `Response` objects |
