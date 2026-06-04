"use client";

import Link from "next/link";
import { PageHeader } from "@/components/PageHeader";
import { useCalls } from "@/lib/hooks";
import { formatMs, latencyColor } from "@/lib/api";

export default function CallsPage() {
  const { data, error } = useCalls(100);
  const calls = data?.calls ?? [];

  return (
    <div className="max-w-5xl">
      <PageHeader
        title="Call history"
        description="Searchable log with latency tier per call. Open a row for transcript, turns, and structured output."
      />
      {error && (
        <p className="note note-amber mb-4">Backend unreachable — run make backend-dev</p>
      )}
      <div className="card overflow-x-auto p-0">
        <table className="data-table w-full px-4">
          <thead>
            <tr>
              <th>Time</th>
              <th>SID</th>
              <th>Agent</th>
              <th>Status</th>
              <th>p95</th>
              <th>SMS</th>
            </tr>
          </thead>
          <tbody>
            {calls.map((c) => (
              <tr key={c.id}>
                <td className="text-text2">
                  {c.created_at ? new Date(c.created_at).toLocaleString() : "—"}
                </td>
                <td className="font-mono text-[10px]">
                  <Link href={`/dashboard/calls/${c.id}`} className="text-blue hover:underline">
                    {(c.twilio_call_sid ?? c.id).slice(0, 14)}…
                  </Link>
                </td>
                <td>{c.agent_type}</td>
                <td>
                  <span className="badge badge-blue">{c.status}</span>
                </td>
                <td className={`font-medium tabular-nums ${latencyColor(c.latency_tier, c.latency_p95_ms)}`}>
                  {formatMs(c.latency_p95_ms)}
                </td>
                <td>{c.sms_sent ? <span className="text-green">✓</span> : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!calls.length && (
          <p className="py-10 text-center text-sm text-text2">No calls yet — place a test call</p>
        )}
      </div>
    </div>
  );
}
