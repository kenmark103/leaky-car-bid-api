# Handoff: LeakeyBid API response-contract work

Repo: leaky-car-bid-api (FastAPI + Postgres, layered: api/routers, services,
repo, api_contracts). Run tests: `docker compose up -d db` then `pytest -q`
(uses .env.test). Last recorded baseline: 73 passed (after commit bc9f187).
Leave the untracked docs/response-contract-audit.md alone.

GOAL: every JSON endpoint returns {"data": ...}, validated by an explicit
FastAPI response_model, documented accurately in OpenAPI.

DONE (78 of 243 JSON operations): public routes, bidder auth, all /me routes,
staff auth, staff admin, audit. Bid rejections are 4xx via
BID_REJECTION_ERRORS in app/modules/bidding/router.py (returned, never
raised, so the rejected row commits). Details: docs/r1-report.md,
r2-report.md, r2-6/r2-7 reports, r3a/r3a5/r3a6 reports.

REMAINING: 165 admin/yard/gate operations still use ok() and generic
fallback models (app/api.py response_model_for). Full inventory, issue
register and endgame checklist: docs/remaining-work.md.

KEY FACTS
- Fallback models are enforced at runtime once a route returns a normal dict,
  and ApiModel has extra="ignore", so switching a route to wrap() without an
  explicit model silently strips fields.
- Routes without a response_model serialise Decimal as a number; routes with
  one serialise it as a string. Money must always be a string.
- get_conn rolls back on any exception: never raise inside the transaction
  when a row must survive.

PLAN: P0 foundation, P1 fixes, B1-B4 migration batches, ENDGAME, then backlog.
Phase prompts live in docs/phases/. Start with RULES.md, then P0.md.
