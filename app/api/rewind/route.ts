import { NextResponse } from "next/server";
import { narrateRecent } from "@/lib/rewind";
import { logEvent } from "@/lib/tools";

// Patient-pressed Reality Check. Logs REALITY_CHECK_REQUESTED and nothing
// else — zero escalation rows, no caregiver alert (see lib/rewind.ts).
export async function POST() {
  try {
    const reply = await narrateRecent();
    await logEvent(
      "REALITY_CHECK_REQUESTED",
      "Patient asked for a reality check; Mira gently recapped the last few minutes."
    );
    return NextResponse.json({ reply });
  } catch (err) {
    console.error("rewind failed:", err);
    return NextResponse.json(
      { reply: "I'm sorry, I couldn't do that just now. Please try again." },
      { status: 500 }
    );
  }
}
