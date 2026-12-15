# LeakeyBid API

Backend API for LeakeyBid vehicle auctions, built with FastAPI and PostgreSQL.

## Quick start

```powershell
docker compose -p leakeybid up -d --build
curl http://localhost:18080/health
```

Useful commands:

```powershell
make test
make openapi
```

API documentation is available at `/docs`; the generated contract is in
[`docs/openapi.json`](docs/openapi.json).

Project documentation is kept in [`docs/`](docs/).

