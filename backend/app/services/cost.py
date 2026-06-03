"""Per-call cost model — mirrors calculate_call_cost in the architecture spec."""

from __future__ import annotations

from app.config import settings


def calculate_call_cost(
    *,
    duration_s: int,
    llm_calls: int,
    tts_chars: int,
    direction: str = "inbound",
    active_speech_s: int | None = None,
) -> float:
    """Estimate the USD cost of a call from its component usage.

    STT is billed on audio streamed; we approximate ``active_speech_s`` with the
    call duration when a measured value is not available (continuous streaming).
    """
    minutes = max(0.0, duration_s) / 60.0
    speech_minutes = (active_speech_s if active_speech_s is not None else duration_s) / 60.0

    telephony_rate = (
        settings.cost_twilio_outbound_per_min
        if direction == "outbound"
        else settings.cost_twilio_inbound_per_min
    )
    telephony = minutes * telephony_rate
    stt = max(0.0, speech_minutes) * settings.cost_stt_per_min
    llm = max(0, llm_calls) * settings.cost_llm_per_call
    tts = max(0, tts_chars) * settings.cost_tts_per_char
    return round(telephony + stt + llm + tts, 6)
