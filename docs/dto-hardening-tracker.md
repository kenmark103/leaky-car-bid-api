# DTO hardening tracker

This tracker covers the high-change and sensitive response surfaces selected
before Phase 3. `DONE` means the route family uses a field-level DTO rather
than the dict-backed transition model.

| Route family | Priority | Status | Notes |
|---|---|---|---|
| Staff identity and roles | High | DONE | Explicit staff/admin DTOs already exist. |
| Bidder administration and data requests | High | DONE | Field-level bidder DTO; data-request DTO remains typed. |
| Documents and private evidence | High | DONE | Safe document DTO; encrypted/hash/storage fields excluded. |
| Consignors, bank accounts, commission terms | High | DONE | Nested term/account DTOs expose last-four only. |
| Deposits, payment intents, payments | High | DONE | Typed financial resource and nested payment DTOs; decimals remain strings. |
| Refunds and sales | High | DONE | Financial DTO covers status, masked destination, and sale identifiers. |
| Bookings and notifications | Medium | DONE / UNVERIFIED | Booking DTOs and notification-template DTOs are operation-specific; PostgreSQL-backed response execution remains to be rerun. |
| Auctions, lots, listings, approvals | High change | DONE / UNVERIFIED | Top-level and composite state-change, reserve, live, and approval DTOs are mapped explicitly; PostgreSQL-backed response execution remains to be rerun. |
| Imports and media | High change | DONE / UNVERIFIED | Import batch/row, media, damage-point, and condition-item DTOs preserve service fields while excluding storage keys. |
| Catalogue, settings, content, yards | Medium | DONE / UNVERIFIED | Existing field-level DTOs are now used by explicit operation mappings, including yard closures and viewing payloads. |
| Reports and statements | Medium | DONE / UNVERIFIED | Overview, reconciliation, statement, and statement-line DTOs are explicit; CSV remains a documented media exception. |

No admin/yard JSON route uses the former `AdminResource` transition model. The
remaining verification status is operational rather than a contract fallback:
the focused DTO/OpenAPI checks pass, while the PostgreSQL-backed suite is
blocked locally by unavailable test database connectivity.
