from __future__ import annotations

import base64
import json


def mulaw_payload_b64(audio: bytes) -> str:
    return base64.b64encode(audio).decode("ascii")


def twilio_media_message(stream_sid: str, mulaw_audio: bytes) -> str:
    return json.dumps(
        {
            "event": "media",
            "streamSid": stream_sid,
            "media": {"payload": mulaw_payload_b64(mulaw_audio)},
        }
    )


def twilio_clear_message(stream_sid: str) -> str:
    return json.dumps({"event": "clear", "streamSid": stream_sid})
