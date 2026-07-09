import { NextRequest, NextResponse } from "next/server";
import { ask } from "@/lib/llm";
import { logEvent } from "@/lib/tools";
import { checkConfusion } from "@/lib/confusion";
import { narrateRecent } from "@/lib/rewind";

export async function POST(req: NextRequest) {
  const { text } = await req.json();
  if (!text || typeof text !== "string") {
    return NextResponse.json({ error: "text is required" }, { status: 400 });
  }
  try {
    // Embedding failure must never block answering.
    const { embedding, confused } = await checkConfusion(text).catch((err) => {
      console.error("confusion check failed:", err);
      return { embedding: null, confused: false };
    });

    if (confused) {
      const reply = await narrateRecent();
      await logEvent(
        "CONFUSION_LOOP_DETECTED",
        `Mira noticed the same question coming up again ("${text}") and offered a gentle rewind instead of repeating the answer.`,
        { question: text, reply },
        "AMBER"
      );
      return NextResponse.json({ reply, rewind: true });
    }

    const reply = await ask(text);
    await logEvent(
      "CONVERSATION",
      `Patient asked: "${text}" — Mira replied: "${reply}"`,
      { question: text, reply, embedding }
    );
    return NextResponse.json({ reply });
  } catch (err) {
    console.error("ask failed:", err);
    return NextResponse.json(
      { reply: "I'm sorry, I couldn't hear that properly. Please try again." },
      { status: 500 }
    );
  }
}
