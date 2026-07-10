.PHONY: dev test lint fmt typecheck check codegen

dev:
	uv run uvicorn mira.main:app --reload

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run black --check .

fmt:
	uv run ruff check --fix .
	uv run black .

typecheck:
	uv run mypy

check: lint typecheck test

codegen:
	@echo "TODO: contracts -> TypeScript (packages/contracts/src/contracts/codegen)"
