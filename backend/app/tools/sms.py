from __future__ import annotations

import asyncio

import structlog
from twilio.rest import Client

from app.config import settings

log = structlog.get_logger()


def _send_sms_blocking(to_number: str, body: str) -> None:
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    client.messages.create(
        body=body,
        from_=settings.twilio_phone_number,
        to=to_number,
    )


async def send_sms(to_number: str, body: str) -> bool:
    if settings.dev_sms_mock:
        log.info("sms_mock_sent", to=to_number, body=body[:80])
        return True

    if not all([settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_phone_number]):
        log.warning("sms_skipped_missing_twilio_config", to=to_number)
        return False

    try:
        # Twilio's REST client is synchronous — run it off the event loop so a
        # live call's audio pipeline never blocks on the HTTP round-trip.
        await asyncio.to_thread(_send_sms_blocking, to_number, body)
    except Exception:
        log.exception("sms_send_failed", to=to_number)
        return False

    log.info("sms_sent", to=to_number)
    return True
