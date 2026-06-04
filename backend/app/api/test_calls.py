"""Simulate inbound turns without a phone — for KPI/latency testing."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.orchestration.call_controller import CallController
from app.orchestration.session import CallSession
from app.services.kpi import kpi_summary
from app.storage.postgres import get_session
from app.storage.repositories import get_clinic_by_twilio_number

router = APIRouter(prefix="/api/test", tags=["test"])


class SimulateTurnRequest(BaseModel):
    text: str = Field(..., examples=["I'd like to book a cleaning next Tuesday"])
    twilio_number: str = Field(default="+12182202477", description="Clinic number — matches TWILIO_PHONE_NUMBER in .env")
    caller_phone: str = Field(default="+15555550123", description="SMS destination for booking test")


class SimulateTurnResponse(BaseModel):
    reply: str
    sms_sent: bool
    structured_output: dict
    turn_timings: list[dict]
    kpi: dict


def _serialize_turn_timings(session: CallSession) -> list[dict]:
    return [
        {
            "turn": i + 1,
            "stt_ms": t.stt_ms,
            "llm_ms": t.llm_ms,
            "tts_ms": t.tts_ms,
            "e2e_ms": t.e2e_ms,
        }
        for i, t in enumerate(session.turn_timings)
    ]


@router.post("/simulate-turn", response_model=SimulateTurnResponse)
async def simulate_turn(body: SimulateTurnRequest, db: AsyncSession = Depends(get_session)):
    clinic = await get_clinic_by_twilio_number(db, body.twilio_number)
    if not clinic:
        return SimulateTurnResponse(
            reply="Clinic not found — run make db-reset",
            sms_sent=False,
            structured_output={},
            turn_timings=[],
            kpi=await kpi_summary(db),
        )

    call_sid = f"SIM_{uuid.uuid4().hex[:12]}"
    agent_cfg = clinic.agent_config.get("receptionist", {}) if clinic.agent_config else {}
    session = CallSession(
        call_sid=call_sid,
        clinic_id=clinic.id,
        clinic_name=clinic.name,
        clinic_hours=clinic.hours or "",
        clinic_address=clinic.address or "",
        greeting=agent_cfg.get("greeting", ""),
    )

    controller = CallController(db)
    await controller.start_inbound_call(session, twilio_call_sid=call_sid)
    reply = await controller.process_turn(session, body.text, caller_phone=body.caller_phone)

    # Booking follow-up turn if first turn requested appointment
    if "tuesday" in body.text.lower() or "book" in body.text.lower():
        reply2 = await controller.process_turn(
            session,
            "My name is Jane Doe, date of birth January 15 1990, I have Delta Dental",
            caller_phone=body.caller_phone,
        )
        reply = reply2

    await controller.end_call(session)
    summary = await kpi_summary(db)

    return SimulateTurnResponse(
        reply=reply,
        sms_sent=session.sms_sent,
        structured_output=session.structured_output,
        turn_timings=_serialize_turn_timings(session),
        kpi=summary,
    )
