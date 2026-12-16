COMPOSE = docker compose -p leakeybid

.PHONY: up down test db-reset db-migrate-fresh db-migrate-existing openapi

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

db-reset:
	$(COMPOSE) up -d db
	$(COMPOSE) exec -T db bash /db/seed/reset.sh

db-migrate-fresh:
	$(COMPOSE) run --rm api python scripts/migrate.py --mode fresh

db-migrate-existing:
	$(COMPOSE) run --rm api python scripts/migrate.py --mode existing

test:
	$(COMPOSE) exec -T api pytest -q

openapi:
	$(COMPOSE) exec -T api python -m scripts.export_openapi
