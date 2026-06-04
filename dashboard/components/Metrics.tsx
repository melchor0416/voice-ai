import { formatMs, latencyColor, type KpiSummary } from "@/lib/api";

function latencyBarPercent(ms: number | null | undefined): number {
  if (ms == null) return 0;
  return Math.min(100, Math.round((ms / 600) * 100));
}

function latencyBarColor(tier?: string, ms?: number | null): string {
  if (tier === "green" || (ms != null && ms < 400)) return "bg-green";
  if (tier === "amber" || (ms != null && ms < 500)) return "bg-amber";
  if (tier === "red" || (ms != null && ms >= 500)) return "bg-red";
  return "bg-text3";
}

export function MetricCard({
  label,
  value,
  tier,
  ms,
  valueClass,
  showBar,
}: {
  label: string;
  value: string;
  tier?: string;
  ms?: number | null;
  valueClass?: string;
  showBar?: boolean;
}) {
  const color = valueClass ?? latencyColor(tier, ms);
  return (
    <div className="metric-box flex-1 min-w-[120px]">
      <div className={`metric-val ${color}`}>{value}</div>
      <div className="metric-lbl">{label}</div>
      {showBar && ms != null && (
        <div className="metric-progress">
          <span
            className={latencyBarColor(tier, ms)}
            style={{ width: `${latencyBarPercent(ms)}%` }}
          />
        </div>
      )}
    </div>
  );
}

export function MetricRow({ kpi }: { kpi: KpiSummary | undefined }) {
  const ivr = kpi?.ivr_confidence_avg;
  const ivrDisplay =
    ivr != null ? ivr.toFixed(2) : "—";
  const ivrColor =
    ivr == null
      ? "text-text2"
      : ivr >= 0.9
        ? "text-green"
        : ivr >= 0.7
          ? "text-amber"
          : "text-red";

  return (
    <div className="metric-row">
      <MetricCard
        label="p95 latency"
        value={formatMs(kpi?.latency_p95_ms)}
        tier={kpi?.latency_tier}
        ms={kpi?.latency_p95_ms}
        showBar
      />
      <MetricCard
        label="cost/min in"
        value={kpi ? `$${kpi.cost_per_min_inbound.toFixed(3)}` : "—"}
        valueClass="text-green"
      />
      <MetricCard
        label="IVR conf."
        value={ivrDisplay}
        valueClass={ivrColor}
      />
      <MetricCard
        label="active calls"
        value={String(kpi?.active_calls ?? 0)}
        valueClass="text-purple"
      />
    </div>
  );
}

export function MilestoneGates({ gates }: { gates: Record<string, boolean> | undefined }) {
  const items = [
    { key: "m1_passed", label: "M1 Foundation", days: "Days 1–3", tone: "amber" as const },
    { key: "m2_passed", label: "M2 IVR learning", days: "Days 4–5", tone: "blue" as const },
    { key: "m3_passed", label: "M3 Integration", days: "Days 6–7", tone: "green" as const },
    { key: "m4_passed", label: "M4 Production", days: "Go-live", tone: "green" as const },
  ];

  return (
    <div className="card">
      <h3 className="mb-3 text-sm font-semibold">Milestone gates</h3>
      <div className="grid gap-2 sm:grid-cols-2">
        {items.map((m) => {
          const passed = gates?.[m.key];
          return (
            <div
              key={m.key}
              className={`flex items-center justify-between rounded-lg border px-3 py-2.5 ${
                passed ? "border-green/30 bg-green/5" : "border-white/10 bg-bg3"
              }`}
            >
              <div>
                <div className="text-xs font-medium">{m.label}</div>
                <div className="text-[10px] text-text3">{m.days}</div>
              </div>
              <span className={passed ? "badge badge-green" : "badge badge-red"}>
                {passed ? "PASS" : "FAIL"}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** M2 preview chips — matches architecture wireframe */
export function IvrConfidencePreview() {
  const payers = [
    { name: "Aetna", score: 0.94, star: true },
    { name: "Cigna", score: 0.91, star: true },
    { name: "United", score: 0.78, star: false },
    { name: "Humana", score: 0.31, warn: true },
  ];

  return (
    <div className="card">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="text-xs font-semibold text-text">IVR path confidence — top payers</h3>
        <span className="badge badge-amber">M2 preview</span>
      </div>
      <p className="mb-3 text-[10px] text-text3">
        Sample layout from architecture spec · live data when payer_ivr_paths ships
      </p>
      <div className="flex flex-wrap items-center justify-center gap-2">
        {payers.map((p) => {
          const cls =
            p.score >= 0.9
              ? "ivr-chip-green"
              : p.score >= 0.7
                ? "ivr-chip-amber"
                : "ivr-chip-red";
          return (
            <span key={p.name} className={`ivr-chip ${cls}`}>
              {p.name} {p.score.toFixed(2)}
              {p.star && " ★"}
              {p.warn && " ⚠"}
            </span>
          );
        })}
      </div>
    </div>
  );
}
