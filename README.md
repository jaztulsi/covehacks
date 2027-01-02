<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/hero-dark.svg">
  <img src="docs/img/hero-light.svg" width="100%" alt="Mira: a memory companion for people with Alzheimer's. A floor plan of the demo home shows where the pills, reading glasses and house keys were last seen.">
</picture>

<div align="center">

[![CI](https://github.com/jaztulsi/covehacks/actions/workflows/ci.yml/badge.svg)](https://github.com/jaztulsi/covehacks/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Status: prototype](https://img.shields.io/badge/status-prototype-orange)

[How it works](#how-it-works) · [What works today](#what-works-today) · [Run it](#run-it) · [Full design](docs/ARCHITECTURE.md)

</div>

Mira is meant to run on Ray-Ban Meta glasses. Ask "Where are my pills?" or "Did I eat breakfast?" and it answers from what the glasses saw earlier. This repo is the backend, started at CoveHacks in July 2026.

> [!WARNING]
> This is a prototype on demo data. It isn't connected to glasses, **it doesn't contact anyone in an emergency**, and it isn't ready for real patients.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/turn-dark.svg">
  <img src="docs/img/turn-light.svg" width="100%" alt="One question, step by step: a distress check without AI, then context, then Gemini with tools for up to three rounds. Dashed boxes are placeholders.">
</picture>

Here is one question, all the way through:

```mermaid
sequenceDiagram
    actor M as Margaret (demo patient)
    participant S as Distress check
    participant C as Context
    participant G as Gemini
    participant H as Home map
    M->>S: Where are my pills?
    S->>C: nothing dangerous, go on
    C->>G: her card, routines, memories, current room
    G->>H: find_object("pills")
    H-->>G: kitchen, on the counter, seen 25 min ago
    G-->>M: a short, calm answer
```

## The whole system

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/system-dark.svg">
  <img src="docs/img/system-light.svg" width="100%" alt="System map: the API and storage are built. The glasses, phone app, vision jobs and caregiver dashboard are designed but not built.">
</picture>

## What works today

| Part | State |
|---|---|
| Finding objects on the home map | Works, on demo data |
| Patient card, routines and recall of past moments, given to the model with every question | Works, in memory or in Postgres |
| Distress check before any AI | Works, by matching words |
| The `rewind_query`, `patient_info` and `reality_check` tools | Placeholders that return fixed sample answers |
| Alerting a caregiver | Placeholder: **it says an alert was sent, but nothing is sent** |
| Hiding personal details from the model | Placeholder, does nothing yet |
| Voice, GPU vision, dashboard, phone app | Designed, not built |

<details>
<summary>Database</summary>

```mermaid
erDiagram
    patients ||--o{ patient_cards : "has, newest wins"
    patients ||--o{ moments : "lived through"
    patients ||--o| scene_graphs : "lives in"
    patients {
        uuid id PK
        text display_name
        text tz
    }
    patient_cards {
        uuid id PK
        uuid patient_id FK
        jsonb card_json
        int schema_version
    }
    moments {
        uuid id PK
        uuid patient_id FK
        timestamptz ts
        text caption
        vector embedding "768 numbers, searched by meaning"
    }
    scene_graphs {
        uuid patient_id PK
        jsonb graph_json
        timestamptz updated_at
    }
```

Cards are never edited, only added, so there is always a history.

</details>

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

It builds on ideas from the [TreeHacks 2026 Mira project](https://github.com/nathanjzhao/treehacks2026).
