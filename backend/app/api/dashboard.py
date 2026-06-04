"""Dashboard REST APIs for Next.js frontend."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.db import Call, Clinic
from app.orchestration.redis_session import list_active_sessions
from app.services.kpi import kpi_summary
from app.storage.postgres import get_session

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _latency_tier(ms: int | float | None) -> str:
    if ms is None:
        return "unknown"
    if ms < 400:
        return "green"
    if ms < 500:
        return "amber"
    return "red"


def _estimate_cost_per_min(duration_s: int | None, cost_usd: float | None) -> float:
    if cost_usd and duration_s and duration_s > 0:
        return round(float(cost_usd) / (duration_s / 60), 4)
    return 0.024  # dev estimate from architecture doc


@router.get("/kpi")
async def dashboard_kpi(db: AsyncSession = Depends(get_session)):
    summary = await kpi_summary(db)
    active = await list_active_sessions(db)

    recent_calls = await db.execute(
        select(Call)
        .where(Call.cost_usd.isnot(None))
        .order_by(desc(Call.created_at))
        .limit(20)
    )
    costs = [
        _estimate_cost_per_min(c.duration_s, float(c.cost_usd) if c.cost_usd else None)
        for c in recent_calls.scalars().all()
        if c.duration_s
    ]
    avg_cost = round(sum(costs) / len(costs), 4) if costs else 0.024

    p95 = summary.get("latency_p95_ms")
    summary["cost_per_min_inbound"] = avg_cost
    summary["cost_per_min_outbound"] = round(avg_cost * 1.25, 4)
    summary["active_calls"] = len(active)
    summary["latency_tier"] = _latency_tier(p95)
    summary["ivr_confidence_avg"] = None  # M2 — payer_ivr_paths
    summary["milestone_gates"]["m2_passed"] = False
    summary["milestone_gates"]["m3_passed"] = False
    summary["milestone_gates"]["m4_passed"] = False
    return summary


@router.get("/live")
async def live_calls(db: AsyncSession = Depends(get_session)):
    active = await list_active_sessions(db)
    return {"active_calls": active, "count": len(active)}


@router.get("/calls")
async def list_calls(
    db: AsyncSession = Depends(get_session),
    limit: int = Query(50, le=200),
    status: str | None = None,
):
    q = select(Call).options(selectinload(Call.transcript)).order_by(desc(Call.created_at)).limit(limit)
    if status:
        q = q.where(Call.status == status)
    result = await db.execute(q)
    calls = result.scalars().all()
    return {
        "calls": [
            {
                "id": str(c.id),
                "twilio_call_sid": c.twilio_call_sid,
                "agent_type": c.agent_type,
                "direction": c.direction,
                "status": c.status,
                "duration_s": c.duration_s,
                "latency_p95_ms": c.latency_p95_ms,
                "latency_tier": _latency_tier(c.latency_p95_ms),
                "sms_sent": c.sms_sent,
                "llm_calls": c.llm_calls,
                "cost_usd": float(c.cost_usd) if c.cost_usd else None,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "transcript_preview": (c.transcript.full_text[:120] + "…")
                if c.transcript and c.transcript.full_text and len(c.transcript.full_text) > 120
                else (c.transcript.full_text if c.transcript else None),
            }
            for c in calls
        ]
    }


@router.get("/calls/{call_id}")
async def get_call(call_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    result = await db.execute(
        select(Call)
        .options(selectinload(Call.transcript), selectinload(Call.turn_metrics))
        .where(Call.id == call_id)
    )
    call = result.scalar_one_or_none()
    if not call:
        raise HTTPException(404, "Call not found")

    turns = sorted(call.turn_metrics, key=lambda t: t.turn_index)
    return {
        "id": str(call.id),
        "twilio_call_sid": call.twilio_call_sid,
        "agent_type": call.agent_type,
        "status": call.status,
        "duration_s": call.duration_s,
        "latency_p95_ms": call.latency_p95_ms,
        "sms_sent": call.sms_sent,
        "llm_calls": call.llm_calls,
        "structured_output": call.structured_output,
        "transcript": call.transcript.full_text if call.transcript else None,
        "turn_metrics": [
            {
                "turn_index": t.turn_index,
                "stt_ms": float(t.stt_ms),
                "llm_ms": float(t.llm_ms),
                "tts_ms": float(t.tts_ms),
                "e2e_ms": float(t.e2e_ms),
            }
            for t in turns
        ],
        "created_at": call.created_at.isoformat() if call.created_at else None,
    }


@router.get("/clinic")
async def get_clinic(db: AsyncSession = Depends(get_session)):
    result = await db.execute(select(Clinic).limit(1))
    clinic = result.scalar_one_or_none()
    if not clinic:
        return {"clinic": None}
    return {
        "clinic": {
            "id": str(clinic.id),
            "name": clinic.name,
            "twilio_number": clinic.twilio_number,
            "address": clinic.address,
            "hours": clinic.hours,
            "agent_config": clinic.agent_config,
        }
    }
