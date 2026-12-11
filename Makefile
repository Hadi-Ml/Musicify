COMPOSE ?= docker compose

.PHONY: up-build up down logs migrate makemigrations test shell createsuperuser

up-build:
	$(COMPOSE) up -d --build

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f web celery celery-beat

migrate:
	$(COMPOSE) run --rm web python manage.py migrate

makemigrations:
	$(COMPOSE) run --rm web python manage.py makemigrations

test:
	$(COMPOSE) run --rm web pytest

shell:
	$(COMPOSE) run --rm web python manage.py shell

createsuperuser:
	$(COMPOSE) run --rm web python manage.py createsuperuser
