"use client";

import { useEffect, useRef, useState } from "react";

// Rolling window of derived keypoints; only heuristics leave the browser —
// never raw video frames.
type Frame = { t: number; hipY: number; wristX: number; noseX: number };

const WINDOW_MS = 2500;
const FALL_DROP = 0.28; // hip drops >28% of frame height...
const FALL_WITHIN_MS = 900; // ...within 0.9s...
const STILL_MS = 1500; // ...then stays still
const STILL_EPS = 0.02;
const SHAKE_REVERSALS = 8; // direction flips in the window
const SHAKE_AMP = 0.015; // per-flip movement, fraction of frame width
const COOLDOWN_MS = 30_000;

export default function DistressMonitor() {
  const [on, setOn] = useState(false);
  const [state, setState] = useState("");
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (!on) return;
    let stop = false;
    let stream: MediaStream | null = null;
    const frames: Frame[] = [];
    let lastAlert = 0;
    let fallCandidate: { t: number; hipY: number } | null = null;

    async function report(kind: "fall" | "shake", confidence: number, evidence: object) {
      if (Date.now() - lastAlert < COOLDOWN_MS) return;
      lastAlert = Date.now();
      setState(`⚠ possible ${kind} reported`);
      await fetch("/api/distress", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, confidence, evidence }),
      }).catch(() => {});
    }

    (async () => {
      setState("loading model…");
      const tf = await import("@tensorflow/tfjs");
      await tf.ready();
      const poseDetection = await import("@tensorflow-models/pose-detection");
      const detector = await poseDetection.createDetector(
        poseDetection.SupportedModels.MoveNet,
        { modelType: poseDetection.movenet.modelType.SINGLEPOSE_LIGHTNING }
      );
      stream = await navigator.mediaDevices.getUserMedia({ video: true });
      const video = videoRef.current!;
      video.srcObject = stream;
      await video.play();
      setState("watching");

      const kp = (pose: { keypoints: { name?: string; x: number; y: number; score?: number }[] }, name: string) =>
        pose.keypoints.find((k) => k.name === name);

      async function tick() {
        if (stop) return;
        const poses = await detector.estimatePoses(video);
        const now = performance.now();
        const pose = poses[0];
        if (pose) {
          const lh = kp(pose, "left_hip");
          const rh = kp(pose, "right_hip");
          const wrist = kp(pose, "right_wrist") ?? kp(pose, "left_wrist");
          const nose = kp(pose, "nose");
          if (lh && rh && (lh.score ?? 0) > 0.3 && (rh.score ?? 0) > 0.3) {
            frames.push({
              t: now,
              hipY: (lh.y + rh.y) / 2 / video.videoHeight,
              wristX: (wrist?.x ?? 0) / video.videoWidth,
              noseX: (nose?.x ?? 0) / video.videoWidth,
            });
            while (frames.length && frames[0].t < now - WINDOW_MS) frames.shift();
            checkFall(now);
            checkShake();
          }
        }
        setTimeout(tick, 100); // ~10 fps is plenty for these heuristics
      }

      function checkFall(now: number) {
        const cur = frames[frames.length - 1];
        // find a recent high point; a fast large drop starts a candidate
        for (const f of frames) {
          if (f.t < now - FALL_WITHIN_MS) continue;
          if (cur.hipY - f.hipY > FALL_DROP) {
            fallCandidate ??= { t: now, hipY: cur.hipY };
            break;
          }
        }
        if (fallCandidate && now - fallCandidate.t >= STILL_MS) {
          const sinceFall = frames.filter((f) => f.t >= fallCandidate!.t);
          const still =
            sinceFall.length > 3 &&
            Math.max(...sinceFall.map((f) => f.hipY)) -
              Math.min(...sinceFall.map((f) => f.hipY)) <
              STILL_EPS;
          if (still) {
            report("fall", 0.7, { drop: FALL_DROP, still_ms: STILL_MS });
          }
          fallCandidate = null;
        }
      }

      function checkShake() {
        // count direction reversals of wrist (or nose) x-motion in the window
        let reversals = 0;
        let prevDelta = 0;
        for (let i = 1; i < frames.length; i++) {
          const d = frames[i].wristX - frames[i - 1].wristX || frames[i].noseX - frames[i - 1].noseX;
          if (Math.abs(d) < SHAKE_AMP) continue;
          if (prevDelta !== 0 && Math.sign(d) !== Math.sign(prevDelta)) reversals++;
          prevDelta = d;
        }
        if (reversals >= SHAKE_REVERSALS) {
          report("shake", Math.min(0.95, 0.5 + reversals * 0.04), { reversals });
          frames.length = 0;
        }
      }

      tick();
    })().catch((err) => {
      console.error(err);
      setState("camera unavailable");
    });

    return () => {
      stop = true;
      stream?.getTracks().forEach((t) => t.stop());
      setState("");
    };
  }, [on]);

  return (
    <div className="flex flex-col items-center gap-2">
      <label className="flex cursor-pointer items-center gap-3 text-sm text-slate-400">
        <input
          type="checkbox"
          checked={on}
          onChange={(e) => setOn(e.target.checked)}
          className="h-5 w-5"
        />
        Watch for falls and shaking (uses camera; only movement summaries are
        sent, never video)
      </label>
      {on && (
        <div className="flex items-center gap-2 rounded-full bg-slate-900 px-4 py-1 text-sm text-rose-400">
          <span className="h-2 w-2 animate-pulse rounded-full bg-rose-500" />
          camera monitoring active — {state}
        </div>
      )}
      <video ref={videoRef} muted playsInline className="hidden" />
    </div>
  );
}
