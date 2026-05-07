.PHONY: help up down logs build rebuild migrate seed shell test fmt lint

help:
	@echo "Available targets:"
	@echo "  make up        # docker compose up -d (build if needed)"
	@echo "  make down      # docker compose down"
	@echo "  make logs      # tail docker logs"
	@echo "  make rebuild   # rebuild all images and start"
	@echo "  make migrate   # alembic upgrade head"
	@echo "  make seed      # bootstrap admin + departments + contract types"
	@echo "  make shell     # bash into the api container"
	@echo "  make test      # run backend tests"
	@echo "  make fmt       # format backend with ruff"
	@echo "  make lint      # lint backend with ruff"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=200

rebuild:
	docker compose down
	docker compose up -d --build --force-recreate

migrate:
	docker compose exec api alembic upgrade head

seed:
	docker compose exec api python -m app.seeds.bootstrap

shell:
	docker compose exec api bash

test:
	docker compose exec api pytest -v

fmt:
	docker compose exec api ruff format app tests

lint:
	docker compose exec api ruff check app tests
