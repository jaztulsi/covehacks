import { toolDeclarations, executeTool } from "./tools";

const SYSTEM_PROMPT = `You are Mira, a gentle voice assistant for a person living with dementia.
Rules:
- Short, warm, simple sentences. One idea at a time. No jargon.
- Orient, don't correct. Never say "you already asked me that."
- Use your tools to answer about objects, medications, and the patient's own record.
- When a tool returns a location, say it plainly: "Your pills are on the kitchen counter."
- If you don't know, say so kindly and suggest asking a family member.
- Answers are spoken aloud: keep them under three sentences.`;

// ponytail: two providers only; add a third case when one exists.
const MAX_TOOL_ROUNDS = 4;

export async function ask(userText: string): Promise<string> {
  const provider =
    process.env.LLM_PROVIDER ??
    (process.env.GEMINI_API_KEY ? "gemini" : "openai");
  return provider === "openai" ? askOpenAI(userText) : askGemini(userText);
}

// One-shot completion, no tools — used by the Rewind narrator.
export async function complete(system: string, user: string): Promise<string> {
  const provider =
    process.env.LLM_PROVIDER ??
    (process.env.GEMINI_API_KEY ? "gemini" : "openai");
  if (provider === "openai") {
    const { default: OpenAI } = await import("openai");
    const openai = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });
    const completion = await openai.chat.completions.create({
      model: process.env.OPENAI_MODEL ?? "gpt-4o-mini",
      messages: [
        { role: "system", content: system },
        { role: "user", content: user },
      ],
    });
    return completion.choices[0].message.content ?? "";
  }
  const { GoogleGenerativeAI } = await import("@google/generative-ai");
  const model = new GoogleGenerativeAI(
    process.env.GEMINI_API_KEY!
  ).getGenerativeModel({
    model: process.env.GEMINI_MODEL ?? "gemini-flash-latest",
    systemInstruction: system,
  });
  return (await model.generateContent(user)).response.text();
}

async function askGemini(userText: string): Promise<string> {
  const { GoogleGenerativeAI } = await import("@google/generative-ai");
  const genAI = new GoogleGenerativeAI(process.env.GEMINI_API_KEY!);
  const model = genAI.getGenerativeModel({
    model: process.env.GEMINI_MODEL ?? "gemini-flash-latest",
    systemInstruction: SYSTEM_PROMPT,
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    tools: [{ functionDeclarations: toolDeclarations as any }],
  });
  const chat = model.startChat();
  let response = (await chat.sendMessage(userText)).response;

  for (let round = 0; round < MAX_TOOL_ROUNDS; round++) {
    const calls = response.functionCalls();
    if (!calls?.length) break;
    const parts = [];
    for (const call of calls) {
      const result = await executeTool(
        call.name,
        call.args as Record<string, string>
      );
      parts.push({
        functionResponse: { name: call.name, response: result },
      });
    }
    response = (await chat.sendMessage(parts)).response;
  }
  return response.text();
}

async function askOpenAI(userText: string): Promise<string> {
  const { default: OpenAI } = await import("openai");
  const openai = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });
  const model = process.env.OPENAI_MODEL ?? "gpt-4o-mini";
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const messages: any[] = [
    { role: "system", content: SYSTEM_PROMPT },
    { role: "user", content: userText },
  ];
  const tools = toolDeclarations.map((t) => ({
    type: "function" as const,
    function: t,
  }));

  for (let round = 0; round < MAX_TOOL_ROUNDS; round++) {
    const completion = await openai.chat.completions.create({
      model,
      messages,
      tools,
    });
    const msg = completion.choices[0].message;
    if (!msg.tool_calls?.length) return msg.content ?? "";
    messages.push(msg);
    for (const call of msg.tool_calls) {
      if (call.type !== "function") continue;
      const result = await executeTool(
        call.function.name,
        JSON.parse(call.function.arguments || "{}")
      );
      messages.push({
        role: "tool",
        tool_call_id: call.id,
        content: JSON.stringify(result),
      });
    }
  }
  return "I'm sorry, I had trouble answering that. Could you ask me again?";
}
