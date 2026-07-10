# Mira v2

AI cognitive companion for Ray-Ban Meta glasses. Helps people with Alzheimer's maintain independence.

Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Layout

```
apps/api/            FastAPI modular monolith (the only DB writer)
apps/dashboard/      Next.js caregiver UI — UI only, no business logic
apps/companion/      Phone app: glasses <-> backend bridge
pipelines/           Modal GPU jobs: mapping / perception / localization
packages/contracts/  Pydantic-first shared contracts (TypeScript generated)
supabase/migrations/ Database schema
infra/               Deploy configs
```

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```sh
uv sync
uv run uvicorn mira.main:app --reload
curl localhost:8000/health   # {"status":"ok"}
```

## Development

```sh
make dev        # run the API with reload
make test       # pytest
make lint       # ruff + black --check
make fmt        # autofix
make typecheck  # mypy
make check      # all of the above
```

Install git hooks once: `uv run pre-commit install`.
