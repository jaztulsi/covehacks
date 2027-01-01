# Mira

[![CI](https://github.com/jaztulsi/covehacks/actions/workflows/ci.yml/badge.svg)](https://github.com/jaztulsi/covehacks/actions/workflows/ci.yml)

The backend for an AI companion on Ray-Ban Meta glasses that helps people with Alzheimer's stay independent. Ask "Where are my pills?" or "Did I eat breakfast?" and it answers from what the glasses saw earlier. Started at CoveHacks, July 2026.

**Status: a working backend prototype.** You can chat with it today using a demo patient. It isn't connected to glasses, **it doesn't contact anyone in an emergency**, and it isn't ready for real patients.

| Part | State |
|---|---|
| Chat planner with tools: find an object, recall earlier events, patient info, reality check | Working, on demo data |
| Patient memory, event recall and scene graphs, in memory or in Postgres | Working |
| Distress check that runs before any AI, so "I've fallen" never waits on a model | Working, keyword-based |
| Alerting a caregiver | Placeholder: it replies as if an alert was sent, but nothing is sent |
| Removing personal details before a model sees them | Placeholder, does nothing yet |
| Voice, GPU vision jobs, caregiver dashboard, phone app | Designed, not built |

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12+. With no database set it runs in memory with a demo patient. Chat needs a Gemini key; see [`.env.example`](.env.example).

```sh
uv sync
make dev                       # http://localhost:8000
curl localhost:8000/v1/chat -H 'content-type: application/json' \
  -d '{"patient_id": "demo-patient", "message": "Where are my pills?"}'
make check                     # lint, types and 53 tests, no keys needed
```

## Where things are

```
apps/api/src/mira/
  planner/      the AI loop, its tools, and the distress check
  patients/     patient cards and memory
  rewind/       search over what happened earlier
  vision/       where objects were last seen
packages/contracts/   shared data types
supabase/migrations/  database schema
```

The full design, including the parts not built yet, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). It builds on ideas from the [TreeHacks 2026 Mira project](https://github.com/nathanjzhao/treehacks2026).
