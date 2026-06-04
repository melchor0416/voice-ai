#!/usr/bin/env python3
"""Print M1 KPI gate status from the running API + Supabase."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

API = "http://127.0.0.1:8000"


def fetch(path: str) -> dict:
    try:
        with urllib.request.urlopen(f"{API}{path}", timeout=5) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.URLError as exc:
        print(f"Cannot reach {API}{path}: {exc}", file=sys.stderr)
        print("Start stack: make infra-up && make backend-dev", file=sys.stderr)
        sys.exit(1)


def _fmt_ms(value: float | None) -> str:
    return f"{value} ms" if value is not None else "n/a"


def main() -> None:
    soft = "--soft" in sys.argv
    health = fetch("/health")
    kpi = fetch("/metrics/kpi-summary")

    gates = kpi.get("milestone_gates", {})
    breakdown = kpi.get("latency_breakdown_p95", {})
    recent = kpi.get("recent_turns", [])

    print("\n=== Voice AI — M1 KPI Report ===\n")
    print(f"API status:     {health.get('status')}")
    print(f"p95 latency:    {kpi.get('latency_p95_ms')} ms  (gate: <500ms)")
    print(f"Calls total:    {kpi.get('calls_total')}")
    print(f"SMS sent:       {kpi.get('sms_sent_count')}")
    print()
    print("Latency breakdown (p95):")
    print(f"  STT:  {_fmt_ms(breakdown.get('stt_ms'))}")
    print(f"  LLM:  {_fmt_ms(breakdown.get('llm_ms'))}")
    print(f"  TTS:  {_fmt_ms(breakdown.get('tts_ms'))}")
    print(f"  E2E:  {_fmt_ms(breakdown.get('e2e_ms'))}")
    if recent:
        print()
        print("Recent turns:")
        for turn in recent[-5:]:
            print(
                f"  turn {turn['turn']}: "
                f"stt={turn['stt_ms']}ms  llm={turn['llm_ms']}ms  "
                f"tts={turn['tts_ms']}ms  e2e={turn['e2e_ms']}ms"
            )
    print()
    for name, passed in gates.items():
        icon = "PASS" if passed else "FAIL"
        print(f"  [{icon}] {name}")
    print()
    if kpi.get("m1_passed"):
        print("M1 PASSED — all gates green.")
        sys.exit(0)
    print("M1 NOT PASSED — see gates above.")
    if soft:
        print("(Simulate succeeded; run `make m1-kpis` for strict gate check.)")
        sys.exit(0)
    print("\nQuick test without phone:")
    print('  curl -X POST http://localhost:8000/api/test/simulate-turn \\')
    print('    -H "Content-Type: application/json" \\')
    print('    -d \'{"text":"I want to book a cleaning next Tuesday"}\'')
    sys.exit(1)


if __name__ == "__main__":
    main()
