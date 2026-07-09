// Proves Reality Check writes ZERO escalation rows (BUILD.md Step 5).
// Run with the dev server up:
//   node --env-file=.env.local scripts/test-reality-check.mjs
import assert from "node:assert";
import { createClient } from "@supabase/supabase-js";

const db = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL,
  process.env.SUPABASE_SERVICE_ROLE_KEY
);
const countEscalations = async () =>
  (await db.from("escalations").select("*", { count: "exact", head: true }))
    .count;

const before = await countEscalations();
const res = await fetch("http://localhost:3000/api/rewind", { method: "POST" });
const { reply } = await res.json();
assert.ok(res.ok && reply, "rewind endpoint returned a narration");

const after = await countEscalations();
assert.strictEqual(after, before, "reality check must write 0 escalation rows");

const { data: ev } = await db
  .from("events")
  .select("type")
  .order("created_at", { ascending: false })
  .limit(1)
  .single();
assert.strictEqual(ev.type, "REALITY_CHECK_REQUESTED");

console.log("PASS: narrated, logged REALITY_CHECK_REQUESTED, 0 escalation rows");
console.log("Narration:", reply);
