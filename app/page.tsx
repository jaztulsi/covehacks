"use client";

import { useRef, useState } from "react";
import DistressMonitor from "./distress-monitor";

type Status = "idle" | "listening" | "thinking" | "speaking";

const STATUS_TEXT: Record<Status, string> = {
  idle: "Tap and ask me anything",
  listening: "Listening…",
  thinking: "Thinking…",
  speaking: "Speaking…",
};

export default function Home() {
  const [status, setStatus] = useState<Status>("idle");
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState("");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const recognitionRef = useRef<any>(null);

  function speak(text: string) {
    setStatus("speaking");
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 0.9;
    utterance.onend = () => setStatus("idle");
    utterance.onerror = () => setStatus("idle");
    speechSynthesis.cancel();
    speechSynthesis.speak(utterance);
  }

  async function handleTranscript(text: string) {
    setQuestion(text);
    setStatus("thinking");
    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      const data = await res.json();
      setReply(data.reply);
      speak(data.reply);
    } catch {
      setReply("Something went wrong. Please try again.");
      setStatus("idle");
    }
  }

  async function realityCheck() {
    if (status !== "idle") return;
    setQuestion("");
    setReply("");
    setStatus("thinking");
    try {
      const res = await fetch("/api/rewind", { method: "POST" });
      const data = await res.json();
      setReply(data.reply);
      speak(data.reply);
    } catch {
      setReply("Something went wrong. Please try again.");
      setStatus("idle");
    }
  }

  function startListening() {
    if (status !== "idle") return;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) {
      setReply("Voice input needs Chrome. Please open this page in Chrome.");
      return;
    }
    const recognition = new SR();
    recognitionRef.current = recognition;
    recognition.lang = "en-US";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    recognition.onresult = (e: any) => handleTranscript(e.results[0][0].transcript);
    recognition.onerror = () => setStatus("idle");
    recognition.onend = () => setStatus((s) => (s === "listening" ? "idle" : s));
    setQuestion("");
    setReply("");
    setStatus("listening");
    recognition.start();
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-10 bg-slate-950 px-6 text-center text-slate-100">
      <h1 className="text-3xl font-semibold tracking-wide text-slate-300">Mira</h1>

      <button
        onClick={startListening}
        aria-label="Ask Mira"
        className={`flex h-40 w-40 items-center justify-center rounded-full text-5xl shadow-lg transition-colors ${
          status === "listening"
            ? "animate-pulse bg-rose-600"
            : status === "thinking"
            ? "animate-pulse bg-amber-500"
            : status === "speaking"
            ? "animate-pulse bg-emerald-600"
            : "bg-sky-600 hover:bg-sky-500"
        }`}
      >
        🎤
      </button>

      <p className="text-xl text-slate-400">{STATUS_TEXT[status]}</p>

      <button
        onClick={realityCheck}
        className="rounded-full border border-slate-700 px-6 py-3 text-lg text-slate-300 transition-colors hover:bg-slate-800"
      >
        What just happened?
      </button>

      {question && <p className="max-w-xl text-lg text-slate-500">“{question}”</p>}

      {reply && (
        <p className="max-w-xl text-2xl leading-relaxed" aria-live="polite">
          {reply}
        </p>
      )}

      <DistressMonitor />
    </main>
  );
}
