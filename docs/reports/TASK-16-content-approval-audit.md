# Task 16 — Content, approval, and audit controls

Validated published/effective content reads, settings publication with an
approval binding, maker-checker refusal of self-approval, yard-scoped approval
reads, and auditor-only audit verification.

Evidence: `tests/acceptance/test_phase16_content_controls.py`,
`tests/test_openapi_contract.py`, and `tests/test_r3a6_authorization.py`.
Current evidence is `MOCK`; legal role assignment, real Keycloak-linked audit
identity, and a seeded PostgreSQL approval journey remain staging checks.
