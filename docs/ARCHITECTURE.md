# Mira v2 — System Architecture

**AI cognitive companion for Ray-Ban Meta glasses. Helps people with Alzheimer's maintain independence.**

Status: design doc, pre-implementation.
Reference analyzed: `treehacks-reference/` (TreeHacks 2026 Mira hackathon build).

---

## 1. What we take from the reference — and what we don't

The TreeHacks repo is ten loosely-coupled hackathon modules. Three ideas in it are genuinely good and survive into v2; the rest is demo scaffolding.

**Keep (proven ideas):**

| Idea | Where it lives in the reference | Why it survives |
|---|---|---|
| **Immutable event spine** | `mira-chat/lib/event-spine.ts`, `events` table with severity + idempotency keys, Supabase Realtime → zero-polling dashboard | This is the correct backbone for a care product: every interaction auditable, dashboard and escalation are just consumers of one stream. |
| **Async CV job queue** | `object_requests` (PENDING/FOUND/NOT_FOUND) + `object_state` cache | GPU work is slow and flaky; decoupling it behind a queue with a "last known state" cache is right. We generalize it. |
| **Composed specialist models, 2D perception + owned 3D math** | scenegraph/hloc/depthanything pipelines; their own lesson: "don't ask a foundation model to do geometry" | Composition beats monoliths; add a capability = plug in a model, nothing retrains. |
| **De-identification before any LLM** | FHIR-lite cards, age ranges + condition names only | Non-negotiable for health data. Kept and hardened. |

**Drop (hackathon debt):**

- **The transport hop chain**: glasses → Bluetooth → Android phone → hotspot → laptop → RTMP → mediamtx → Tailscale. Absurd (their own word). v2: companion app speaks one authenticated WebSocket to the backend. `securitycam/` disappears entirely.
- **Business logic in Next.js API routes**: the agent, tools, escalation, and event writes all live in `mira-chat/app/api/*`. v2 is Python-first; the dashboard becomes a pure frontend.
- **Ten sibling module folders with no shared contracts**: `explorer/`, `segmentation/`, `depthanything/`, `reconstruction/` each carry their own viewer + requirements.txt. v2 collapses these into one pipelines package with shared I/O schemas.
- **Fly-to-object 3D viewer as the answer surface**: cool demo, wrong UX for a person with Alzheimer's holding no screen. The answer surface is *speech* ("your pills are on the kitchen counter, next to the kettle"). The 3D viewer moves to the caregiver dashboard as a diagnostic, not the product.

---

## 2. Product surface (what the architecture must serve)

1. **Find things** — "Where are my pills?" → spoken answer with spatial context, <10 s.
2. **Rewind** — "Did I take my pill this morning?" → answer from the passive first-person memory log. *This is the differentiator; the reference doesn't have it.*
3. **Reality check** — gentle, non-confrontational grounding when the wearer is confused about time, place, or people.
4. **Safety** — distress detection ("help, I've fallen") → caregiver escalation in seconds, never gated on an LLM.
5. **Caregiver dashboard** — live timeline, alerts, patterns, zero polling.

---

## 3. Service boundaries

Four deployables. Not microservices — a modular monolith plus the things that genuinely cannot live inside it (GPU, browser, phone).

```
┌─────────────┐   WSS (audio/frames/events)   ┌──────────────────────────┐
│  Companion   │◄─────────────────────────────►│        mira-api          │
│  app (phone) │                               │  FastAPI modular monolith │
│  + glasses   │                               │                          │
└─────────────┘                               │  sessions / planner /     │
                                              │  events / rewind /        │
┌─────────────┐   Supabase Realtime + REST    │  escalation / jobs        │
│  Dashboard   │◄─────────────────────────────►│                          │
│  (Next.js,   │                               └────────┬───────┬────────┘
│  UI only)    │                                        │       │
└─────────────┘                              Postgres + │       │ HTTPS job calls
                                             Storage    │       │ + webhooks
                                        ┌───────────────▼─┐   ┌─▼───────────────┐
                                        │    Supabase     │   │  mira-pipelines  │
                                        │ (DB, Realtime,  │   │  (Modal, GPU)    │
                                        │  Auth, Storage) │   │  mapping/percep/ │
                                        └─────────────────┘   │  localization    │
                                                              └─────────────────┘
```

| Service | Owns | Never does |
|---|---|---|
| **mira-api** (Python/FastAPI) | Device sessions, voice loop, AI planner, event spine writes, escalation, job orchestration, rewind index | GPU inference; rendering UI |
| **mira-pipelines** (Python on Modal) | Batch 3D mapping, per-frame perception, localization. Stateless: blob in → JSON out, reports via webhook | Touching the DB directly; knowing about patients (gets opaque IDs only) |
| **dashboard** (Next.js) | Caregiver UI. Reads via Supabase Realtime + mira-api REST | Business logic; direct DB writes |
| **companion** (phone app) | Glasses ↔ backend bridge: wake word, audio capture/playback, frame sampling, one WSS connection | Any decision-making; storing health data |

**Rule that makes the boundaries real:** only `mira-api` writes to the database. Pipelines return results over HTTP; the dashboard writes nothing; the companion app is a dumb pipe. One writer means one place where events are appended, validated, and idempotent.

---

## 4. Folder structure

Monorepo. One repo, one PR can change a contract and both sides of it.

```
mira/
├── apps/
│   ├── api/                        # deployable: FastAPI backend
│   │   ├── src/mira/               # (structure in §5)
│   │   ├── tests/
│   │   ├── pyproject.toml
│   │   └── Dockerfile
│   ├── dashboard/                  # deployable: Next.js caregiver UI (no API routes)
│   │   ├── app/
│   │   ├── components/
│   │   └── lib/                    # supabase client, generated API types
│   └── companion/                  # deployable: phone app (glasses bridge)
│       └── (platform project — see §12)
├── pipelines/                      # deployable: Modal GPU jobs
│   ├── mapping/                    # walkthrough video → scene graph + point cloud
│   ├── perception/                 # frame(s) + query → detections / captions
│   ├── localization/               # frame → 6DoF pose against scene map
│   └── shared/                     # geometry utils, model loading, I/O schemas
├── packages/
│   └── contracts/                  # THE shared source of truth
│       ├── events.py               # event types, severities (Pydantic)
│       ├── api.py                  # request/response models
│       ├── jobs.py                 # pipeline job I/O schemas
│       └── codegen/                # → TypeScript types for dashboard/companion
├── supabase/
│   └── migrations/                 # numbered SQL, the schema in §9
├── infra/                          # deploy configs (fly.toml, modal config, vercel)
├── docs/
│   └── ARCHITECTURE.md             # this file
└── Makefile                        # dev up, test, codegen, deploy
```

Contracts are Pydantic-first with generated TypeScript — the reference had `contracts.ts` as truth and Python consumers had to guess; we invert it because the backend is Python.

---

## 5. Python backend architecture (`apps/api`)

Modular monolith. One process, one deploy, in-process function calls between modules — but module boundaries enforced by convention: **modules communicate through the event spine and each other's `service.py` facades, never by reaching into another module's tables.**

```
src/mira/
├── main.py                 # app factory, lifespan, router mounting
├── config.py               # pydantic-settings, single source of env
├── db.py                   # async engine/session (SQLAlchemy 2 + asyncpg)
├── events/                 # THE SPINE (§7)
│   ├── models.py           # Event ORM
│   ├── service.py          # append(), query(); the only event writer
│   └── bus.py              # in-process pub/sub: on_event(type, handler)
├── sessions/               # device connection lifecycle
│   ├── router.py           # /ws/device — the one glasses socket
│   ├── session.py          # per-connection state machine
│   └── audio.py            # buffering, VAD, barge-in
├── voice/
│   ├── stt.py              # streaming STT adapter
│   └── tts.py              # streaming TTS adapter
├── planner/                # AI brain (§6)
│   ├── safety.py           # deterministic pre-filter — runs BEFORE any LLM
│   ├── agent.py            # plan/act loop
│   ├── tools/              # one file per tool, typed I/O from contracts
│   │   ├── find_object.py
│   │   ├── rewind_query.py
│   │   ├── patient_info.py
│   │   ├── reality_check.py
│   │   └── escalate.py
│   ├── prompts/            # versioned prompt files
│   └── deident.py          # PHI scrubbing at the LLM boundary
├── rewind/                 # passive memory (§10)
│   ├── ingest.py           # frame/transcript → moments
│   └── query.py            # natural-language recall over moments
├── vision/                 # pipeline orchestration (§10)
│   ├── jobs.py             # create job, call Modal, handle webhook
│   └── object_state.py     # last-known-location cache
├── patients/               # patients, caregivers, cards (FHIR-lite)
├── escalation/             # notify caregivers (push/SMS/email), retries
└── api/                    # REST routers for dashboard + pipelines webhook
    ├── patients.py
    ├── events.py
    ├── jobs.py             # incl. POST /jobs/{id}/result (webhook)
    └── auth.py
```

**Why a monolith:** every hot path (voice turn) crosses sessions → planner → tools → events. Splitting those into services adds network hops to a latency budget measured in hundreds of milliseconds, for a system with dozens-to-hundreds of concurrent users. The things that scale differently (GPU, UI) are already separate deployables.

Runtime model: single asyncio process; each device WebSocket is a task; GPU work leaves the process via Modal; anything blocking (rare) goes to a thread pool. No Celery, no Redis — Postgres and the process's own event loop cover it at this scale. `# ceiling: if API replicas > 1, in-process bus fans out per-replica; move bus to Postgres LISTEN/NOTIFY then.`

---

## 6. AI planner architecture

The reference bolts function-calling onto a chat route. v2 treats the planner as a safety-critical component with a strict layer order:

```
transcript
   │
   ▼
[1] SAFETY PRE-FILTER (deterministic, <5 ms, no LLM)
   keyword/pattern match: "help", "fallen", "chest hurts", panic prosody flag
   → hit: escalate IMMEDIATELY + speak reassurance; LLM only enriches later
   │
   ▼
[2] CONTEXT ASSEMBLY
   patient card (de-identified) · last N events · object_state ·
   time/place · conversation window
   │
   ▼
[3] PLANNER LOOP (LLM + typed tools, max 3 tool rounds)
   tools: find_object · rewind_query · patient_info · reality_check ·
          escalate · answer
   │
   ▼
[4] RESPONSE SHAPER
   dementia-appropriate speech: one idea per sentence, ≤ 2 sentences,
   no "as I said earlier", warm register — enforced by prompt + validator
   │
   ▼
[5] RECEIPT
   every turn appends events: utterance, each tool call + result,
   final response — with decision + evidence payloads
```

Design rules:

- **Escalation never waits on an LLM.** Layer 1 is regex/keyword + a tiny local classifier. False positives are acceptable; a missed fall is not.
- **Tools are typed contracts, not free JSON.** Each tool declares Pydantic input/output; the loop rejects malformed calls instead of executing best-guesses.
- **Slow tools respond twice.** `find_object` on a cache miss answers immediately ("I'm looking for your pills…"), kicks a perception job, and the session pushes a follow-up utterance when the webhook lands. The planner is not blocked on GPUs.
- **De-identification is a chokepoint.** `deident.py` is the single door PHI passes through before any LLM call. Age range, conditions, first name only.
- **Prompts are versioned files**, and every event records the prompt version that produced it — you can't debug a care incident without knowing what the model was told.
- **Reality check is a tool, not a mode.** When the wearer says "I need to pick up the kids" (kids are 50), the planner calls `reality_check`, which returns the grounding facts and a redirect strategy; the LLM phrases it gently. Confrontation ("no, your children are grown") is clinically wrong; the tool encodes redirect-don't-correct.

Model choice: one strong hosted model for the planner (latency-sensitive, tool-calling), Whisper-class streaming STT, hosted streaming TTS. All behind thin adapters in `voice/` and `planner/` — swap by config, not by refactor.

---

## 7. Event system

The best idea in the reference, kept and tightened. **Append-only `events` table in Postgres = source of truth.** Everything else (dashboard, escalation, rewind patterns) is a consumer.

- **Write path:** only `events/service.py` appends. Validated against `contracts.events`, idempotency key required for anything retried (webhooks, escalations).
- **In-process fan-out:** `events/bus.py` — handlers subscribe by type (`ESCALATED` → notifier, `OBJECT_LOCATED` → session follow-up speech). Synchronous append, async handlers.
- **Out-of-process fan-out:** Supabase Realtime on `events` → dashboard updates with zero polling and zero backend code. (Reference proved this works; no reason to build a WS fan-out ourselves.)
- **Severity ladder:** `GREEN` (routine) / `YELLOW` (notable — confusion episode) / `ORANGE` (needs attention — missed meds pattern) / `RED` (emergency — always escalates).

Event taxonomy (superset of the reference's):

```
UTTERANCE_HEARD          ASSISTANT_SPOKE           PLANNER_STEP
FIND_OBJECT_REQUESTED    OBJECT_LOCATED            OBJECT_NOT_FOUND
REWIND_QUERY             REWIND_ANSWERED           MOMENT_CAPTURED
REALITY_CHECK_GIVEN      CONFUSION_DETECTED
DISTRESS_DETECTED        ESCALATED                 ESCALATION_ACKED
JOB_STARTED              JOB_COMPLETED             JOB_FAILED
SESSION_STARTED          SESSION_ENDED             DEVICE_OFFLINE
```

Skipped: Kafka/Redis streams/outbox pattern. Postgres insert + Realtime + in-process bus covers one facility's worth of traffic. `# ceiling: >~100 events/s sustained or multi-region — revisit with a real broker.`

---

## 8. API design

Three distinct consumer-shaped surfaces, all served by `mira-api`:

**A. Device WebSocket** — `WSS /ws/device` (companion app; auth: device token)

```
client → server: {audio_chunk} | {frame, ts, pose_hint} | {wake} | {end_utterance}
server → client: {tts_chunk} | {display_text} | {session_state} | {config}
```

One socket per glasses session. Binary frames for audio, JSON control messages. Barge-in: client can interrupt TTS; server cancels the speaking task.

**B. Dashboard/Caregiver REST** — (auth: Supabase JWT, caregiver role)

```
GET  /v1/patients                        list my patients
GET  /v1/patients/{id}                   profile + card + status
GET  /v1/patients/{id}/events?since&type&severity&limit
GET  /v1/patients/{id}/timeline/summary  LLM day-summary for caregivers
GET  /v1/patients/{id}/objects           object_state snapshot
GET  /v1/patients/{id}/scene             latest scene graph (viewer diagnostic)
POST /v1/patients/{id}/messages          caregiver → wearer voice note
POST /v1/escalations/{id}/ack
PATCH /v1/patients/{id}/card             update medical card
```

Live updates come from Supabase Realtime, not REST polling.

**C. Pipelines callback** — (auth: signed webhook secret)

```
POST /v1/jobs/{job_id}/result            Modal reports job output (idempotent)
```

Conventions: `/v1` prefix; cursor pagination on event lists; errors as RFC 7807 problem+json; every mutating endpoint accepts `Idempotency-Key`. OpenAPI schema is generated from the FastAPI app and drives the dashboard's TypeScript client via `packages/contracts/codegen`.

---

## 9. Database schema

Postgres (Supabase). Multi-tenant from day one via `patient_id` scoping + RLS for dashboard reads; only mira-api holds the service-role key.

```sql
-- People
patients            (id uuid PK, display_name, home_id, tz, created_at, updated_at)
caregivers          (id uuid PK, auth_user_id → supabase auth, name, phone, email)
patient_caregivers  (patient_id FK, caregiver_id FK, role,          -- 'primary'|'family'|'professional'
                     notify_min_severity, PK(patient_id, caregiver_id))

-- Medical context (FHIR-lite, versioned as in the reference)
patient_cards       (id uuid PK, patient_id FK, card_json jsonb,    -- meds, conditions, routines, people
                     schema_version int, source, created_at)        -- append-only; latest wins

-- Devices
devices             (id uuid PK, patient_id FK, kind,               -- 'glasses'|'companion'
                     token_hash, last_seen_at, status)

-- THE SPINE
events              (id uuid PK, patient_id FK, session_id uuid,
                     type text, severity text,                      -- values owned by contracts, not CHECKs
                     receipt_text text,                             -- human-readable one-liner
                     payload jsonb, evidence jsonb,                 -- structured detail, source citations
                     prompt_version text, source text,
                     idempotency_key text UNIQUE WHERE NOT NULL,
                     created_at timestamptz)
                     -- INDEX (patient_id, created_at DESC); (patient_id, type); append-only, no UPDATE grant

-- GPU work (generalizes the reference's object_requests)
jobs                (id uuid PK, patient_id FK, kind,               -- 'map_scene'|'find_object'|'localize'
                     input jsonb, status,                           -- 'queued'|'running'|'succeeded'|'failed'
                     result jsonb, error text,
                     created_at, started_at, finished_at)

-- Spatial memory
scenes              (id uuid PK, patient_id FK, version int,
                     graph_json jsonb,                              -- object graph: labels, centroids, relations
                     pointcloud_url text,                           -- Supabase Storage blob
                     built_from_job FK, created_at)                 -- versioned; latest active
object_state        (patient_id FK, object_name text,
                     location jsonb,                                -- {room, anchor, xyz, description}
                     confidence float, source, updated_at,
                     PK(patient_id, object_name))

-- Rewind (the differentiator)
moments             (id uuid PK, patient_id FK, ts timestamptz,
                     kind,                                          -- 'frame'|'utterance'|'activity'
                     caption text,                                  -- VLM caption: "holding pill bottle at sink"
                     transcript text, media_url text,               -- Storage; subject to retention policy
                     embedding vector(768),                         -- pgvector, semantic recall
                     location jsonb)
                     -- INDEX (patient_id, ts DESC); ivfflat on embedding

-- Escalation
escalations         (id uuid PK, patient_id FK, event_id FK,
                     channel, target, status,                       -- 'sent'|'delivered'|'acked'|'failed'
                     attempt_count int, acked_by FK caregivers,
                     acked_at, response_payload jsonb, created_at)
```

Notes:
- **Events append-only** — enforced by revoking UPDATE/DELETE, not by trust.
- **pgvector for rewind** instead of a separate vector DB. Same database, same backups, same RLS.
- **Media retention:** `moments.media_url` blobs auto-expire (30 days default, per-patient configurable); captions/embeddings persist. Recall stays; raw footage of someone's home doesn't accumulate forever.
- **RLS:** caregivers read only rows for patients they're linked to via `patient_caregivers`. Wearer-side has no direct DB access at all (everything through mira-api).

---

## 10. Vision pipeline

Two planes, following the reference's proven split, minus the module sprawl:

**Offline — mapping (per home, occasional).** Caregiver walks the home with a phone → video upload → `pipelines/mapping` on Modal GPU: SfM/depth → poses + dense point cloud → open-vocab detection per frame → 3D backprojection and cross-view merging → **scene object graph** (labels, 3D centroids, room labels, relations). Result stored as a new `scenes` version. Runs on setup, re-runs on demand ("we rearranged the living room").

**Online — perception (per session, cheap).** Companion app samples frames (~0.5–1 fps while a session is active). Two consumers:

1. **find_object:** check `object_state` cache → if stale/missing, `pipelines/perception` job over recent frames + the scene graph prior ("pills usually kitchen counter") → answer spoken when webhook lands; cache updated. Everyday objects move; the map is the prior, recent frames are the evidence.
2. **Rewind ingest:** sampled frames → lightweight VLM caption + embedding → `moments` row. This is passive and continuous — it's what makes "did I take my pill?" answerable: query embeds the question, retrieves matching moments, planner answers with time-grounded evidence ("Yes — at 8:15 this morning at the kitchen sink").

**Localization** (`pipelines/localization`): frame → 6DoF pose against the scene map, used to attach room/place labels to moments and answers. Coarse room-level is enough for v2 speech answers. `# ceiling: continuous DPVO-style tracking only if we ever need live AR overlays — we don't; glasses have no display API.`

Learned from the reference and honored: **models do 2D perception; our code does the 3D math.**

## 11. Voice pipeline

Latency budget for a turn: **wearer stops speaking → first TTS audio < 1.5 s.**

```
glasses mic ─BT─ companion app ─WSS─► sessions/audio
                                        │ VAD + streaming STT (partials)
                                        ▼
                              safety pre-filter (on partials too —
                              distress triggers before end of sentence)
                                        ▼
                              planner (context pre-warmed at wake word)
                                        ▼
                              streaming TTS ─WSS─► companion ─BT─► glasses speaker
```

- **Wake word** ("Hey Mira") detected on the companion app (reference ships a Picovoice-style model) — no audio leaves the phone until wake or an active session.
- **Streaming everywhere:** STT partials feed the safety filter continuously; TTS is chunk-streamed and starts before the full response is generated; planner context (patient card, recent events) is fetched during wake-word confirmation, not after transcription.
- **Barge-in:** wearer speech during TTS cancels playback — table stakes for users who repeat questions.
- **Two-phase answers** for slow tools (§6): acknowledge in <1.5 s, deliver the found answer as a follow-up utterance.

## 12. Meta glasses integration

Hard constraints (unchanged since the reference, verify against current SDK at build time): Ray-Ban Meta exposes **camera + mic to a phone companion app only** — no on-glasses code, no display, no IMU. So the companion app is unavoidable; the design goal is to keep it **dumb**.

- Built on Meta's **Wearables Device Access Toolkit** (the official successor to the hacky path the reference used) — glasses stream audio and camera to the companion app over the standard SDK; no RTMP, no mediamtx, no Tailscale.
- Companion app responsibilities, exhaustively: pair with glasses; run wake word; forward audio/frames over one authenticated WSS; play TTS back; buffer-and-retry through connectivity gaps; surface "Mira is offline" as a spoken message. Nothing else — no health data at rest, no decisions.
- **Degraded modes are first-class:** glasses off/dead → companion phone's own mic/speaker works as fallback; no connectivity → companion speaks a canned "I can't help right now, calling <caregiver> instead" flow for distress (dialer intent works offline).
- Platform choice (single platform first, wearer households standardize on one phone) is a build-time decision pending current toolkit support matrix — the WSS protocol in §8-A is the contract either way.

## 13. Caregiver dashboard

Next.js on Vercel, **UI only** — the reference's most important structural mistake (business logic in API routes) is banned here. Reads: Supabase Realtime subscription on `events` + `escalations` (RLS-scoped) for live data, mira-api REST for everything derived. Writes: only via mira-api.

Screens:

1. **Home / multi-patient board** — per patient: status chip (last event severity), last seen, active alerts.
2. **Patient timeline** — the event spine rendered as a feed; filter by severity/type; each event expands to show `receipt_text` → payload/evidence (which tool ran, what it cited, prompt version). This doubles as the audit UI.
3. **Alerts** — RED/ORANGE escalations with ack workflow; ack writes back and stops the retry ladder (push → SMS → voice call as fallback chain).
4. **Day summary** — LLM-written caregiver digest ("3 medication questions this morning, pills confirmed taken at 8:15, one confusion episode at 4 pm, redirected calmly") — generated by mira-api, not client-side.
5. **Patterns** — simple derived views over events: question frequency trend, confusion episodes by time of day, objects most searched. SQL over the spine, no ML. `# ceiling: predictive "check the fridge first" learning is a later fast-follow, needs months of data anyway.`
6. **Setup** — patient card editor, caregiver invites + notify thresholds, walkthrough-video upload (kicks a `map_scene` job), scene viewer (the reference's 3D explorer, demoted to a diagnostic embed), retention settings.

## 14. Deployment plan

| What | Where | Why |
|---|---|---|
| mira-api | Fly.io / Railway (Docker, 1 region, 1–2 instances) | Long-lived WebSockets, simple deploys |
| pipelines | Modal (GPU serverless) | Proven in the reference; scale-to-zero fits bursty jobs |
| DB/Auth/Realtime/Storage | Supabase | One vendor covers four needs already validated |
| dashboard | Vercel | It's a Next.js app |
| companion | TestFlight/Play internal track | Standard mobile pipeline |

Environments: `dev` (local API + Supabase local + recorded audio/frame fixtures — no glasses needed to develop the whole voice loop) and `prod`. No staging until there's a second engineer. CI: lint + typecheck + tests + contract codegen check on PR; deploy on merge to main.

Observability: structured JSON logs with `session_id`/`patient_id`; Sentry both apps; one latency histogram that matters (utterance-end → first-TTS-byte); uptime alert on `/healthz` and on `DEVICE_OFFLINE` event rates. The event spine itself is the audit log.

Secrets: platform secret stores only. PHI never in logs — the de-identification chokepoint (§6) also gates log fields.

## 15. Deliberately skipped (and when to add)

- **Kafka / Redis / Celery / outbox** → Postgres + in-process bus. Add a broker at >100 events/s or multi-replica fan-out.
- **Microservices** → modular monolith. Split a module out only when its scaling or team boundary demands it.
- **Separate vector DB** → pgvector. Revisit past ~10 M moments per patient (never).
- **Continuous 6DoF live tracking (DPVO)** → room-level localization. Live tracking only matters for AR overlays the hardware can't display.
- **Fall detection via IMU** → hardware doesn't expose it; voice-triggered distress + escalation covers v2. Revisit if a wearable sensor is added.
- **Multi-facility / org hierarchy** → schema is patient-scoped and RLS-ready; org layer is additive when a facility customer exists.
- **Android + iOS companions simultaneously** → one platform first; the WSS contract keeps the second cheap.
- **HIPAA formalization** (BAAs, SOC2) → architecture keeps PHI in one place with de-identified LLM boundaries so compliance is paperwork, not a rewrite. Do before any real patient data.
