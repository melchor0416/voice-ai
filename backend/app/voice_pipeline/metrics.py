"""Prometheus histograms + in-memory p95 ring buffer for M1."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from prometheus_client import Histogram

TURN_LATENCY = Histogram(
    "call_turn_latency_ms",
    "Per-turn end-to-end latency in milliseconds",
    buckets=[100, 150, 200, 250, 300, 400, 500, 750, 1000],
)
STT_LATENCY = Histogram("stt_latency_ms", "STT latency in milliseconds")
LLM_LATENCY = Histogram("llm_latency_ms", "LLM latency in milliseconds")
TTS_LATENCY = Histogram("tts_latency_ms", "TTS first-audio latency in milliseconds")

LATENCY_WINDOW = 500


@dataclass
class TurnTimings:
    stt_ms: float
    llm_ms: float
    tts_ms: float
    e2e_ms: float


class TurnMetricsStore:
    _e2e_samples: deque[float] = deque(maxlen=LATENCY_WINDOW)
    _stt_samples: deque[float] = deque(maxlen=LATENCY_WINDOW)
    _llm_samples: deque[float] = deque(maxlen=LATENCY_WINDOW)
    _tts_samples: deque[float] = deque(maxlen=LATENCY_WINDOW)

    @classmethod
    def record(cls, timings: TurnTimings) -> None:
        cls._e2e_samples.append(timings.e2e_ms)
        cls._stt_samples.append(timings.stt_ms)
        cls._llm_samples.append(timings.llm_ms)
        cls._tts_samples.append(timings.tts_ms)
        STT_LATENCY.observe(timings.stt_ms)
        LLM_LATENCY.observe(timings.llm_ms)
        TTS_LATENCY.observe(timings.tts_ms)
        TURN_LATENCY.observe(timings.e2e_ms)

    @classmethod
    def _p95(cls, samples: deque[float]) -> float | None:
        if not samples:
            return None
        ordered = sorted(samples)
        idx = max(0, int(len(ordered) * 0.95) - 1)
        return round(ordered[idx], 1)

    @classmethod
    def p95_e2e_ms(cls) -> float | None:
        return cls._p95(cls._e2e_samples)

    @classmethod
    def p95_stt_ms(cls) -> float | None:
        return cls._p95(cls._stt_samples)

    @classmethod
    def p95_llm_ms(cls) -> float | None:
        return cls._p95(cls._llm_samples)

    @classmethod
    def p95_tts_ms(cls) -> float | None:
        return cls._p95(cls._tts_samples)

    @classmethod
    def breakdown(cls) -> dict[str, float | None]:
        return {
            "stt_ms": cls.p95_stt_ms(),
            "llm_ms": cls.p95_llm_ms(),
            "tts_ms": cls.p95_tts_ms(),
            "e2e_ms": cls.p95_e2e_ms(),
        }

    @classmethod
    def turn_count(cls) -> int:
        return len(cls._e2e_samples)


def latency_summary() -> dict:
    p95 = TurnMetricsStore.p95_e2e_ms()
    count = TurnMetricsStore.turn_count()
    e2e_pass = p95 is not None and p95 < 500
    breakdown = TurnMetricsStore.breakdown()

    return {
        "turn_count": count,
        "latency_p95_ms": p95,
        "latency_breakdown_p95": breakdown,
        "m1_passed": e2e_pass and count > 0,
        "gates": {
            "e2e_under_500ms": e2e_pass,
            "call_connects": count > 0,
            "sms_sent": False,
        },
        "note": "Use GET /metrics/kpi-summary for full M1 gates including SMS + DB",
    }
