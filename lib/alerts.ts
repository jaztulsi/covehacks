import { supabaseAdmin } from "./supabase";
import { firstPatientId } from "./tools";

// Escalation contract (BUILD.md Step 10): write the row as "pending", do the
// real send, then mark "sent" or "failed" from the actual result. A row is
// NEVER born "sent". scripts/test-alerts.mjs proves it.
export async function escalate(
  eventId: string | null,
  summary: string
): Promise<{ id: string; status: "sent" | "failed" }> {
  const db = supabaseAdmin();
  const { data: row, error } = await db
    .from("escalations")
    .insert({
      patient_id: await firstPatientId(),
      event_id: eventId,
      channel: "email",
      target: process.env.ALERT_EMAIL ?? null,
      status: "pending",
    })
    .select("id")
    .single();
  if (error || !row) throw new Error(`escalation insert failed: ${error?.message}`);

  let status: "sent" | "failed";
  let response: Record<string, unknown>;
  try {
    response = { delivery: await sendEmail(summary) };
    status = "sent";
  } catch (err) {
    response = { error: String(err) };
    status = "failed";
  }
  await db
    .from("escalations")
    .update({ status, response_payload: response, updated_at: new Date().toISOString() })
    .eq("id", row.id);
  return { id: row.id, status };
}

async function sendEmail(summary: string): Promise<unknown> {
  const user = process.env.GMAIL_USER;
  const pass = process.env.GMAIL_APP_PASSWORD;
  const to = process.env.ALERT_EMAIL;
  if (!user || !pass || !to) {
    throw new Error(
      "email not configured: set GMAIL_USER, GMAIL_APP_PASSWORD, ALERT_EMAIL in .env.local"
    );
  }
  const { default: nodemailer } = await import("nodemailer");
  const transport = nodemailer.createTransport({
    service: "gmail",
    auth: { user, pass },
  });
  const info = await transport.sendMail({
    from: `"Mira" <${user}>`,
    to,
    subject: "Mira alert — please check in",
    text: summary,
  });
  return { messageId: info.messageId, accepted: info.accepted };
}
