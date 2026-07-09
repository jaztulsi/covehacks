# Graph Report - .  (2026-07-09)

## Corpus Check
- Corpus is ~7,766 words - fits in a single context window. You may not need a graph.

## Summary
- 120 nodes · 170 edges · 14 communities (8 shown, 6 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 3 edges (avg confidence: 0.92)
- Token cost: 75,409 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Agent & Voice Loop Code|Agent & Voice Loop Code]]
- [[_COMMUNITY_TypeScript Config|TypeScript Config]]
- [[_COMMUNITY_Spatial Memory & Agent Tools|Spatial Memory & Agent Tools]]
- [[_COMMUNITY_Mira Product Concepts|Mira Product Concepts]]
- [[_COMMUNITY_Dev Dependencies|Dev Dependencies]]
- [[_COMMUNITY_Runtime Dependencies|Runtime Dependencies]]
- [[_COMMUNITY_App Layout|App Layout]]
- [[_COMMUNITY_Voice UI Page|Voice UI Page]]
- [[_COMMUNITY_Build Plan Documents|Build Plan Documents]]
- [[_COMMUNITY_Reality Check Test|Reality Check Test]]
- [[_COMMUNITY_Tooling Boilerplate Docs|Tooling Boilerplate Docs]]
- [[_COMMUNITY_Next Config|Next Config]]
- [[_COMMUNITY_PostCSS Config|PostCSS Config]]
- [[_COMMUNITY_README Boilerplate|README Boilerplate]]

## God Nodes (most connected - your core abstractions)
1. `compilerOptions` - 16 edges
2. `supabaseAdmin()` - 9 edges
3. `narrateRecent()` - 8 edges
4. `firstPatientId()` - 8 edges
5. `logEvent()` - 8 edges
6. `events table` - 8 edges
7. `checkConfusion()` - 7 edges
8. `executeTool()` - 7 edges
9. `Gemini Agent (the brain, function calling)` - 7 edges
10. `lib/tools.ts provider-neutral tool declarations` - 7 edges

## Surprising Connections (you probably didn't know these)
- `askGemini()` --references--> `@google/generative-ai`  [EXTRACTED]
  lib/llm.ts → package.json
- `POST()` --calls--> `checkConfusion()`  [EXTRACTED]
  app/api/ask/route.ts → lib/confusion.ts
- `POST()` --calls--> `ask()`  [EXTRACTED]
  app/api/ask/route.ts → lib/llm.ts
- `POST()` --calls--> `narrateRecent()`  [EXTRACTED]
  app/api/ask/route.ts → lib/rewind.ts
- `POST()` --calls--> `logEvent()`  [EXTRACTED]
  app/api/ask/route.ts → lib/tools.ts

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Vision-First Core Loop (scan → sightings → ask → answer on lens)** — docs_build_room_scan_pipeline, docs_build_snapshot_sightings, docs_build_gemini_agent, docs_build_object_state, docs_build_events, docs_build_glasses_web_app [EXTRACTED 1.00]
- **Readers of the One Shared Event Log (§12 rule)** — docs_build_supabase_event_log, docs_build_rewind, docs_build_reality_check, docs_build_object_history, docs_build_caregiver_dashboard, docs_build_ios_caregiver_app, docs_build_real_alerts [EXTRACTED 1.00]
- **Steps 2-4 Implementation Chunk (scaffold + voice loop + agent tools)** — docs_plan_steps_2_4_voice_loop, docs_plan_steps_2_4_ask_route, docs_plan_steps_2_4_llm_adapter, docs_plan_steps_2_4_tools_ts, docs_plan_steps_2_4_supabase_helpers [EXTRACTED 1.00]

## Communities (14 total, 6 thin omitted)

### Community 0 - "Agent & Voice Loop Code"
Cohesion: 0.24
Nodes (16): POST(), POST(), checkConfusion(), cosine(), embed(), ask(), askGemini(), askOpenAI() (+8 more)

### Community 1 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+11 more)

### Community 2 - "Spatial Memory & Agent Tools"
Cohesion: 0.18
Nodes (17): Gemini Agent (the brain, function calling), medication_lookup tool, Modal (GPU cloud for scan + sightings), object_history tool, object_state table, patient_info tool, patients table (FHIR-shaped), Room Scan Pipeline (COLMAP SfM + Grounding DINO on Modal) (+9 more)

### Community 3 - "Mira Product Concepts"
Cohesion: 0.16
Nodes (15): Caregiver Web Dashboard (Supabase Realtime), confusion_check tool (Rewind trigger), Confusion Loop Detection (lib/confusion.ts), Distress/Shake Detection (TensorFlow.js MoveNet heuristics), escalations table, events table, Glasses Web App (patient-facing surface), Mira Caregiver iOS App (SwiftUI) (+7 more)

### Community 4 - "Dev Dependencies"
Cohesion: 0.13
Nodes (14): devDependencies, tailwindcss, @tailwindcss/postcss, @types/node, @types/react, @types/react-dom, typescript, name (+6 more)

### Community 5 - "Runtime Dependencies"
Cohesion: 0.29
Nodes (7): dependencies, @google/generative-ai, next, openai, react, react-dom, @supabase/supabase-js

### Community 6 - "App Layout"
Cohesion: 0.40
Nodes (3): geistMono, geistSans, metadata

### Community 8 - "Build Plan Documents"
Cohesion: 1.00
Nodes (3): Mira Build Plan (BUILD.md), Plan: Execute BUILD.md Steps 2-4, Graphify ingestion of plan docs

## Knowledge Gaps
- **50 isolated node(s):** `geistSans`, `geistMono`, `metadata`, `Status`, `STATUS_TEXT` (+45 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `dependencies` connect `Runtime Dependencies` to `Dev Dependencies`?**
  _High betweenness centrality (0.083) - this node is a cross-community bridge._
- **Why does `askGemini()` connect `Agent & Voice Loop Code` to `Runtime Dependencies`?**
  _High betweenness centrality (0.072) - this node is a cross-community bridge._
- **Why does `@google/generative-ai` connect `Runtime Dependencies` to `Agent & Voice Loop Code`?**
  _High betweenness centrality (0.072) - this node is a cross-community bridge._
- **What connects `geistSans`, `geistMono`, `metadata` to the rest of the system?**
  _51 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `TypeScript Config` be split into smaller, more focused modules?**
  _Cohesion score 0.1 - nodes in this community are weakly interconnected._
- **Should `Dev Dependencies` be split into smaller, more focused modules?**
  _Cohesion score 0.13333333333333333 - nodes in this community are weakly interconnected._