# TASK-04 Keycloak bidder phone verification design

## Security findings

- Before the cutover, the API owned bidder registration OTP generation, persistence,
  verification, SMS dispatch, and development `dev_code` responses in
  `app/modules/auth_bidder/service.py`.
- The database currently has API OTP functions and challenge storage. These are
  legacy transition surfaces and are not the target architecture.
- The bidder realm and PKCE client are present, but the imported realm does not
  yet contain a phone-verification flow or Africa’s Talking provider extension.

## Proposed boundary

1. Keycloak owns the bidder phone-verification flow, challenge lifecycle,
   resend invalidation, refusal counters, and verified-phone claim.
2. A Keycloak SMS provider extension owns the provider call. FastAPI does not
   call Africa’s Talking for bidder OTP and does not receive OTP codes.
3. The extension reads provider settings from its own runtime environment:
   `AFRICASTALKING_BASE_URL`, `AFRICASTALKING_ENV`,
   `AFRICASTALKING_USERNAME`, `AFRICASTALKING_API_KEY`,
   `AFRICASTALKING_SENDER_ID`, and `AFRICASTALKING_CALLBACK_URL`.
4. The API later validates the bidder realm token and binds the immutable
   `(issuer, subject)` identity and verified phone to one local bidder profile.
5. The fake provider remains test-only behind the same extension interface.
   Test codes go to a test sink, never to responses, logs, traces, or URLs.

## Approval gate — extension implementation

The identity owner must approve, in writing:

- supported countries and phone-number normalization rules;
- Africa’s Talking environment, sender identity, and callback/security model;
- resend cooldown, attempt limits, lock duration, and replica-safe storage;
- recovery, number-change, and account-status disclosure behavior;
- the Keycloak extension deployment and secret-injection approach.

## Proposed defaults for review

These are configuration placeholders, not silently adopted product policy:

- E.164 phone numbers;
- sandbox endpoint for local provider checks;
- five-minute code lifetime;
- sixty-second resend cooldown;
- five failed attempts before lock;
- resend invalidates older codes;
- supported countries and recovery policy remain empty until approved.

The values are represented as `KEYCLOAK_BIDDER_*` settings and production will
refuse to enable the phone flow while any required policy value is missing.

The API-owned authentication and OTP routes have now been removed. Keycloak
owns sign-in, OTP, refresh, logout, and session lifecycle; FastAPI only validates
the bearer token and exposes identity projections (`/auth/staff/me`,
`/me/profile`, and `/me/devices`). The old database OTP table/functions remain
only as unreachable transition storage and need a separate cleanup migration
after the Keycloak flow is accepted.

No Python SMS implementation or Keycloak extension is added yet. The phone flow
remains disabled until the provider flow and policy values are supplied. This
does not restore the removed API routes.

## Current verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| Bidder realm/client import | Separate bidder realm and PKCE client | `infra/keycloak/realms/bidder-realm.json` present | MOCK PASS |
| Provider-specific placeholders | Empty, disabled, production-guarded | Added to `.env.example` and `Settings` | PASS |
| API OTP inventory | Legacy generation, persistence, `dev_code` identified and routes removed | `auth_bidder/repo.py`, schema OTP functions; no active OTP router/service | PASS / TRANSITION CLEANUP |
| Keycloak phone flow | Extension and provider approved/working | Not present; API identity scaffolding and bidder OIDC migration prepared | BLOCKED / EXTERNAL |

## UI handover

The UI must move registration and sign-in to the Keycloak bidder flow. It must
not render or expect `dev_code`, `otp_challenge_id`, or API-issued OTP tokens
after the Keycloak flow is enabled. Provider outage, cooldown, expired-code,
wrong-code, number-edit, and recovery states must follow the approved
Keycloak contract.

## Senior review assumptions and questions

The following technical defaults are prepared so implementation can continue,
but the identity owner must confirm the policy and production values before the
phone flow is enabled.

- Assumption: local test users may be created and bound manually for `MOCK`
  Keycloak tests. Question: which real Entra test tenant, staff account, and
  first-login binding rule should be used?
- Assumption: phone numbers use E.164 format. Question: which countries are
  supported for the first release?
- Proposed OTP defaults: five-minute expiry, 60-second resend cooldown, five
  failed attempts, and invalidation of older codes on resend. Question: approve
  or replace these values and the recovery/phone-change policy.
- Assumption: Africa’s Talking starts in sandbox. Questions: which environment,
  username, sender ID/shortcode, callback security, and production credentials
  are approved?
- Proposed implementation: a Keycloak Authenticator SPI/provider with runtime
  secret injection. Question: approve this deployment and secret-management
  approach.
- Question: may the unreachable database OTP functions and storage be removed
  in the cleanup migration after Keycloak phone-flow acceptance?
