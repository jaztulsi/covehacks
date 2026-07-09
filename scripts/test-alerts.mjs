// Proves the escalation contract (BUILD.md Step 10): row is born "pending",
// only marked "sent" after a real delivery result, "failed" otherwise.
// Run with the dev server up:
//   node --env-file=.env.local scripts/test-alerts.mjs
import assert from "node:assert";
import { createClient } from "@supabase/supabase-js";

const db = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL,
  process.env.SUPABASE_SERVICE_ROLE_KEY
);

const res = await fetch("http://localhost:3000/api/distress", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ kind: "shake", confidence: 0.9, evidence: { test: true } }),
});
assert.ok(res.ok, `distress endpoint failed: ${res.status}`);
const { event_id, escalation } = await res.json();
assert.ok(event_id, "distress event was logged");
assert.ok(escalation?.id, "escalation row was created");

const { data: row } = await db
  .from("escalations")
  .select("status, response_payload, channel")
  .eq("id", escalation.id)
  .single();

// Final state must reflect the REAL delivery result — never a fake "sent".
assert.ok(["sent", "failed"].includes(row.status), `unexpected status ${row.status}`);
assert.strictEqual(row.status, escalation.status);
if (row.status === "sent") {
  assert.ok(row.response_payload?.delivery?.messageId, "sent requires a real delivery receipt");
} else {
  assert.ok(row.response_payload?.error, "failed must record the real error");
}

console.log(`PASS: escalation ${escalation.id} → ${row.status}`);
console.log("response_payload:", JSON.stringify(row.response_payload).slice(0, 200));
