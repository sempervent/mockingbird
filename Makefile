.PHONY: sync lint format typecheck test docs doctor help simulate ci

sync:
	uv sync --locked

lint:
	uv run ruff check .

format:
	uv run ruff format --check .

typecheck:
	uv run ty check

test:
	uv run pytest --cov=mockingbird --cov-branch --cov-report=term-missing --cov-report=json
	uv run python scripts/check_coverage.py coverage.json

docs:
	uv run mkdocs build --strict

doctor:
	uv run mockingbird --config config/mockingbird.mock.toml doctor

help:
	uv run mockingbird --help

simulate:
	uv run mockingbird --config config/mockingbird.mock.toml simulate

ci: sync lint format typecheck test docs doctor help
