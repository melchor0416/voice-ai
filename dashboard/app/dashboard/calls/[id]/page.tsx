"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api, formatMs, latencyColor } from "@/lib/api";

export default function CallDetailPage({ params }: { params: { id: string } }) {
  const [call, setCall] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    api.call(params.id).then(setCall).catch(() => setCall(null));
  }, [params.id]);

  if (!call) {
    return (
      <div className="max-w-4xl">
        <p className="text-text2">Loading call…</p>
      </div>
    );
  }

  const turns = (call.turn_metrics as Array<Record<string, number>>) ?? [];

  return (
    <div className="max-w-4xl">
      <PageHeader
        title="Call detail"
        description={String(call.twilio_call_sid ?? params.id)}
        action={
          <Link href="/dashboard/calls" className="text-xs text-blue hover:underline">
            ← Back to history
          </Link>
        }
      />

      <div className="metric-row">
        <div className="metric-box min-w-[120px] flex-1">
          <div className={`metric-val ${latencyColor("", call.latency_p95_ms as number)}`}>
            {formatMs(call.latency_p95_ms as number)}
          </div>
          <div className="metric-lbl">p95 latency</div>
        </div>
        <div className="metric-box min-w-[120px] flex-1">
          <div className="metric-val">{String(call.status)}</div>
          <div className="metric-lbl">status</div>
        </div>
        <div className="metric-box min-w-[120px] flex-1">
          <div className={`metric-val ${call.sms_sent ? "text-green" : "text-text2"}`}>
            {call.sms_sent ? "Yes" : "No"}
          </div>
          <div className="metric-lbl">SMS sent</div>
        </div>
        <div className="metric-box min-w-[120px] flex-1">
          <div className="metric-val text-purple">{String(call.llm_calls)}</div>
          <div className="metric-lbl">LLM calls</div>
        </div>
      </div>

      <div className="card mb-4">
        <h3 className="slabel mb-2">Transcript</h3>
        <pre className="transcript whitespace-pre-wrap">{String(call.transcript ?? "—")}</pre>
      </div>

      {turns.length > 0 && (
        <div className="card mb-4">
          <h3 className="slabel mb-2">Per-turn latency</h3>
          {turns.map((t) => (
            <div
              key={t.turn_index}
              className="flex flex-wrap gap-3 border-b border-white/[0.04] py-2.5 text-[10px] text-text2 last:border-0"
            >
              <span className="font-medium text-text3">Turn {t.turn_index}</span>
              <span>STT {formatMs(t.stt_ms)}</span>
              <span>LLM {formatMs(t.llm_ms)}</span>
              <span>TTS {formatMs(t.tts_ms)}</span>
              <span className="ml-auto font-semibold text-green">E2E {formatMs(t.e2e_ms)}</span>
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h3 className="slabel mb-2">Structured output</h3>
        <pre className="transcript">{JSON.stringify(call.structured_output, null, 2)}</pre>
      </div>
    </div>
  );
}
