from __future__ import annotations

from xml.sax.saxutils import escape

from app.config import settings


def voice_gather(action_url: str, prompt: str, *, timeout: int = 5) -> str:
    safe = escape(prompt)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Gather input="speech" action="{action_url}" method="POST" speechTimeout="auto" timeout="{timeout}">
    <Say voice="Polly.Joanna">{safe}</Say>
  </Gather>
  <Say voice="Polly.Joanna">I did not hear anything. Goodbye.</Say>
  <Hangup/>
</Response>"""


def say_and_hangup(message: str) -> str:
    safe = escape(message)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say voice="Polly.Joanna">{safe}</Say>
  <Hangup/>
</Response>"""


def webhook_url(path: str) -> str:
    base = settings.public_base_url.rstrip("/")
    return f"{base}{path}"


def media_stream_ws_url() -> str:
    base = settings.public_base_url.rstrip("/")
    if base.startswith("https://"):
        return base.replace("https://", "wss://", 1) + "/ws/twilio/media"
    if base.startswith("http://"):
        return base.replace("http://", "ws://", 1) + "/ws/twilio/media"
    return f"wss://{base}/ws/twilio/media"


def voice_connect_stream(stream_url: str, parameters: dict[str, str] | None = None) -> str:
    """Bidirectional Media Stream — Deepgram STT + Cartesia TTS on our server."""
    params_xml = ""
    for name, value in (parameters or {}).items():
        params_xml += f'<Parameter name="{escape(name)}" value="{escape(value)}"/>'
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <Stream url="{escape(stream_url)}">
      {params_xml}
    </Stream>
  </Connect>
</Response>"""
