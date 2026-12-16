# TASK-04 Keycloak bidder phone verification design

## Security findings

- The current API owns bidder registration OTP generation, persistence,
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

## Approval gate — STOP before extension implementation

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

No Python SMS implementation or Keycloak extension is added by this design
step. `KEYCLOAK_BIDDER_PHONE_ENABLED` remains false until approval and a test
Keycloak flow are available. When enabled, the API bidder OTP endpoints refuse
with `keycloak_required` so the legacy API path cannot run alongside the new
flow.

## Current verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| Bidder realm/client import | Separate bidder realm and PKCE client | `infra/keycloak/realms/bidder-realm.json` present | MOCK PASS |
| Provider-specific placeholders | Empty, disabled, production-guarded | Added to `.env.example` and `Settings` | PASS |
| API OTP inventory | Current generation, persistence, `dev_code` recorded | `auth_bidder/service.py`, `auth_bidder/repo.py`, schema OTP functions | PASS |
| Keycloak phone flow | Extension and provider approved/working | Not present; API identity scaffolding and bidder OIDC migration prepared | BLOCKED / EXTERNAL |

## UI handover

The UI must move registration and sign-in to the Keycloak bidder flow. It must
not render or expect `dev_code`, `otp_challenge_id`, or API-issued OTP tokens
after the Keycloak flow is enabled. Provider outage, cooldown, expired-code,
wrong-code, number-edit, and recovery states must follow the approved
Keycloak contract.
