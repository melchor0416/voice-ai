from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

from app.orchestration.session import CallSession
from app.voice_pipeline.metrics import TurnTimings


class AgentTurnResult:
    def __init__(
        self,
        text: str,
        *,
        llm_used: bool = False,
        structured_output: dict | None = None,
        book_appointment: dict | None = None,
    ):
        self.text = text
        self.llm_used = llm_used
        self.structured_output = structured_output or {}
        self.book_appointment = book_appointment


AgentHandler = Callable[[str], Awaitable[AgentTurnResult]]


class VoicePipeline:
    """STT → Agent → TTS timing wrapper. Pass stt_ms/tts_ms from streaming pipeline."""

    async def run_turn(
        self,
        user_text: str,
        *,
        agent_handler: AgentHandler,
        stt_ms: float | None = None,
        tts_ms: float | None = None,
    ) -> tuple[TurnTimings, AgentTurnResult]:
        t0 = time.monotonic()

        # Streaming passes pre-measured stt_ms; LLM is wall-clock from handler only.
        llm_start = time.monotonic()
        response = await agent_handler(user_text)
        measured_llm = (time.monotonic() - llm_start) * 1000

        measured_stt = stt_ms if stt_ms is not None else (time.monotonic() - t0) * 1000
        measured_tts = tts_ms if tts_ms is not None else 0.0
        e2e = measured_stt + measured_llm + measured_tts

        timings = TurnTimings(
            stt_ms=round(measured_stt, 1),
            llm_ms=round(measured_llm, 1),
            tts_ms=round(measured_tts, 1),
            e2e_ms=round(e2e, 1),
        )
        return timings, response
