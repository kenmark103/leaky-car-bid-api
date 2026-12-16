# Senior handover inputs

Record external values and decisions here before the relevant phase is closed.
Do not invent placeholders beyond the documented development/mock values.

| Input | Owner | Verification method | Status |
|---|---|---|---|
| Entra tenant | Senior / identity owner | Real staging sign-in and issuer check | OPEN |
| MFA policy | Senior / identity owner | Staging login with MFA and refusal cases | OPEN |
| First-login binding rules | Senior / identity owner | Approved identity-binding test cases | OPEN |
| Keycloak SMS-extension approach | Senior / identity owner | Written approval before implementation; see Phase 4 design report | APPROVAL REQUIRED |
| Africa's Talking/provider credentials | Senior / provider owner | Provider sandbox delivery and callback evidence | OPEN |
| Terms ownership and version policy | Product / Legal | Recorded terms-version decision | OPEN |
| ID timing and company evidence | Product / Legal | Recorded policy and acceptance test | OPEN |
| Token/cookie application boundary | Architecture owner | API is the bearer-token resource server; application server owns PKCE and secure HttpOnly cookies | DECIDED / DOCUMENTED |
