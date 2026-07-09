import { NextRequest, NextResponse } from "next/server";
import { logEvent } from "@/lib/tools";
import { escalate } from "@/lib/alerts";

// Receives derived pose heuristics from the browser — never raw video frames.
export async function POST(req: NextRequest) {
  const { kind, confidence, evidence } = await req.json().catch(() => ({}));
  if (kind !== "fall" && kind !== "shake") {
    return NextResponse.json({ error: "kind must be fall|shake" }, { status: 400 });
  }
  try {
    const summary =
      kind === "fall"
        ? `Mira's camera saw a possible fall (confidence ${confidence}). This is a heuristic and can be wrong — please check in.`
        : `Mira's camera saw sustained shaking movement (confidence ${confidence}). This is a heuristic and can be wrong — please check in.`;
    const eventId = await logEvent(
      "DISTRESS_DETECTED",
      summary,
      { kind, confidence, evidence },
      "RED"
    );
    const escalation = await escalate(eventId, summary);
    return NextResponse.json({ event_id: eventId, escalation });
  } catch (err) {
    console.error("distress handling failed:", err);
    return NextResponse.json({ error: "internal" }, { status: 500 });
  }
}
