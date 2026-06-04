"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { MetricRow, MilestoneGates } from "@/components/Metrics";
import { PageHeader } from "@/components/PageHeader";
import { useKpi } from "@/lib/hooks";
import { formatMs } from "@/lib/api";

export default function KpisPage() {
  const { data: kpi, error } = useKpi();

  const breakdown = kpi?.latency_breakdown_p95;
  const chartData = breakdown
    ? [
        { name: "STT", ms: breakdown.stt_ms ?? 0 },
        { name: "LLM", ms: breakdown.llm_ms ?? 0 },
        { name: "TTS", ms: breakdown.tts_ms ?? 0 },
        { name: "E2E", ms: breakdown.e2e_ms ?? 0 },
      ]
    : [];

  return (
    <div className="max-w-5xl">
      <PageHeader
        title="KPI board"
        description="CEO view — M1–M4 gates, latency breakdown, and cost targets from the architecture spec."
      />
      {error && (
        <p className="note note-amber mb-4">Cannot reach API — start the backend with make backend-dev</p>
      )}
      <MetricRow kpi={kpi} />

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <MilestoneGates gates={kpi?.milestone_gates} />

        <div className="card">
          <h3 className="mb-3 text-sm font-semibold">Latency breakdown (p95)</h3>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="name" tick={{ fill: "#8b90a8", fontSize: 10 }} />
                <YAxis tick={{ fill: "#8b90a8", fontSize: 10 }} unit="ms" />
                <Tooltip
                  contentStyle={{
                    background: "#141720",
                    border: "1px solid rgba(255,255,255,0.1)",
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="ms" fill="#f4a538" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-3 text-[10px] text-text3">
            Green &lt;400ms · Amber 400–500ms · Red &gt;500ms · Current p95:{" "}
            {formatMs(kpi?.latency_p95_ms)}
          </p>
        </div>
      </div>

      <div className="card">
        <h3 className="slabel mb-3">24h summary</h3>
        <div className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <SummaryItem label="Calls total" value={String(kpi?.calls_total ?? 0)} />
          <SummaryItem label="Completed" value={String(kpi?.calls_completed ?? 0)} />
          <SummaryItem label="SMS sent" value={String(kpi?.sms_sent_count ?? 0)} />
          <SummaryItem
            label="Cost/min (in)"
            value={`$${kpi?.cost_per_min_inbound?.toFixed(3) ?? "—"}`}
            accent="text-green"
          />
          <SummaryItem
            label="Cost/min (out)"
            value={`$${kpi?.cost_per_min_outbound?.toFixed(3) ?? "—"}`}
          />
          <SummaryItem
            label="M1 passed"
            value={kpi?.m1_passed ? "Yes" : "No"}
            accent={kpi?.m1_passed ? "text-green" : "text-red"}
          />
        </div>
      </div>
    </div>
  );
}

function SummaryItem({
  label,
  value,
  accent,
}: {
  label: string;
  value: string;
  accent?: string;
}) {
  return (
    <div className="rounded-lg border border-white/[0.06] bg-bg3 px-3 py-2">
      <div className="text-[10px] uppercase tracking-wide text-text3">{label}</div>
      <div className={`mt-0.5 text-sm font-semibold tabular-nums ${accent ?? "text-text"}`}>
        {value}
      </div>
    </div>
  );
}
