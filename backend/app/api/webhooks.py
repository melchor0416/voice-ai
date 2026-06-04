from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import streaming_voice_enabled
from app.orchestration.call_controller import CallController
from app.orchestration.redis_session import load_session, save_session
from app.orchestration.session import CallSession
from app.storage.postgres import get_session
from app.storage.repositories import get_clinic_by_twilio_number
from app.telephony.twiml import (
    media_stream_ws_url,
    voice_connect_stream,
    voice_gather,
    webhook_url,
)

router = APIRouter(prefix="/webhooks/twilio", tags=["webhooks"])


@router.post("/voice")
async def inbound_voice(request: Request, db: AsyncSession = Depends(get_session)):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    to_number = str(form.get("To", ""))
    from_number = str(form.get("From", ""))

    clinic = await get_clinic_by_twilio_number(db, to_number)
    if not clinic:
        return Response(
            content=voice_gather(webhook_url("/webhooks/twilio/gather"), "Sorry, this number is not configured."),
            media_type="application/xml",
        )

    if streaming_voice_enabled():
        twiml = voice_connect_stream(
            media_stream_ws_url(),
            {"caller": from_number, "to": to_number},
        )
        return Response(content=twiml, media_type="application/xml")

    agent_cfg = clinic.agent_config.get("receptionist", {}) if clinic.agent_config else {}
    session = CallSession(
        call_sid=call_sid,
        clinic_id=clinic.id,
        clinic_name=clinic.name,
        clinic_hours=clinic.hours or "",
        clinic_address=clinic.address or "",
        greeting=agent_cfg.get("greeting", ""),
    )
    session.structured_output["caller_phone"] = from_number

    controller = CallController(db)
    greeting = await controller.start_inbound_call(session, twilio_call_sid=call_sid)
    await save_session(session)

    action = webhook_url("/webhooks/twilio/gather")
    return Response(content=voice_gather(action, greeting), media_type="application/xml")


@router.post("/gather")
async def gather_result(request: Request, db: AsyncSession = Depends(get_session)):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    speech = str(form.get("SpeechResult", "") or "").strip()
    from_number = str(form.get("From", ""))

    session = await load_session(call_sid)
    if not session:
        return Response(
            content=voice_gather(webhook_url("/webhooks/twilio/gather"), "Let's start again. How can I help?"),
            media_type="application/xml",
        )

    if not speech:
        return Response(
            content=voice_gather(webhook_url("/webhooks/twilio/gather"), "Sorry, I didn't catch that. Could you repeat?"),
            media_type="application/xml",
        )

    controller = CallController(db)
    reply = await controller.process_turn(session, speech, caller_phone=from_number)
    await save_session(session)

    # End after booking confirmation or after 6 turns
    done = session.sms_sent or session.turn_count >= 10
    if done:
        await controller.end_call(session)
        from app.telephony.twiml import say_and_hangup

        return Response(content=say_and_hangup(reply), media_type="application/xml")

    return Response(
        content=voice_gather(webhook_url("/webhooks/twilio/gather"), reply),
        media_type="application/xml",
    )


@router.post("/status")
async def call_status(request: Request, db: AsyncSession = Depends(get_session)):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    call_status_val = str(form.get("CallStatus", ""))

    if call_status_val in ("completed", "busy", "failed", "no-answer", "canceled"):
        session = await load_session(call_sid)
        if session:
            controller = CallController(db)
            await controller.end_call(session)

    return Response(content="ok", media_type="text/plain")
