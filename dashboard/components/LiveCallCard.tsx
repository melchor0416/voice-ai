"use client";

import { formatMs, type LiveCall } from "@/lib/api";

function shortSid(sid: string | undefined): string {
  if (!sid) return "unknown";
  const tail = sid.replace(/^CA/, "");
  return tail.length > 8 ? `CA-${tail.slice(-8)}` : sid.slice(0, 14);
}

export function LiveCallCard({
  call,
  latestTurn,
}: {
  call: LiveCall;
  latestTurn?: { stt_ms: number; llm_ms: number; tts_ms: number; e2e_ms: number };
}) {
  const sid = shortSid(call.call_sid);
  const clinic = call.clinic_name || "Clinic";
  const turn = call.last_turn ?? latestTurn;
  const phase = call.phase ?? "listening";
  const lines = [...call.transcript_lines];
  if (call.live_partial) {
    lines.push(`Patient: ${call.live_partial}…`);
  }
  const transcript = lines.join("\n") || "Waiting for speech…";

  return (
    <article className="card card-accent">
      <div className="mb-2.5 flex flex-wrap items-center gap-2">
        <span className="live-dot" />
        <span className="text-xs font-semibold text-text">Call {sid}</span>
        <span className="badge badge-green">receptionist</span>
        <span className="text-[10px] text-text3">{clinic}</span>
        <span className="badge badge-amber">{phase}</span>
        <span className="ml-auto text-[10px] tabular-nums text-text3">
          {call.turn_count} turn{call.turn_count !== 1 ? "s" : ""}
        </span>
      </div>
      <div className="transcript whitespace-pre-wrap">{transcript}</div>
      <div className="mt-2.5 flex flex-wrap items-center justify-center gap-3 text-[10px] text-text2">
        {turn ? (
          <>
            <span>STT: {formatMs(turn.stt_ms)}</span>
            <span>LLM: {formatMs(turn.llm_ms)}</span>
            <span>TTS: {formatMs(turn.tts_ms)}</span>
            <span className="font-semibold text-green">
              {formatMs(turn.e2e_ms)} total
            </span>
          </>
        ) : (
          <>
            <span>LLM turns: {call.llm_calls}</span>
            {call.sms_sent && <span className="font-semibold text-green">SMS sent</span>}
          </>
        )}
      </div>
    </article>
  );
}

export function RecentTurns({
  turns,
}: {
  turns: Array<{ turn: number; stt_ms: number; llm_ms: number; tts_ms: number; e2e_ms: number }>;
}) {
  if (!turns.length) return null;
  const last = turns[turns.length - 1];
  return (
    <div className="card">
      <h3 className="slabel mb-2">Latest turn latency</h3>
      <div className="flex flex-wrap items-center justify-center gap-3 text-[10px] text-text2">
        <span>Turn #{last.turn}</span>
        <span>STT: {formatMs(last.stt_ms)}</span>
        <span>LLM: {formatMs(last.llm_ms)}</span>
        <span>TTS: {formatMs(last.tts_ms)}</span>
        <span className="font-semibold text-green">E2E: {formatMs(last.e2e_ms)}</span>
      </div>
      {last.stt_ms === 0 && last.tts_ms === 0 && (
        <p className="mt-2 text-[10px] text-text3">
          M1 text mode: STT/TTS not measured (Twilio Gather + LLM only). E2E ≈ LLM time.
        </p>
      )}
    </div>
  );
}

export function LiveCallsEmpty() {
  return (
    <div className="empty-state">
      <span className="text-2xl opacity-40">📞</span>
      <p className="font-medium text-text">No active calls</p>
      <p className="max-w-sm text-xs">
        Place a call to your Twilio number. This view refreshes every 0.5s while you stay on
        the page.
      </p>
    </div>
  );
}
