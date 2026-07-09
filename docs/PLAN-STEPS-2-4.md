# Mira — Execute BUILD.md Steps 2–4 (scaffold, voice loop, agent tools)

## New requirements from user (this revision)

1. **LLM provider must be flexible: OpenAI or Gemini.** Env-driven — whichever key is present works, no code change to switch.
2. **Run `/graphify` on the plan docs** ("send this over" to the knowledge graph): ingest `docs/BUILD.md` + this plan into `graphify-out/` as the first execution step (it writes files, so it runs post-approval).

## Context

`docs/BUILD.md` (approved earlier this session) is the master plan. Step 1 (database check) is **done** — verified via Supabase MCP:

- `patients` (3 rows, seeded), `patient_cards` (3 rows, medical record lives in `card_json` jsonb), `events` (empty), `object_state` (empty, PK `(patient_id, object_name)`, `location` is **jsonb**, has `updated_at` + `source`), `object_requests` (empty), `escalations` (empty). RLS enabled on all. No TALON names.
- Consequence: **no schema changes needed.** Mock coords go into `object_state.location` jsonb (e.g. `{"x":1.2,"y":0.4,"z":2.1,"text":"on the kitchen counter"}`); `updated_at` doubles as last-seen time; `patient_info` reads `patients` + `patient_cards.card_json`.

This plan covers the next executable chunk — BUILD.md's Day-1 fast-track remainder: **Step 2 (web scaffold), Step 3 (voice loop), Step 4 (agent tools)**. Keys already exist in `.env.local` (GEMINI_API_KEY, NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY).

## Implementation

### -1. Graphify ingestion (user-requested, runs first)
Run the graphify pipeline on `/Users/jaz/covehacks/docs/` (contains BUILD.md; the private plan file gets copied in as `docs/PLAN-STEPS-2-4.md` first so both docs land in the graph). Output: `graphify-out/` in the repo root (graph.json, GRAPH_REPORT.md, graph.html). Docs-only corpus → semantic extraction via subagents or Gemini key per the skill. Report god nodes / surprising connections / suggested questions back in chat.

### 0. .gitignore first (flagged TODO in BUILD.md)
Repo has none and `.env.local` holds the service-role key. `create-next-app` generates one that includes `.env*`; verify it covers `.env.local` right after scaffolding, before any commit.

### 1. Step 2 — Scaffold
- `create-next-app` refuses non-empty dirs, and the repo root has `.claude/`, `.claude-flow/`, `.env.local`, `docs/`. Scaffold into a temp dir and move the generated files into the repo root (keeping our existing files).
- `npx create-next-app@latest --typescript --tailwind --app --no-src-dir --import-alias "@/*"` + `npm install @supabase/supabase-js @google/generative-ai openai`.
- Skip the other deps (three, tfjs, framer-motion, nodemailer) — not needed until Steps 6–10. Install when those steps start.
- `lib/supabase.ts`: two helpers — browser client (anon key) and server client (service role, server-only file guard).
- Keep pages plain-DOM friendly (constrained lens web view later).

### 2. Step 3 — Voice loop
- `app/page.tsx` (client component): one big mic button; `webkitSpeechRecognition` for STT; state machine `idle → listening → thinking → speaking` rendered as a visible status indicator (plain CSS animation, no framer-motion yet); on transcript → POST `/api/ask`; speak reply via `speechSynthesis`. Chrome-only is fine per BUILD.md.
- `app/api/ask/route.ts`: calls `lib/llm.ts` (below) with a short dementia-care-assistant system prompt: warm, short sentences, orient don't correct.
- **`lib/llm.ts` — provider-flexible LLM adapter (new requirement).** One exported function `ask(userText, tools) → { reply, toolCalls }`. Provider picked at runtime: `LLM_PROVIDER=openai|gemini` env var if set, otherwise whichever of `OPENAI_API_KEY` / `GEMINI_API_KEY` exists (Gemini wins if both, since its key is already in `.env.local`). Tools are defined **once** as plain JSON-schema declarations in `lib/tools.ts` and mapped to each provider's function-calling format inside the adapter (OpenAI `tools:[{type:"function",...}]` vs Gemini `functionDeclarations`) — route code and tools never know which provider ran. Models: `gpt-4o-mini` / `gemini-1.5-flash` (or current defaults). `// ponytail:` two providers only; add a third case when one exists.

### 3. Step 4 — Agent tools (function calling in the same `/api/ask` route)
- `lib/tools.ts` with four tools wired into function calling (provider-neutral declarations, executed server-side):
  1. `spatial_navigation(object_name)` — select from `object_state` by fuzzy `ilike` on `object_name`; return `location` jsonb.
  2. `object_history(object_name)` — most recent sighting: `object_state.updated_at` + latest matching `events` rows (`type = 'OBJECT_SIGHTING'`). Answers "where did I last keep my keys?" (mock data until Step 6b).
  3. `patient_info(query)` — read `patients` row + its `patient_cards.card_json`.
  4. `medication_lookup(query)` — Gemini's own knowledge, response must include the "not verified against a live medical database" disclaimer.
- Every tool call inserts one `events` row: `type='TOOL_CALL'` (or `OBJECT_SIGHTING` etc.), `severity='GREEN'`, plain-English `receipt_text`, tool args/result in `payload`. Use the service-role client server-side only.
- Patient selection: use the first seeded patient (`ponytail:` comment — single-patient hackathon, add real selection when multi-patient matters).
- Seed mock data once (via Supabase MCP `execute_sql`): ~4 `object_state` rows for the first patient (pills, keys, glasses case, TV remote) with jsonb locations, and 2–3 `OBJECT_SIGHTING` events so `object_history` has something real to read.

### Files created
`app/page.tsx`, `app/api/ask/route.ts`, `lib/supabase.ts`, `lib/llm.ts`, `lib/tools.ts`, `docs/PLAN-STEPS-2-4.md`, `graphify-out/*` (generated), plus create-next-app boilerplate. Also update `docs/BUILD.md`'s tools table/steps to say "OpenAI or Gemini (env-switchable)" instead of Gemini-only.

## Verification (BUILD.md §7 gates)

0. Graphify: `graphify-out/graph.json` + `GRAPH_REPORT.md` exist; god nodes/questions reported in chat; `graphify query "how does object_history work?"` returns a sensible answer.

1. `npm run dev`, open in Chrome: press mic, say "where are my pills?" → hear a spoken answer citing the mock location; status indicator cycles listening → thinking → speaking.
2. Ask "where did I last keep my keys?" → answer cites the seeded sighting.
3. Ask "what medicine do I take?" → answer drawn from `patient_cards.card_json`; ask a combination question → disclaimer present.
4. After the above, `select type, receipt_text from events order by created_at desc` via Supabase MCP → one plain-English row per tool call.
5. `git status` confirms `.env.local` is ignored.
6. Update BUILD.md tracker: Steps 3–4 → "done" once gates pass.
