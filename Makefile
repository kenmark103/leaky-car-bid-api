COMPOSE = docker compose -p leakeybid

.PHONY: up down test db-reset openapi

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

db-reset:
	$(COMPOSE) up -d db
	$(COMPOSE) exec -T db bash /db/seed/reset.sh

test:
	$(COMPOSE) exec -T api pytest -q

openapi:
	$(COMPOSE) exec -T api python -m scripts.export_openapi
