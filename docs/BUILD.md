# Mira — Build Plan

A voice assistant for dementia patients, built for Ray-Ban Display glasses, with a companion iOS app.

**One line:** Mira lives on the patient's glasses, answers what they ask, notices when they're confused, and keeps their family informed — through a free-tools stack and a paired iOS app.

> ✅ Resolved: `.gitignore` exists and covers `.env.local`.

---

## 1. The Two Surfaces

**Surface 1 — The Glasses (patient-facing, primary).** The patient wears Ray-Ban Display glasses. They talk, Mira answers out loud *and* shows a large-text answer card on the lens. They never touch a screen. Runs as a web app pushed to the lens via Meta's Web App path — plain HTML/CSS/JS, no app store — so the same code that runs in a laptop browser today runs on the glasses once they arrive.

**Surface 2 — The iOS App (caregiver-facing + glasses bridge).** A native SwiftUI app that does two jobs:

1. **Caregiver companion** — live timeline, confusion-frequency chart, real alerts, on the family member's phone.
2. **Glasses bridge** — Meta's Wearables Device Access Toolkit has a native Swift SDK; the iOS app is what actually pairs with the glasses, handles permissions, and can carry richer motion/orientation data than the web path alone.

Why both: the glasses are for the patient, who cannot manage an app. The iPhone is for the caregiver, who lives in apps. Same backend, same event log, two different front doors.

### What Mira honestly does not do (say these on stage, every time)

- Not a medical diagnostic device.
- Not a certified fall detector — a heuristic, and it can be wrong.
- Repeated-question counting is a helpful hint, not a clinical score.

---

## 2. The Core Loop (vision-first)

This is the spine of the product. Everything else hangs off it.

### Phase A — Scan the room once

Record a 1–2 minute walkthrough video on a phone → upload to a Modal GPU endpoint:

1. Structure-from-motion (COLMAP) → 3D point cloud.
2. Open-vocabulary object detection (Grounding DINO) per sampled frame.
3. Backproject detections through depth + camera pose → real `(x, y, z)` per object.
4. Merge duplicate detections across frames.
5. Output a scene object graph `{label → x, y, z}` → **upsert into Supabase `object_state`**.

Once the scan lands in Supabase, the LLM can answer against it. Nothing downstream cares whether coordinates came from a scan or were mocked — same table.

### Phase B — Keep it fresh with snapshot sightings

No continuous video streaming, no live SLAM. Instead:

- Every ~30 seconds, the glasses camera takes **one still frame**.
- A lightweight Modal detection endpoint (detection only, no SfM) identifies objects in it.
- Each sighting writes one plain-English row to `events` — *"Keys seen on the kitchen counter at 2:14pm"* — and updates `last_seen_at` / `last_seen_location_text` on `object_state`.

**Privacy rules, enforced in code:** explicit on-screen consent toggle before any camera capture starts; persistent visible recording indicator while active; only detections/derived data go to the server — never raw video frames beyond the single processed snapshot.

### Phase C — Ask anything

The Gemini agent answers with function calling against these tools:

| Tool | Answers | Reads |
|---|---|---|
| `spatial_navigation(object)` | "Where are my pills?" (current coords, 3D fly-to) | `object_state` |
| `object_history(object)` | "Where did I *last* keep my keys?" | sighting rows in `events` + `last_seen_*` |
| `patient_info(query)` | "What medicine do I take, and when?" | `patients` (FHIR-shaped) |
| `medication_lookup(query)` | "Is it safe to take these together?" | Gemini knowledge + disclaimer |
| `confusion_check()` | Rewind trigger | recent `events` |

### Phase D — Answer on the lens

Every answer is spoken aloud (SpeechSynthesis) **and** rendered as a large-text answer card in the web app UI. Because the glasses run that same web app via Meta's Web App path, the card is what appears on the Ray-Ban Display screen.

---

## 3. GPU Budget

**Short answer: effectively $0, and you never need a GPU of your own.**

| Workload | Hardware | Time | Cost (Modal) |
|---|---|---|---|
| One full room scan (1–2 min video, ~100–200 sampled frames) | 1× T4 (16 GB) or A10G (24 GB) | ~5–15 min | ~$0.10–0.30 per scan |
| Snapshot sighting (one frame, detection only) | same | ~0.2–0.5 s | fractions of a cent |
| A 12-hour day of sightings (1 frame / 30 s) | same | ~15–25 min total | ~$0.30–0.50/day |

- Grounding DINO + COLMAP need ~8–12 GB VRAM — a T4 is enough.
- Modal's free credits (~$30/month) cover **100+ full scans or weeks of daily sightings**. The hackathon fits comfortably inside the free tier.
- **Rejected:** continuous live SLAM — a dedicated all-day GPU (~$25+/day), and Meta's toolkit doesn't expose a continuous video stream to web apps anyway. Snapshot sightings gives the same "it knows where I last put things" experience for ~1% of the cost.

---

## 4. Architecture, In Plain Words

```
Ray-Ban Glasses ──speaks/sees──▶ Web App (on the lens, via Meta Web App path)
                                      │
                                      ▼
                           Gemini Agent (the brain)
                           ├─ spatial_navigation (3D map)
                           ├─ object_history   (sighting log)
                           ├─ patient_info     (medical record)
                           ├─ medication_lookup (safety check)
                           └─ confusion_check  (Rewind trigger)
                                      │
                                      ▼
                      Supabase (one shared event log)
                                      │
                      ┌───────────────┴───────────────┐
                      ▼                               ▼
         Web Dashboard (backup/testing)     iOS App (caregiver + pairing)
```

Everything — every question, answer, sighting, alert, and rewind — writes one plain-English sentence into the same event log the moment it happens. The glasses read from it and write to it live. The iOS app reads from it live too. Nothing is duplicated.

---

## 5. Everything Needed — All Free

| Piece | What it's for | Tool | Cost |
|---|---|---|---|
| The brain | Understands questions, calls tools | Google Gemini API | Free tier |
| Hearing (glasses/web) | Speech to text | Browser Web Speech API | Free |
| Talking back (glasses/web) | Text to speech | Browser SpeechSynthesis API | Free |
| Hearing/talking (iOS native) | Speech in/out on the phone app | Apple Speech framework + AVSpeechSynthesizer | Free, built into iOS |
| Database | Patients, objects, events | Supabase | Free tier |
| Live updates | Dashboard + iOS app update instantly | Supabase Realtime | Free with Supabase |
| 3D room scanning + sightings | Video → 3D map; snapshot detection | Modal (GPU cloud) | Free trial credits |
| Shake/fall detection | Watches for sudden movement | TensorFlow.js (MoveNet) web / Vision framework iOS | Free |
| 3D viewer | Shows room, flies to objects | Viser | Free, open source |
| Family alerts | Real notification, confirmed delivery | Gmail + Nodemailer, or iOS push notifications | Free |
| Glasses pairing | Connects iOS app to the physical glasses | Meta Wearables Device Access Toolkit (Swift SDK) | Free during developer preview |
| Code hosting | Where the code lives | GitHub | Free |
| Web hosting | Public link to the web/glasses app | Vercel | Free tier |
| iOS distribution | Getting the app onto a phone during building | Xcode + TestFlight | Free tier |

No Anthropic key. No OpenAI key. No Twilio key.

---

## 6. Build Steps — Paste-Ready, Confirm Each Before the Next

### Step 1 — Database check
Connect to the Supabase project. List every existing table. Confirm `patients`, `object_state`, `events`, and `escalations` exist and are named correctly (not TALON names). Do not create or delete anything yet — just report what's there.

### Step 2 — Web scaffold (used for both glasses-later and testing-now)
Scaffold a Next.js + TypeScript + Tailwind app. This will later be pushed to Ray-Ban Display glasses via Meta's Web App path, so keep it as plain HTML/CSS/JS-compatible as possible — avoid anything that only works in a full browser and not on the lens's constrained web view. Wire up the Supabase client using the keys already in `.env.local`.

### Step 3 — Voice loop (free tools only)
1. A mic button using the browser's Web Speech API (SpeechRecognition) — no Whisper, no paid key.
2. Send the transcribed text to Google Gemini (`GEMINI_API_KEY`) with a simple dementia-care-assistant prompt.
3. Speak Gemini's answer back using the browser's SpeechSynthesis API — no OpenAI TTS, no paid key.

Demo gate: press the button, talk, hear an answer back.

### Step 4 — Agent tools
Add tools to the Gemini agent via function calling:

1. `spatial_navigation(object_name)` — looks up `object_state`, returns coordinates. Placeholder/mock coordinates for now.
2. `object_history(object_name)` — returns the most recent sighting(s) of an object from `events` and `object_state.last_seen_at` / `last_seen_location_text`. Answers "where did I *last* keep my keys?" from past vision. Returns mock sightings until Step 6b exists.
3. `patient_info(query)` — looks up `patients` (mock FHIR-shaped data if not already seeded).
4. `medication_lookup(query)` — Gemini's own knowledge with a clear "not verified against a live medical database" disclaimer; live search can be added later without changing the interface.

`object_state` needs sighting-aware columns: `last_seen_at timestamptz`, `last_seen_location_text text`. Log every tool call to `events` as one plain-English sentence (`receipt_text`).

### Step 5 — Confusion detection + Rewind + Reality Check *(the differentiator — never cut this)*
Build `lib/confusion.ts`: embed each user question (Gemini's embedding model, free tier), compare semantically against questions asked in the last 15 minutes. Three semantic matches triggers `CONFUSION_LOOP_DETECTED`.

Build `/api/rewind`: pulls `receipt_text` for the last 10 minutes from `events`, narrates it under a gentle, validation-therapy style prompt (orient, don't correct, never say "you already asked me that"). Speak it aloud automatically when confusion is detected.

Add a patient-pressed **Reality Check** button that calls the same narration endpoint but logs `REALITY_CHECK_REQUESTED` instead, and writes **zero** rows to any alerts/escalations table. Enforce in code, not just the prompt — write a test that proves it.

### Step 6 — Real 3D scan (Modal)
The offline pipeline from §2 Phase A: video → SfM point cloud → Grounding DINO per frame → backprojection → merged `{label → x, y, z}` → upsert into `object_state`, replacing Step 4's mocks. Same table, so no other code changes. Wrap as a callable Modal endpoint; test video comes from a phone.

### Step 6b — Snapshot-sightings endpoint (the "live update" mechanism)
A second, cheap Modal function: takes **one image**, runs detection only (no SfM), writes one sighting sentence per recognized object to `events` and updates `last_seen_at` / `last_seen_location_text` on `object_state`. The web app calls it every ~30 s with a still frame from `getUserMedia` — behind the consent toggle, with the recording indicator on. This is what makes `object_history` answer from *today*, not from the last full scan.

### Step 7 — 3D viewer + camera fly-to
Add a Viser-based 3D point cloud viewer showing the room from Step 6. When `spatial_navigation` fires, animate the camera flying to the found object's coordinates.

### Step 8 — Distress/shake detection
Browser-based pose tracking with TensorFlow.js MoveNet via `getUserMedia`. Two heuristics from the keypoint stream: (a) **shaking** = high-frequency oscillation in limb/head position over a short rolling window; (b) **fall** = sudden large vertical drop in hip/torso keypoints followed by stillness. Log `DISTRESS_DETECTED` to `events` with a confidence score. Explicit on-screen consent toggle before any monitoring; persistent visible recording indicator while active. Only derived keypoints are sent to the server — never raw video frames.

### Step 9 — Caregiver web dashboard (fallback/testing surface)
Real-time dashboard page: live event timeline, confusion-frequency chart over time, via Supabase Realtime (zero polling). This is the testing surface before the iOS app exists — same data the iOS app will show later.

### Step 10 — Real alerts
On `DISTRESS_DETECTED` or a caregiver-worthy event: write an escalation row as `pending`, await the actual send (Nodemailer + free Gmail, or push once the iOS app exists), then update to `sent` or `failed` based on the real result. Never mark `sent` before delivery is confirmed. Prove with a test.

### Step 11 — iOS app scaffold
Native SwiftUI app, **Mira Caregiver**:
1. Reads the same Supabase project (supabase-swift) for the live timeline and confusion chart.
2. Receives push notifications for alerts (Apple's free push system).
3. Integrates Meta's Wearables Device Access Toolkit (Swift SDK) for glasses pairing.

No duplicated backend logic — this app only reads/displays the same event log and receives alerts; all thinking stays in the Gemini agent on the web side.

### Step 12 — Glasses deployment (only once hardware arrives)
Deploy the web app to Ray-Ban Display glasses via Meta's Web App path. Confirm mic, speaker, and camera access work through the lens, and that the large-text answer card renders on the display. If the constrained web view breaks something built for a full browser, fix it here — presentation layer only, never the core agent/tool logic.

---

## 7. How to Test Each Part (No Glasses Needed Until Step 12)

- **Voice (Step 3):** talk into the laptop mic, listen for the answer, in Chrome.
- **Tools (Step 4):** ask about a mock object, patient info, or medication; confirm each tool fires and logs an event. Ask "where did I last keep my keys?" and confirm `object_history` fires.
- **Rewind (Step 5):** ask the same thing three different ways within 15 minutes, listen for the auto-narration.
- **Reality Check (Step 5):** press the button, then check the database directly — zero new rows in `escalations`.
- **3D (Steps 6–7):** record a real walkthrough video on a phone, run it through Modal, ask "where's my [object]" and watch the 3D camera fly to it.
- **Sightings (Step 6b):** enable the consent toggle at the laptop webcam, put keys in frame, wait a cycle, then ask "where did I last keep my keys?" — the answer should cite the fresh sighting.
- **Distress (Step 8):** webcam on, wave fast, confirm an event logs with a confidence score.
- **Dashboard (Step 9):** open in a second tab while using the app in the first, watch it update live.
- **Alerts (Step 10):** trigger a distress event, confirm the escalation row goes `pending → sent`, not straight to `sent`.
- **iOS app (Step 11):** run in the iOS Simulator; confirm it shows the same live timeline as the web dashboard.
- **Glasses (Step 12):** put them on, ask a real question out loud, see the answer card on the lens.

---

## 8. Setup — Terminal Commands (Run Once, At the Start)

```bash
# Web app
npx create-next-app@latest . --typescript --tailwind --app
npm install @supabase/supabase-js
npm install @google/generative-ai
npm install @react-three/fiber @react-three/drei three          # 3D viewer
npm install @tensorflow/tfjs @tensorflow-models/pose-detection  # distress detection
npm install framer-motion   # smooth UI animations, live "thinking" indicators
npm install nodemailer      # free email alerts

# Modal (3D pipeline + sightings, Python side)
pip install modal
modal setup

# iOS app (once you start Step 11)
# Xcode > File > New > Project > App, SwiftUI, name it "Mira Caregiver"
# Add package: https://github.com/supabase/supabase-swift
```

---

## 9. Demo-Day Tips & Quick Wins

**Tips:**
- Hardcode a backup answer or two — if Gemini or Modal is slow/down live, one pre-recorded known-good Q&A keeps the demo from stalling.
- Keep live API calls minimal during the demo; pre-warm everything (load the 3D scene beforehand, don't regenerate live).
- Judges respond to visible "thinking" — an animated *listening… thinking… answering…* indicator makes the wait feel intentional, not broken.
- **Test on Chrome only.** Web Speech API is unreliable on Safari — don't discover that live.
- Keep the recorded fallback video from the 3D pipeline test ready in case live Modal processing is too slow on stage.

**Quick wins (high impact, low effort):**
- Animated listening/thinking/speaking status indicator.
- Auto-scrolling event timeline on the dashboard.
- Dark-mode UI.
- One staged "confusion loop" demo moment (ask the same thing 3 ways on purpose) — the best 15 seconds; rehearse it.
- The camera fly-to when an object is found — the most visually memorable moment of the whole demo.

**48-hour fast-track:**
- *Day 1 — make it talk and think:* Steps 1–4 (DB check, scaffold, voice loop, tools with mock data). Get the status animation in early.
- *Day 2 — make it feel real:* Step 5 (Rewind + Reality Check — the most original feature, don't cut it), Step 6 partial (a single pre-scanned room is enough; the pipeline doesn't need to run live on stage), Step 9 (dashboard — what makes it look like a product, not a chatbot).
- Skip Steps 8, 11, 12 if truly out of time — present them as "here's what's next", same as the honest-limitations list.

---

## 10. Built vs. Missing Tracker

Fill in as you go — keep it honest; this is what says what's actually demo-ready.

| Piece | Status |
|---|---|
| Voice loop (Step 3) | ✅ done — mic button, Web Speech API, spoken replies |
| Agent tools (Step 4) | ✅ done — 4 tools, every call logged to events |
| Rewind + Reality Check (Step 5) | ✅ done — embeddings loop detection, /api/rewind, zero-escalations test passes |
| Real 3D scan via Modal (Step 6) | not started |
| Snapshot sightings (Step 6b) | not started |
| 3D viewer + fly-to (Step 7) | not started |
| Distress detection (Step 8) | not started |
| Caregiver dashboard (Step 9) | not started |
| Real alerts (Step 10) | not started |
| iOS app (Step 11) | not started |
| Glasses deployment (Step 12) | not started |

---

## 11. Security Checklist — Before You Push to GitHub or Demo

- [x] `.env.local` is listed in `.gitignore` (verified)
- [ ] No API key ever appears in a chat message, screenshot, or committed file
- [ ] If any key was ever pasted somewhere it shouldn't have been, rotate it immediately — don't wait
- [ ] Supabase RLS is on for every table containing patient data
- [ ] `service_role` key is server-side only, never in `NEXT_PUBLIC_` variables

---

## 12. One Rule That Holds the Whole Thing Together

Every single thing that happens — on the glasses, in the app, from Gemini, from a sensor, from a snapshot sighting — writes one plain-English sentence into the same Supabase event log, the moment it happens. Rewind, Reality Check, `object_history`, the dashboard, the iOS app, and the alerts are all just different ways of reading that one list.
