/** Use same-origin proxy (next.config.js rewrites) unless overridden. */
const API = process.env.NEXT_PUBLIC_API_URL ?? "";

export type KpiSummary = {
  latency_p95_ms: number | null;
  latency_tier: "green" | "amber" | "red" | "unknown";
  latency_breakdown_p95: {
    stt_ms: number | null;
    llm_ms: number | null;
    tts_ms: number | null;
    e2e_ms: number | null;
  };
  cost_per_min_inbound: number;
  cost_per_min_outbound: number;
  active_calls: number;
  ivr_confidence_avg: number | null;
  calls_total: number;
  calls_completed: number;
  sms_sent_count: number;
  m1_passed: boolean;
  milestone_gates: Record<string, boolean>;
  recent_turns: Array<{
    turn: number;
    stt_ms: number;
    llm_ms: number;
    tts_ms: number;
    e2e_ms: number;
  }>;
};

export type CallRow = {
  id: string;
  twilio_call_sid: string | null;
  agent_type: string;
  status: string;
  duration_s: number | null;
  latency_p95_ms: number | null;
  latency_tier: string;
  sms_sent: boolean;
  llm_calls: number;
  created_at: string | null;
  transcript_preview: string | null;
};

export type LiveCall = {
  call_sid: string;
  clinic_name: string;
  turn_count: number;
  llm_calls: number;
  sms_sent: boolean;
  transcript_lines: string[];
  live_partial?: string | null;
  phase?: string;
  last_turn?: {
    turn: number;
    stt_ms: number;
    llm_ms: number;
    tts_ms: number;
    e2e_ms: number;
  } | null;
};

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`API ${path}: ${res.status}`);
  return res.json();
}

export const api = {
  kpi: () => fetchJson<KpiSummary>("/api/dashboard/kpi"),
  live: () => fetchJson<{ active_calls: LiveCall[]; count: number }>("/api/dashboard/live"),
  calls: (limit = 50) => fetchJson<{ calls: CallRow[] }>(`/api/dashboard/calls?limit=${limit}`),
  call: (id: string) => fetchJson<Record<string, unknown>>(`/api/dashboard/calls/${id}`),
  clinic: () => fetchJson<{ clinic: Record<string, unknown> | null }>("/api/dashboard/clinic"),
};

export function latencyColor(tier: string | undefined, ms?: number | null): string {
  if (tier === "green" || (ms != null && ms < 400)) return "text-green";
  if (tier === "amber" || (ms != null && ms < 500)) return "text-amber";
  if (tier === "red" || (ms != null && ms >= 500)) return "text-red";
  return "text-text2";
}

export function formatMs(ms: number | null | undefined): string {
  if (ms == null) return "—";
  return `${Math.round(ms)}ms`;
}

export function formatCost(n: number): string {
  return `$${n.toFixed(3)}`;
}
