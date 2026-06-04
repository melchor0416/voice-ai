"use client";

import {
  LiveCallCard,
  LiveCallsEmpty,
  RecentTurns,
} from "@/components/LiveCallCard";
import { IvrConfidencePreview, MetricRow } from "@/components/Metrics";
import { PageHeader, PollBadge } from "@/components/PageHeader";
import { LIVE_POLL_MS, useKpi, useLiveCalls } from "@/lib/hooks";

export default function LivePage() {
  const { data: kpi, isValidating, error: kpiError } = useKpi();
  const { data: live, isValidating: liveValidating, error: liveError } = useLiveCalls();
  const active = live?.active_calls ?? [];
  const recentTurns = kpi?.recent_turns ?? [];
  const latestTurn = recentTurns.length ? recentTurns[recentTurns.length - 1] : undefined;
  const apiError = liveError || kpiError;

  return (
    <div className="max-w-4xl">
      <PageHeader
        title="Live calls"
        description="Active calls refresh every 0.5s from Redis session state."
        action={<PollBadge ms={LIVE_POLL_MS} />}
      />

      {apiError && (
        <div className="note note-amber mb-5">
          Cannot reach the backend API
          {liveError instanceof Error ? `: ${liveError.message}` : ""}. Restart with{" "}
          <code className="font-mono text-[10px]">make backend-dev</code> and{" "}
          <code className="font-mono text-[10px]">make dashboard-dev</code>.
        </div>
      )}

      <div className="note note-blue mb-5">
        p95 latency and cost/min are always in the top bar. Green &lt;400ms · Amber 400–500ms · Red
        &gt;500ms.
        {(isValidating || liveValidating) && (
          <span className="ml-2 text-text3">· updating…</span>
        )}
      </div>

      <MetricRow kpi={kpi} />

      <div className="slabel">Active sessions</div>
      {active.length === 0 ? (
        <LiveCallsEmpty />
      ) : (
        <div className="mb-4 space-y-3">
          {active.map((call) => (
            <LiveCallCard key={call.call_sid} call={call} latestTurn={latestTurn} />
          ))}
        </div>
      )}

      <RecentTurns turns={recentTurns} />

      <div className="mt-4">
        <IvrConfidencePreview />
      </div>
    </div>
  );
}
