.PHONY: install run migrate test lint compose-up compose-down

install:
	python -m pip install -e '.[dev]'

run:
	uvicorn quant_platform.components.api.main:app --reload --host 127.0.0.1 --port 8000

migrate:
	alembic upgrade head

test:
	pytest

lint:
	ruff check .

compose-up:
	docker compose up --build

compose-down:
	docker compose down
