"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Html } from "@react-three/drei";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";
import * as THREE from "three";
import { supabaseBrowser } from "@/lib/supabase";

type Obj = {
  object_name: string;
  location: { x: number; y: number; z: number; text?: string } | null;
};

// ponytail: procedurally generated stand-in cloud; Step 6's Modal pipeline
// replaces this with the real scan (same object_state table, nothing else
// changes).
function makeCloud(): Float32Array {
  const pts: number[] = [];
  const rnd = (a: number, b: number) => a + Math.random() * (b - a);
  for (let i = 0; i < 3000; i++) pts.push(rnd(-1.5, 4.5), rnd(0, 0.03), rnd(-2.5, 3)); // floor
  for (let i = 0; i < 1200; i++) pts.push(rnd(-1.5, 4.5), rnd(0, 2.4), 3 + rnd(-0.03, 0.03)); // back wall
  for (let i = 0; i < 1200; i++) pts.push(-1.5 + rnd(-0.03, 0.03), rnd(0, 2.4), rnd(-2.5, 3)); // side wall
  const blob = (cx: number, cy: number, cz: number, sx: number, sy: number, sz: number, n: number) => {
    for (let i = 0; i < n; i++)
      pts.push(cx + rnd(-sx, sx), Math.max(0, cy + rnd(-sy, sy)), cz + rnd(-sz, sz));
  };
  blob(1.2, 0.45, 2.3, 0.9, 0.45, 0.35, 800); // kitchen counter
  blob(2.1, 0.25, -0.9, 0.7, 0.25, 0.5, 700); // sofa
  blob(-0.4, 0.4, 0.3, 0.25, 0.4, 0.25, 300); // hall table
  return new Float32Array(pts);
}

function Cloud() {
  const positions = useMemo(makeCloud, []);
  return (
    <points>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial size={0.02} color="#64748b" sizeAttenuation />
    </points>
  );
}

function Rig({ target, controls }: { target: THREE.Vector3 | null; controls: React.RefObject<OrbitControlsImpl | null> }) {
  useFrame(({ camera }) => {
    if (!target || !controls.current) return;
    const eye = target.clone().add(new THREE.Vector3(1.4, 1.1, 1.4));
    camera.position.lerp(eye, 0.06);
    controls.current.target.lerp(target, 0.08);
    controls.current.update();
  });
  return null;
}

export default function Room() {
  const [objects, setObjects] = useState<Obj[]>([]);
  const [focus, setFocus] = useState<string | null>(null);
  const [target, setTarget] = useState<THREE.Vector3 | null>(null);
  const controls = useRef<OrbitControlsImpl>(null);

  function flyTo(name: string, loc: Obj["location"]) {
    if (!loc) return;
    setFocus(name);
    setTarget(new THREE.Vector3(loc.x, loc.y, loc.z));
  }

  useEffect(() => {
    const db = supabaseBrowser();
    db.from("object_state")
      .select("object_name, location")
      .then(({ data }) => setObjects((data as Obj[]) ?? []));
    // voice asks "where are my pills" in another tab -> camera flies here
    const channel = db
      .channel("room-nav")
      .on(
        "postgres_changes",
        { event: "INSERT", schema: "public", table: "events" },
        (payload) => {
          const p = payload.new as {
            type: string;
            payload?: { tool?: string; result?: { found?: boolean; object_name?: string; location?: Obj["location"] } };
          };
          const r = p.payload?.result;
          if (p.type === "TOOL_CALL" && p.payload?.tool === "spatial_navigation" && r?.found && r.location) {
            flyTo(r.object_name ?? "", r.location);
          }
        }
      )
      .subscribe();
    return () => {
      db.removeChannel(channel);
    };
  }, []);

  return (
    <main className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="w-56 shrink-0 space-y-2 p-6">
        <h1 className="text-xl font-semibold">The Room</h1>
        <p className="pb-2 text-sm text-slate-500">
          Ask Mira where something is — or tap it — and the camera flies there.
        </p>
        {objects.map((o) => (
          <button
            key={o.object_name}
            onClick={() => flyTo(o.object_name, o.location)}
            className={`block w-full rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
              focus === o.object_name
                ? "border-amber-500 text-amber-400"
                : "border-slate-800 text-slate-300 hover:bg-slate-900"
            }`}
          >
            {o.object_name}
          </button>
        ))}
      </aside>
      <div className="min-w-0 flex-1">
        <Canvas camera={{ position: [4, 3, 5], fov: 55 }}>
          <color attach="background" args={["#020617"]} />
          <ambientLight intensity={0.8} />
          <Cloud />
          {objects.map(
            (o) =>
              o.location && (
                <group key={o.object_name} position={[o.location.x, o.location.y, o.location.z]}>
                  <mesh onClick={() => flyTo(o.object_name, o.location)}>
                    <sphereGeometry args={[0.06, 16, 16]} />
                    <meshStandardMaterial
                      color={focus === o.object_name ? "#c98500" : "#3987e5"}
                      emissive={focus === o.object_name ? "#c98500" : "#1c5cab"}
                      emissiveIntensity={0.6}
                    />
                  </mesh>
                  {focus === o.object_name && (
                    <Html distanceFactor={6} position={[0, 0.15, 0]}>
                      <div className="whitespace-nowrap rounded bg-slate-900/90 px-2 py-1 text-xs text-amber-300">
                        {o.object_name} — {o.location.text}
                      </div>
                    </Html>
                  )}
                </group>
              )
          )}
          <Rig target={target} controls={controls} />
          <OrbitControls ref={controls} makeDefault />
        </Canvas>
      </div>
    </main>
  );
}
