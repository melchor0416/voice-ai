from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.orchestration.session import CallSession
from app.tools.pms_connector import get_pms_connector
from app.tools.sms import send_sms


async def book_appointment_and_notify(
    db: AsyncSession,
    session: CallSession,
    booking: dict,
) -> dict:
    pms = get_pms_connector(str(session.clinic_id))
    result = await pms.book_appointment(booking)

    session.structured_output.update(
        {
            "appointment_id": result["appointment_id"],
            "patient_name": booking.get("patient_name"),
            "preferred_time": booking.get("preferred_time"),
            "appointment_requested": True,
        }
    )

    # Caller number stored on session during webhook flow
    caller = booking.get("caller_phone")
    if caller:
        msg = (
            f"Hi {booking.get('patient_name', 'there')}! Your appointment at "
            f"{session.clinic_name} is confirmed for {booking.get('preferred_time', 'your requested time')}. "
            "Reply STOP to opt out."
        )
        session.sms_sent = await send_sms(caller, msg)

    return result
