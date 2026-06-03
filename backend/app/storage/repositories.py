from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Call, CallTranscript, CallTurnMetric, Clinic


def normalize_phone(number: str) -> str:
    digits = "".join(c for c in number if c.isdigit())
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    return number if number.startswith("+") else f"+{digits}"


async def get_clinic_by_twilio_number(session: AsyncSession, to_number: str) -> Clinic | None:
    normalized = normalize_phone(to_number)
    result = await session.execute(
        select(Clinic).where(Clinic.twilio_number.in_([to_number, normalized]))
    )
    return result.scalar_one_or_none()


async def get_call(session: AsyncSession, call_id: uuid.UUID) -> Call:
    result = await session.execute(select(Call).where(Call.id == call_id))
    return result.scalar_one()


async def get_call_by_sid(session: AsyncSession, twilio_call_sid: str) -> Call | None:
    result = await session.execute(select(Call).where(Call.twilio_call_sid == twilio_call_sid))
    return result.scalar_one_or_none()


async def create_call(
    session: AsyncSession,
    *,
    clinic_id: uuid.UUID,
    twilio_call_sid: str,
    agent_type: str = "receptionist",
) -> Call:
    existing = await get_call_by_sid(session, twilio_call_sid)
    if existing:
        return existing

    call = Call(
        clinic_id=clinic_id,
        twilio_call_sid=twilio_call_sid,
        agent_type=agent_type,
        direction="inbound",
        status="active",
    )
    session.add(call)
    await session.commit()
    await session.refresh(call)
    return call


async def finalize_call(
    session: AsyncSession,
    call: Call,
    *,
    transcript: str,
    structured_output: dict[str, Any] | None,
    duration_s: int,
    sms_sent: bool,
    llm_calls: int,
    latency_p95_ms: int | None,
    cost_usd: float | None = None,
) -> Call:
    call.status = "completed"
    call.duration_s = duration_s
    call.sms_sent = sms_sent
    call.llm_calls = llm_calls
    call.latency_p95_ms = latency_p95_ms
    if cost_usd is not None:
        call.cost_usd = cost_usd
    call.structured_output = structured_output

    session.add(CallTranscript(call_id=call.id, full_text=transcript))
    await session.commit()
    await session.refresh(call)
    return call


async def save_turn_metric(
    session: AsyncSession,
    call_id: uuid.UUID,
    turn_index: int,
    stt_ms: float,
    llm_ms: float,
    tts_ms: float,
    e2e_ms: float,
) -> None:
    session.add(
        CallTurnMetric(
            call_id=call_id,
            turn_index=turn_index,
            stt_ms=stt_ms,
            llm_ms=llm_ms,
            tts_ms=tts_ms,
            e2e_ms=e2e_ms,
        )
    )
    await session.commit()
