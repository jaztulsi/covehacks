"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

type EventRow = {
  id: string;
  type: string;
  severity: string;
  receipt_text: string | null;
  created_at: string;
};

// Status colors are reserved for severity (icon + label, never color alone).
const SEVERITY: Record<string, { color: string; label: string }> = {
  GREEN: { color: "#0ca30c", label: "OK" },
  AMBER: { color: "#fab219", label: "Attention" },
  RED: { color: "#d03b3b", label: "Urgent" },
};

const DAY_MS = 86_400_000;

export default function Dashboard() {
  const [events, setEvents] = useState<EventRow[]>([]);
  const [hovered, setHovered] = useState<number | null>(null);
  const listRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const db = supabaseBrowser();
    db.from("events")
      .select("id, type, severity, receipt_text, created_at")
      .order("created_at", { ascending: false })
      .limit(200)
      .then(({ data }) => setEvents((data as EventRow[]) ?? []));
    const channel = db
      .channel("events-feed")
      .on(
        "postgres_changes",
        { event: "INSERT", schema: "public", table: "events" },
        (payload) =>
          setEvents((prev) => [payload.new as EventRow, ...prev].slice(0, 200))
      )
      .subscribe();
    return () => {
      db.removeChannel(channel);
    };
  }, []);

  useEffect(() => {
    listRef.current?.scrollTo({ top: 0, behavior: "smooth" });
  }, [events]);

  // Confusion loops per day, last 7 days (today rightmost).
  const days = useMemo(() => {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return Array.from({ length: 7 }, (_, i) => {
      const start = today.getTime() - (6 - i) * DAY_MS;
      const count = events.filter((e) => {
        if (e.type !== "CONFUSION_LOOP_DETECTED") return false;
        const t = new Date(e.created_at).getTime();
        return t >= start && t < start + DAY_MS;
      }).length;
      return {
        label: new Date(start).toLocaleDateString(undefined, {
          weekday: "short",
        }),
        count,
      };
    });
  }, [events]);

  const max = Math.max(1, ...days.map((d) => d.count));
  const W = 420,
    H = 160,
    PAD = 24,
    barW = 28;
  const slot = (W - PAD * 2) / 7;

  return (
    <main className="min-h-screen bg-slate-950 px-6 py-10 text-slate-100">
      <div className="mx-auto flex max-w-5xl flex-col gap-8 lg:flex-row">
        <section className="lg:w-2/5">
          <h1 className="text-2xl font-semibold">Mira — Caregiver Dashboard</h1>
          <h2 className="mt-8 text-lg text-slate-300">
            Confusion loops per day (last 7 days)
          </h2>
          <svg
            viewBox={`0 0 ${W} ${H + 30}`}
            className="mt-4 w-full max-w-md"
            role="img"
            aria-label="Bar chart of confusion loops detected per day over the last 7 days"
          >
            <line
              x1={PAD}
              y1={H}
              x2={W - PAD}
              y2={H}
              stroke="#334155"
              strokeWidth="1"
            />
            {days.map((d, i) => {
              const h = d.count === 0 ? 0 : Math.max(6, (d.count / max) * (H - 30));
              const x = PAD + i * slot + (slot - barW) / 2;
              const y = H - h;
              const r = Math.min(4, h);
              return (
                <g
                  key={i}
                  onMouseEnter={() => setHovered(i)}
                  onMouseLeave={() => setHovered(null)}
                >
                  {/* hover target bigger than the mark */}
                  <rect x={PAD + i * slot} y={0} width={slot} height={H} fill="transparent" />
                  {h > 0 && (
                    // rounded top data-end, square baseline
                    <path
                      d={`M${x},${H} v${-(h - r)} q0,${-r} ${r},${-r} h${barW - 2 * r} q${r},0 ${r},${r} v${h - r} z`}
                      fill="#3987e5"
                    />
                  )}
                  {d.count > 0 && (
                    <text
                      x={x + barW / 2}
                      y={y - 6}
                      textAnchor="middle"
                      fill="#c3c2b7"
                      fontSize="12"
                    >
                      {d.count}
                    </text>
                  )}
                  <text
                    x={PAD + i * slot + slot / 2}
                    y={H + 18}
                    textAnchor="middle"
                    fill={hovered === i ? "#ffffff" : "#64748b"}
                    fontSize="12"
                  >
                    {d.label}
                  </text>
                </g>
              );
            })}
          </svg>
          <p className="mt-2 max-w-md text-sm text-slate-500">
            A rising trend is worth mentioning to a doctor. This is a helpful
            hint, not a clinical score.
          </p>
        </section>

        <section className="min-w-0 flex-1">
          <h2 className="text-lg text-slate-300">Live timeline</h2>
          <ol
            ref={listRef}
            className="mt-4 flex max-h-[75vh] flex-col gap-3 overflow-y-auto pr-2"
          >
            {events.map((e) => {
              const sev = SEVERITY[e.severity] ?? SEVERITY.GREEN;
              return (
                <li
                  key={e.id}
                  className="rounded-lg border border-slate-800 bg-slate-900 p-3"
                >
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <span
                      className="inline-block h-2 w-2 rounded-full"
                      style={{ background: sev.color }}
                    />
                    <span>{sev.label}</span>
                    <span>·</span>
                    <span>{e.type.replaceAll("_", " ").toLowerCase()}</span>
                    <span className="ml-auto">
                      {new Date(e.created_at).toLocaleTimeString()}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-slate-200">
                    {e.receipt_text}
                  </p>
                </li>
              );
            })}
            {!events.length && (
              <li className="text-slate-500">No events yet.</li>
            )}
          </ol>
        </section>
      </div>
    </main>
  );
}
