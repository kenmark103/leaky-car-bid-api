# LeakeyBid API

FastAPI + PostgreSQL 16 backend for the LeakeyBid vehicle auction surfaces.

Run locally:

```powershell
docker compose -p leakeybid up -d --build
curl http://localhost:18080/health
```

The API is on port `18080`; PostgreSQL is on `55432`. Use `make db-reset` to recreate the database and `make test` for the full suite. `make openapi` regenerates `docs/openapi.json`.

Configuration is supplied through `.env`: the five pool URLs, `JWT_SECRET`, `FIELD_ENCRYPTION_KEY`, provider settings, `CORS_ORIGINS`, `ENV`, `RATE_LIMIT_ENABLED`, and `MAX_UPLOAD_BYTES`. M-Pesa, SMS and storage are fake/local Protocol implementations in development.

Surfaces are public, bidder (`me`), admin, yard, gate and provider hooks. Roles include auction manager, finance, listing clerk, yard clerk, gate officer, supervisor, admin and auditor. Money, bidding, approvals, gate release and refunds are enforced by database functions; the API does not write money tables directly.

P1 items are intentionally lightweight: statement line composition, outbound notification delivery, and richer reporting tiles remain stubs beyond the implemented statement workflow, bidder notification rows, CSV sales export, and overview endpoint. Production provider credentials, the senior's image server, and final retention policy remain open.

