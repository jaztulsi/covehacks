import { supabaseAdmin } from "./supabase";

// Provider-neutral tool declarations (plain JSON schema).
// lib/llm.ts maps these to OpenAI or Gemini function-calling formats.
export const toolDeclarations = [
  {
    name: "spatial_navigation",
    description:
      "Find where an object currently is in the patient's home (from the 3D room map).",
    parameters: {
      type: "object",
      properties: {
        object_name: {
          type: "string",
          description: "The object to find, e.g. 'pills', 'keys'",
        },
      },
      required: ["object_name"],
    },
  },
  {
    name: "object_history",
    description:
      "Find where an object was LAST SEEN, from past camera sightings. Use for questions like 'where did I last keep my keys?'",
    parameters: {
      type: "object",
      properties: {
        object_name: {
          type: "string",
          description: "The object to look up sightings for",
        },
      },
      required: ["object_name"],
    },
  },
  {
    name: "patient_info",
    description:
      "Look up the patient's own record: name, medications, schedule, conditions, doctor.",
    parameters: {
      type: "object",
      properties: {
        query: {
          type: "string",
          description: "What the patient wants to know about their record",
        },
      },
      required: ["query"],
    },
  },
  {
    name: "medication_lookup",
    description:
      "General medication safety question, e.g. 'is it safe to take these together?'",
    parameters: {
      type: "object",
      properties: {
        query: { type: "string", description: "The medication question" },
      },
      required: ["query"],
    },
  },
];

// ponytail: single-patient hackathon; add real selection when multi-patient matters.
let patientId: string | null = null;
export async function firstPatientId(): Promise<string> {
  if (patientId) return patientId;
  const { data, error } = await supabaseAdmin()
    .from("patients")
    .select("id")
    .order("created_at")
    .limit(1)
    .single();
  if (error || !data) throw new Error(`No patient found: ${error?.message}`);
  patientId = data.id;
  return patientId!;
}

export async function logEvent(
  type: string,
  receipt_text: string,
  payload: Record<string, unknown> = {},
  severity = "GREEN"
): Promise<string | null> {
  const pid = await firstPatientId();
  const { data, error } = await supabaseAdmin()
    .from("events")
    .insert({
      patient_id: pid,
      type,
      severity,
      receipt_text,
      payload,
      source: "web_agent",
    })
    .select("id")
    .single();
  if (error) console.error("event log failed:", error.message);
  return data?.id ?? null;
}

type ToolResult = Record<string, unknown>;

export async function executeTool(
  name: string,
  args: Record<string, string>
): Promise<ToolResult> {
  const pid = await firstPatientId();
  const db = supabaseAdmin();

  switch (name) {
    case "spatial_navigation": {
      const { data } = await db
        .from("object_state")
        .select("object_name, location, confidence, updated_at")
        .eq("patient_id", pid)
        .ilike("object_name", `%${args.object_name}%`)
        .limit(1)
        .maybeSingle();
      const result: ToolResult = data
        ? { found: true, ...data }
        : { found: false, note: "Object not in the room map." };
      await logEvent(
        "TOOL_CALL",
        data
          ? `Mira looked for the ${data.object_name} and found it ${
              (data.location as { text?: string })?.text ?? "in the room map"
            }.`
          : `Mira looked for "${args.object_name}" but it isn't in the room map.`,
        { tool: name, args, result }
      );
      return result;
    }

    case "object_history": {
      const { data: sightings } = await db
        .from("events")
        .select("receipt_text, created_at")
        .eq("patient_id", pid)
        .eq("type", "OBJECT_SIGHTING")
        .ilike("receipt_text", `%${args.object_name}%`)
        .order("created_at", { ascending: false })
        .limit(3);
      const { data: state } = await db
        .from("object_state")
        .select("object_name, location, updated_at")
        .eq("patient_id", pid)
        .ilike("object_name", `%${args.object_name}%`)
        .limit(1)
        .maybeSingle();
      const result: ToolResult = {
        found: !!(sightings?.length || state),
        recent_sightings: sightings ?? [],
        last_known_state: state,
      };
      await logEvent(
        "TOOL_CALL",
        sightings?.length
          ? `Mira checked past sightings of the ${args.object_name}: ${sightings[0].receipt_text}`
          : `Mira checked past sightings of "${args.object_name}" but found none.`,
        { tool: name, args, result }
      );
      return result;
    }

    case "patient_info": {
      const { data: patient } = await db
        .from("patients")
        .select("display_name, room_number")
        .eq("id", pid)
        .single();
      const { data: card } = await db
        .from("patient_cards")
        .select("card_json")
        .eq("patient_id", pid)
        .order("updated_at", { ascending: false })
        .limit(1)
        .maybeSingle();
      const result: ToolResult = {
        patient,
        record: card?.card_json ?? null,
      };
      await logEvent(
        "TOOL_CALL",
        `Mira looked up ${patient?.display_name ?? "the patient"}'s record to answer: "${args.query}".`,
        { tool: name, args }
      );
      return result;
    }

    case "medication_lookup": {
      const result: ToolResult = {
        instruction:
          "Answer from general medical knowledge in simple, calm language. " +
          "You MUST include: 'This is not verified against a live medical database — " +
          "please check with your pharmacist or doctor.'",
      };
      await logEvent(
        "TOOL_CALL",
        `Mira answered a medication question from general knowledge (with disclaimer): "${args.query}".`,
        { tool: name, args }
      );
      return result;
    }

    default:
      return { error: `Unknown tool: ${name}` };
  }
}
