import type { Report } from "@/components/Governance";
import { useLoad } from "./client";
import { useSpace } from "./ui";
export type Activity = {
  request_id: string;
  decision: string;
  policy: string;
  created_at: string;
  latency: number | null;
  provider: string | null;
  model: string | null;
  inference: number | null;
  dispatches?: number | null;
  generation?: number | null;
  attempts: number | null;
  provider_ms: number | null;
  evaluator: number | null;
  calls: number | null;
  governance_ms: number | null;
  judge_ms: number | null;
  risks: string[];
  review: boolean | null;
  input_only: boolean;
};
export type RecordList = { limited: boolean; rows: Activity[] };
export type Assessment = Report & {
  configuration?: { mode: string; revision: number; engine: string };
  stages?: { name: string; state: string; ms: number | null }[];
  generation?: {
    adapter_invocations: number;
    dispatches: number;
    responses: number;
    failed_dispatches: number;
    max_output_tokens?: number;
  };
  evaluator_dispatches?: number;
  failed_evaluator_dispatches?: number;
  policy_version?: string;
  routing?: { mode: string };
  rationale?: string[];
};
export type Detail = {
  request: {
    ledger_hash: string;
    request_id: string;
    tenant_id: string;
    policy: string;
    decision: string;
    created_at: string;
    action?: {
      error_code?: string;
      provider?: string;
      model_used?: string;
      governance?: Assessment;
      usage?: { total_tokens?: number };
      provider_ms?: number;
      rerouted?: boolean;
    };
  };
  claims: { claim_id: string; verdict: string; remediation: string }[];
  reviews: { agree: boolean; created_at: string; reviewed_claim_id?: string }[];
};
export type Settings = {
  policy: string;
  policies: { name: string; id: string }[];
  credential_configured: boolean;
  shared_inference: boolean;
};
export type Config = {
  model: string;
  mode: string;
  revision: number;
  sources: number;
  permissions: Record<string, boolean>;
  active_key: boolean;
  policy_seen: boolean;
  receipt_seen: boolean;
  limits?: { calls: number; failure: string };
  appetite: number;
  rules: {
    description: string;
    allowed_remediations: string[];
    fail_mode: string;
    unverifiable_handling: string;
    tool_calls: {
      enabled: boolean;
      consequential_sinks: string[];
      tainted_argument_action: string;
      require_verified_provenance: boolean;
    };
    pii: { enabled: boolean; remediation: string };
  };
};
export function useConfig() {
  const { root } = useSpace(),
    s = useLoad<Settings>(root + "/settings"),
    c = useLoad<Config>(root + "/configuration");
  return {
    data: s.data && c.data ? { ...s.data, ...c.data } : undefined,
    error: s.error || c.error,
    reload: () => {
      s.reload();
      c.reload();
    },
  };
}
export const ms = (v?: number | null) =>
  v == null
    ? "—"
    : v.toLocaleString(undefined, { maximumFractionDigits: 1 }) + " ms";
export const time = (v: string) =>
  new Date(v).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
export const recent = (r: Activity, days: string) =>
  !Number(days) ||
  Date.parse(r.created_at) >= Date.now() - Number(days) * 86400000;
export const pending = (r: Activity) =>
  r.decision === "ESCALATE" && r.review === null;
