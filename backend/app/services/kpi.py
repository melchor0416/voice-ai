"""M1 KPI aggregation from Postgres + in-memory latency buffer."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Call, CallTurnMetric
from app.voice_pipeline.metrics import TurnMetricsStore


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, int(len(ordered) * pct) - 1)
    return round(ordered[idx], 1)


def _breakdown_p95(
    stt: list[float],
    llm: list[float],
    tts: list[float],
    e2e: list[float],
) -> dict[str, float | None]:
    return {
        "stt_ms": percentile(stt, 0.95),
        "llm_ms": percentile(llm, 0.95),
        "tts_ms": percentile(tts, 0.95),
        "e2e_ms": percentile(e2e, 0.95),
    }


async def kpi_summary(session: AsyncSession) -> dict:
    turn_rows = await session.execute(
        select(
            CallTurnMetric.turn_index,
            CallTurnMetric.stt_ms,
            CallTurnMetric.llm_ms,
            CallTurnMetric.tts_ms,
            CallTurnMetric.e2e_ms,
        ).order_by(CallTurnMetric.created_at.desc())
    )
    rows = turn_rows.all()
    db_stt = [float(r[1]) for r in rows]
    db_llm = [float(r[2]) for r in rows]
    db_tts = [float(r[3]) for r in rows]
    db_e2e = [float(r[4]) for r in rows]

    completed = await session.scalar(
        select(func.count()).select_from(Call).where(Call.status == "completed")
    )
    sms_count = await session.scalar(
        select(func.count()).select_from(Call).where(Call.sms_sent.is_(True))
    )
    connected = await session.scalar(select(func.count()).select_from(Call))

    # Prefer Postgres-backed metrics: worker-safe and persistent across restarts.
    # Fall back to the in-memory ring buffer only when the DB has no turns yet.
    p95_memory = TurnMetricsStore.p95_e2e_ms()
    p95_db = percentile(db_e2e, 0.95)
    p95 = p95_db if p95_db is not None else p95_memory

    memory_breakdown = TurnMetricsStore.breakdown()
    db_breakdown = _breakdown_p95(db_stt, db_llm, db_tts, db_e2e)
    breakdown = db_breakdown if db_breakdown["e2e_ms"] is not None else memory_breakdown

    recent_turns = [
        {
            "turn": int(r[0]),
            "stt_ms": float(r[1]),
            "llm_ms": float(r[2]),
            "tts_ms": float(r[3]),
            "e2e_ms": float(r[4]),
        }
        for r in reversed(rows[:10])
    ]

    e2e_pass = p95 is not None and p95 < 500
    call_connects = (connected or 0) > 0
    sms_sent = (sms_count or 0) > 0
    all_pass = e2e_pass and call_connects and sms_sent

    return {
        "latency_p95_ms": p95,
        "latency_breakdown_p95": breakdown,
        "recent_turns": recent_turns,
        "turn_count": TurnMetricsStore.turn_count() or len(db_e2e),
        "calls_completed": completed or 0,
        "calls_total": connected or 0,
        "sms_sent_count": sms_count or 0,
        "m1_passed": all_pass,
        "milestone_gates": {
            "m1_passed": all_pass,
            "e2e_under_500ms": e2e_pass,
            "call_connects": call_connects,
            "sms_sent": sms_sent,
        },
        "thresholds": {
            "latency_p95_max_ms": 500,
            "latency_alert_ms": 400,
        },
    }
