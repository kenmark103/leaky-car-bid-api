# Task 07 — Protect the yard

## Outcome

Implemented the P0 authorization boundary on the actual resource yard. A staff
member's URL parameter is no longer treated as proof of access: reads and
mutations resolve the resource's stored `yard_id`, then apply the current
staff member's yard membership. `admin` and `supervisor` retain intentional
all-yard access.

## Scope covered

- Listing detail, listing filters, create, and yard moves.
- Media, damage points, condition items, and listing media capture.
- Listing-owned documents.
- Listing and reserve-change approvals.
- Booking list, staff booking creation, cancellation, and reminders.

Staff yard IDs are loaded afresh by `current_staff`. Empty membership yields no
yard-scoped resources; it does not fall back to the URL or to unrestricted
access. Staff-created bookings additionally verify every referenced listing is
in the requested yard.

## Acceptance evidence

The focused suite is `tests/acceptance/test_phase7_yard_access.py`. It is
mock-backed by design: it proves the authorization decisions without claiming
that a particular Keycloak tenant, staff account, or two-yard fixture exists.
The tests distinguish assigned-yard access, cross-yard refusal, all-yard
roles, listing repository scoping, and media resource scoping.

The existing test classification remains in force: Phase 2 contract-hardening
tests are not relabeled as Phase 7 tests, and initial-build tests are not used
as evidence for this hardening task.

## External handoff

Before release, seed two yards and two staff profiles in the test Keycloak/DB
environment and run the same journey through the real staff token path. The
remaining Product/Legal decisions about ID timing, company evidence, and terms
ownership are Phase 5 policy items; they do not block the technical Phase 7
yard boundary.
