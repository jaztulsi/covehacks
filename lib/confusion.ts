import { supabaseAdmin } from "./supabase";
import { firstPatientId } from "./tools";

// A question that semantically matches 2+ earlier questions in the window
// makes 3 similar questions total -> confusion loop.
const WINDOW_MINUTES = 15;
const LOOP_COUNT = 3;
// ponytail: threshold eyeballed on gemini-embedding-001 — paraphrases score
// 0.79-0.88, unrelated questions ~0.60; tune if real phrasing false-positives.
const SIMILARITY = 0.75;

export async function embed(text: string): Promise<number[]> {
  const { GoogleGenerativeAI } = await import("@google/generative-ai");
  const model = new GoogleGenerativeAI(
    process.env.GEMINI_API_KEY!
  ).getGenerativeModel({ model: "gemini-embedding-001" });
  return (await model.embedContent(text)).embedding.values;
}

function cosine(a: number[], b: number[]): number {
  let dot = 0,
    na = 0,
    nb = 0;
  for (let i = 0; i < a.length; i++) {
    dot += a[i] * b[i];
    na += a[i] * a[i];
    nb += b[i] * b[i];
  }
  return dot / (Math.sqrt(na) * Math.sqrt(nb) || 1);
}

// ponytail: embeddings live in events.payload jsonb and get compared in JS;
// move to pgvector when the window holds more than a handful of questions.
export async function checkConfusion(
  text: string
): Promise<{ embedding: number[]; confused: boolean }> {
  const embedding = await embed(text);
  const since = new Date(Date.now() - WINDOW_MINUTES * 60_000).toISOString();
  const { data } = await supabaseAdmin()
    .from("events")
    .select("payload")
    .eq("patient_id", await firstPatientId())
    .eq("type", "CONVERSATION")
    .gte("created_at", since);
  const matches = (data ?? []).filter((row) => {
    const prev = (row.payload as { embedding?: number[] })?.embedding;
    return Array.isArray(prev) && cosine(embedding, prev) >= SIMILARITY;
  }).length;
  return { embedding, confused: matches + 1 >= LOOP_COUNT };
}
