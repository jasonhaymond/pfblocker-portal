.PHONY: dev test lint build up down logs shell zip

dev:
	docker compose -f compose.yml -f compose.dev.yml up --build

test:
	python -m pytest

lint:
	ruff check app tests

build:
	docker build -t pfblocker-portal:local .

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f portal

shell:
	docker compose exec portal /bin/sh

zip:
	cd .. && zip -r pfblocker-portal.zip pfblocker-portal -x 'pfblocker-portal/.git/*' 'pfblocker-portal/data/*' 'pfblocker-portal/secrets/*' 'pfblocker-portal/.env'
