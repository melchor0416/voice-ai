#!/usr/bin/env python3
"""Live M1 KPI board — polls /metrics/kpi-summary every 5 seconds."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

API = os.environ.get("VOICE_AI_API", "http://127.0.0.1:8000")
INTERVAL = int(os.environ.get("KPI_POLL_SEC", "5"))


def fetch(path: str) -> dict | None:
    try:
        with urllib.request.urlopen(f"{API}{path}", timeout=5) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.URLError:
        return None


def gate_icon(passed: bool | None) -> str:
    if passed is True:
        return "PASS"
    if passed is False:
        return "FAIL"
    return "----"


def render(kpi: dict | None, health: dict | None) -> str:
    lines = []
    now = datetime.now().strftime("%H:%M:%S")
    lines.append(f"Voice AI — Live KPIs  ({now})  poll every {INTERVAL}s  Ctrl+C to stop")
    lines.append("=" * 60)

    if not kpi:
        lines.append("API unreachable — run: make backend-dev")
        return "\n".join(lines)

    p95 = kpi.get("latency_p95_ms")
    p95_color = "OK" if p95 is not None and p95 < 400 else ("WARN" if p95 and p95 < 500 else "BAD")
    gates = kpi.get("milestone_gates", {})
    bd = kpi.get("latency_breakdown_p95", {})

    lines.append(f"API:            {health.get('status', '?') if health else '?'}")
    lines.append(f"p95 E2E:        {p95} ms  [{p95_color}]  (target <500ms)")
    lines.append(f"  STT p95:      {bd.get('stt_ms', 'n/a')} ms")
    lines.append(f"  LLM p95:      {bd.get('llm_ms', 'n/a')} ms")
    lines.append(f"  TTS p95:      {bd.get('tts_ms', 'n/a')} ms")
    lines.append(f"Calls total:    {kpi.get('calls_total', 0)}  completed: {kpi.get('calls_completed', 0)}")
    lines.append(f"SMS sent:       {kpi.get('sms_sent_count', 0)}")
    lines.append(f"Turns (buffer): {kpi.get('turn_count', 0)}")
    lines.append("")
    lines.append("M1 gates:")
    lines.append(f"  [{gate_icon(gates.get('call_connects'))}] call_connects")
    lines.append(f"  [{gate_icon(gates.get('sms_sent'))}] sms_sent")
    lines.append(f"  [{gate_icon(gates.get('e2e_under_500ms'))}] e2e_under_500ms")
    lines.append(f"  [{gate_icon(gates.get('m1_passed'))}] m1_passed")
    lines.append("")

    recent = kpi.get("recent_turns") or []
    if recent:
        lines.append("Recent turns (updates after each speech turn):")
        for t in recent[-3:]:
            lines.append(
                f"  turn {t.get('turn')}: e2e={t.get('e2e_ms')}ms "
                f"(stt={t.get('stt_ms')} llm={t.get('llm_ms')} tts={t.get('tts_ms')})"
            )

    lines.append("")
    lines.append(f"Endpoint: GET {API}/metrics/kpi-summary")
    return "\n".join(lines)


def main() -> None:
    print("Starting live KPI watch… Place a call and watch turns update.\n")
    try:
        while True:
            health = fetch("/health")
            kpi = fetch("/metrics/kpi-summary")
            # Clear screen (ANSI)
            sys.stdout.write("\033[2J\033[H")
            sys.stdout.write(render(kpi, health) + "\n")
            sys.stdout.flush()
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
