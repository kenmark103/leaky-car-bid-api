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
| Bookings and notifications | Medium | REMAINING | Complete after financial DTOs. |
| Auctions, lots, listings, approvals | High change | IN PROGRESS | Auction/lot/listing top-level DTOs are now typed; state-change and approval nested DTOs remain. |
| Imports and media | High change | REMAINING | File/media metadata and row validation payloads need DTOs. |
| Catalogue, settings, content, yards | Medium | REMAINING | Lower sensitivity; complete before Phase 2 final closure. |
| Reports and statements | Medium | REMAINING | Reporting/export-specific shapes remain. |

Transition models are not a target architecture. They remain only for route
families listed as `REMAINING` and must not be extended with sensitive fields.
