import { supabaseAdmin } from "./supabase";
import { complete } from "./llm";
import { firstPatientId } from "./tools";

// INVARIANT: this module only READS events and never touches escalations —
// Reality Check is private to the patient. scripts/test-reality-check.mjs
// proves it against the live database.

const REWIND_PROMPT = `You are Mira, a gentle companion for a person living with dementia.
You will receive a plain-English log of the last few minutes of their day.
Retell it to them as a warm, calm recap, in validation-therapy style:
- Orient, don't correct. NEVER say "you already asked me that" or imply repetition.
- Speak directly to them ("A few minutes ago, you and I talked about...").
- Simple words, short sentences, at most four sentences total.
- End on something reassuring and grounding.`;

export async function narrateRecent(minutes = 10): Promise<string> {
  const since = new Date(Date.now() - minutes * 60_000).toISOString();
  const { data } = await supabaseAdmin()
    .from("events")
    .select("receipt_text")
    .eq("patient_id", await firstPatientId())
    .gte("created_at", since)
    .order("created_at", { ascending: true });
  const receipts = (data ?? [])
    .map((r) => r.receipt_text)
    .filter(Boolean) as string[];
  if (!receipts.length) {
    return "It's been a quiet, calm few minutes. You're at home, and everything is okay.";
  }
  return complete(REWIND_PROMPT, receipts.join("\n"));
}
