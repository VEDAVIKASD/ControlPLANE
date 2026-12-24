"use client";

import { createRef, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { Gauge, GitBranch, ShieldAlert, Zap } from "lucide-react";

import { cn } from "@/lib/utils";
import { subscribeSection, viewport } from "@/lib/viewport-store";

export interface Hotspot {
  id: string;
  index: string;
  title: string;
  headline: string;
  body: string;
  metric: string;
  metricSource: string;
  position: [number, number, number];
  accent: string;
  icon: typeof Gauge;
}

/**
 * Spatial markers pinned to the geometry. Copy is drawn from what the gateway
 * actually implements (see gateway/routes/chat.py and policy/tool_gate.py) —
 * these are labels on real subsystems, not feature-marketing.
 */
export const HOTSPOTS: Hotspot[] = [
  {
    id: "scrutiny",
    index: "01",
    title: "Adaptive Scrutiny",
    headline: "Tier 0 gate → Tier 1 deep verification",
    body: "A cheap heuristic gate scores every response first. Only what clears the tenant's tier1_trigger pays for claim extraction, corpus verification and the full risk vector.",
    metric: "Historical benchmark · 1.71 ms p50 at the gate · 69.5% escalated to Tier 1",
    metricSource: "bench/results/benchmark_results.json",
    position: [1.55, 1.35, 0.5],
    accent: "#00f0ff",
    icon: Gauge,
  },
  {
    id: "taint",
    index: "02",
    title: "Multi-Turn Taint Engine",
    headline: "Provenance that survives the turn boundary",
    body: "A claim ControlPlane cannot confirm is marked tainted. When a later turn calls issue_refund(amount=48000) with a value tracing back to it, the gate blocks the call before the application ever sees it.",
    metric: "Taint resolved against the audit ledger itself — no second datastore",
    metricSource: "ledger/taint.py · policy/tool_gate.py",
    position: [-0.35, -1.5, 1.2],
    accent: "#8b5cf6",
    icon: GitBranch,
  },
  {
    id: "injection",
    index: "03",
    title: "Prompt Injection Shield",
    headline: "Untrusted tool output, sanitised pre-flight",
    body: 'Only role="tool" and role="function" messages are scanned — the convention for retrieved content. The matched span alone is replaced; the model never receives the injected instruction, and the legitimate document survives.',
    metric: "Surgical span replacement, never whole-document rejection",
    metricSource: "detectors/injection.py · Scene 4",
    position: [0.35, 1.95, -0.7],
    accent: "#f59e0b",
    icon: ShieldAlert,
  },
  {
    id: "breaker",
    index: "04",
    title: "Cost Circuit Breaker",
    headline: "Trips before the provider call, not after",
    body: "A per-tenant sliding window over request count and token volume. When it trips the upstream call never happens — 429 returned, zero cost incurred, and the trip itself audited with its reason.",
    metric: "Verified: 31 rapid requests, provider called exactly 30 times",
    metricSource: "tests/integration/test_gateway_scenes_5_7.py",
    position: [1.75, -1.35, -0.5],
    accent: "#10b981",
    icon: Zap,
  },
];

/** Matches the w-[19rem] on the callout panel below. */
const CALLOUT_WIDTH = 304;

// Scene owns these refs. Only the DOM renderer mounts and removes the labels.
export function createLabelRefs() {
  return HOTSPOTS.map(() => createRef<HTMLDivElement>());
}

type LabelRefs = ReturnType<typeof createLabelRefs>;

function Marker({ hotspot, label }: { hotspot: Hotspot; label: LabelRefs[number] }) {
  const ring = useRef<THREE.Mesh>(null);
  const point = useMemo(() => new THREE.Vector3(), []);

  useFrame(({ camera, size }) => {
    const mesh = ring.current;
    const el = label.current;
    if (!mesh || !el) return;
    const t = performance.now() / 1000;
    const pulse = viewport.reducedMotion ? 1 : 1 + Math.sin(t * 2.2) * 0.16;
    mesh.scale.setScalar(pulse * (el.dataset.active === "true" ? 1.35 : 1));

    // Match the previous screen-space offset, depth ordering and edge clamp.
    camera.updateMatrixWorld();
    mesh.getWorldPosition(point).applyMatrix4(camera.matrixWorldInverse);
    el.hidden = point.z >= 0;
    if (el.hidden) return;
    const depth = (point.length() - camera.near) / (camera.far - camera.near);
    el.style.zIndex = String(Math.round(40 - 20 * depth));
    point.applyMatrix4(camera.projectionMatrix);
    const x = (point.x + 1) * size.width / 2 + 14;
    const y = (1 - point.y) * size.height / 2 - 12;
    const left = Math.max(12, Math.min(x, size.width - CALLOUT_WIDTH - 24));
    el.style.transform = `translate3d(${left}px,${y}px,0)`;
  });

  return (
    <group position={hotspot.position}>
      <mesh ref={ring}>
        <ringGeometry args={[0.075, 0.1, 32]} />
        <meshBasicMaterial
          color={hotspot.accent}
          transparent
          opacity={0.9}
          side={THREE.DoubleSide}
          toneMapped={false}
        />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.035, 12, 12]} />
        <meshBasicMaterial color={hotspot.accent} toneMapped={false} />
      </mesh>
    </group>
  );
}

export function Hotspots({ labels }: { labels: LabelRefs }) {
  return (
    <group>
      {HOTSPOTS.map((hotspot, i) => (
        <Marker key={hotspot.id} hotspot={hotspot} label={labels[i]} />
      ))}
    </group>
  );
}

function Label({ hotspot, label, visible }: {
  hotspot: Hotspot;
  label: LabelRefs[number];
  visible: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [hovered, setHovered] = useState(false);
  const expanded = visible && (open || hovered);
  const Icon = hotspot.icon;

  return (
    <div
      ref={label}
      className="pointer-events-none absolute left-0 top-0"
      data-active={open || hovered}
      inert={!visible}
      hidden
    >
      <div
        className={cn(
          "hidden select-none transition-opacity duration-500 lg:block",
          visible ? "opacity-100" : "opacity-0",
          // A collapsed panel's transparent margin must not intercept nearby markers.
          expanded ? "pointer-events-auto" : "pointer-events-none"
        )}
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
      >
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={expanded}
          className={cn(
            "flex items-center gap-2 rounded-full border px-3 py-1.5",
            visible && "pointer-events-auto",
            "bg-[rgba(8,11,19,0.82)] backdrop-blur-[16px] transition-all duration-300",
            "font-mono text-[10px] uppercase tracking-[0.18em] text-white/80",
            "hover:text-white"
          )}
          style={{
            borderColor: `${hotspot.accent}55`,
            boxShadow: expanded ? `0 0 26px -6px ${hotspot.accent}` : "none",
          }}
        >
          <Icon size={12} style={{ color: hotspot.accent }} aria-hidden />
          <span style={{ color: hotspot.accent }}>{hotspot.index}</span>
          <span className="whitespace-nowrap">{hotspot.title}</span>
        </button>

        <div
          className={cn(
            "mt-2 w-[19rem] origin-top-left overflow-hidden rounded-xl border",
            "bg-[rgba(15,23,42,0.72)] backdrop-blur-[16px]",
            "transition-all duration-300 ease-out",
            expanded
              ? "max-h-[22rem] translate-y-0 opacity-100"
              : "pointer-events-none max-h-0 -translate-y-1 opacity-0"
          )}
          style={{ borderColor: `${hotspot.accent}33` }}
        >
          <div className="p-4">
            <p
              className="font-mono text-[10px] uppercase tracking-[0.2em]"
              style={{ color: hotspot.accent }}
            >
              {hotspot.headline}
            </p>
            <p className="mt-2.5 text-[13px] leading-relaxed text-white/70">{hotspot.body}</p>
            <div
              className="mt-3 border-t pt-3"
              style={{ borderColor: `${hotspot.accent}22` }}
            >
              <p className="font-mono text-[11px] text-white/85">{hotspot.metric}</p>
              <p className="mt-1 font-mono text-[10px] text-white/35">{hotspot.metricSource}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

const currentSection = () => viewport.section;

export function HotspotLabels({ labels }: { labels: LabelRefs }) {
  // Subscribe on the DOM side so scroll changes never remount the meshes.
  const section = useSyncExternalStore(subscribeSection, currentSection);
  return HOTSPOTS.map((hotspot, i) => (
    <Label key={hotspot.id} hotspot={hotspot} label={labels[i]} visible={section === 0} />
  ));
}
