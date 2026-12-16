# Phase 6 — integrated tasks 01–05 acceptance

## Security findings

- The run uses a mocked verified Keycloak claim and does not treat it as real identity-provider evidence.
- The claim includes verified phone, issuer, subject, and phone number; the API still performs normal identity binding and database transactions.
- Terms are accepted only for the seeded published version supplied as the displayed version.
- The test proves one local profile and one terms acceptance after retry.

## Mock policy fixture

| Decision | MOCK value | Real gate |
|---|---|---|
| Keycloak bidder identity | Fake verified claim with bidder-realm shape | Identity owner and staging Keycloak |
| Phone provider | No real SMS delivery | Africa’s Talking credentials and provider acceptance |
| ID timing | ID may be absent through 1A browsing/booking; deposit boundary remains policy-controlled | Product/Legal |
| Company evidence | Stage privately during onboarding; review timing remains pending | Product/Legal and Yard Operations |
| Terms authority | Seeded current published version is authoritative for the test | Product/Legal terms ownership |

## Acceptance test

Command: `pytest -m acceptance tests/acceptance`

Observed: `2 passed`.

The suite proves mocked verified identity can create a bidder profile, retries
leave one profile and one acceptance, onboarding returns `onboarding_step=complete`,
and unseen/non-current terms are refused through the API and PostgreSQL path.

The older `tests/test_phase6.py` is a build-phase live-bidding regression suite;
it is not this Phase 6 acceptance definition.

## Remaining external gates

- Replace the mock claim with a real staging Keycloak token and bidder profile.
- Verify the real phone provider flow and approved SMS policy.
- Record and verify Product/Legal decisions for ID timing, company evidence, and terms ownership.
- Complete the UI rehearsal after the backend contract is consumed.

## UI handover

The backend contract is ready for the UI to consume `/me/onboarding`, current
terms, masked profile state, and private evidence upload. Local mock journeys
must remain test-only and must not expose raw IDs or OTPs.
