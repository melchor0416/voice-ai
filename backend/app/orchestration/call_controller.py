from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.receptionist import ReceptionistAgent
from app.orchestration.redis_session import delete_session, save_session
from app.orchestration.session import CallSession
from app.services.cost import calculate_call_cost
from app.services.kpi import percentile
from app.storage.repositories import create_call, finalize_call, get_call, save_turn_metric
from app.tools.scheduler import book_appointment_and_notify
from app.voice_pipeline.metrics import TurnMetricsStore, TurnTimings
from app.voice_pipeline.pipeline import VoicePipeline


class CallController:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.pipeline = VoicePipeline()

    async def start_inbound_call(self, session: CallSession, *, twilio_call_sid: str) -> str:
        call = await create_call(
            self.db,
            clinic_id=session.clinic_id,
            twilio_call_sid=twilio_call_sid,
        )
        session.call_db_id = call.id
        session.started_at = time.monotonic()
        greeting = session.greeting or f"Thank you for calling {session.clinic_name}. How can I help you today?"
        session.append_turn("assistant", greeting)
        return greeting

    async def process_turn(
        self,
        session: CallSession,
        user_text: str,
        *,
        caller_phone: str | None = None,
        stt_ms: float | None = None,
        tts_ms: float | None = None,
    ) -> str:
        reply, _ = await self.process_turn_with_timings(
            session,
            user_text,
            caller_phone=caller_phone,
            stt_ms=stt_ms,
            tts_ms=tts_ms,
        )
        return reply

    async def process_turn_with_timings(
        self,
        session: CallSession,
        user_text: str,
        *,
        caller_phone: str | None = None,
        stt_ms: float | None = None,
        tts_ms: float | None = None,
        persist_metrics: bool = True,
    ) -> tuple[str, TurnTimings]:
        session.append_turn("user", user_text)
        session.structured_output["_live_phase"] = "thinking"
        await save_session(session)
        agent = ReceptionistAgent(session)

        async def handler(text: str):
            result = await agent.handle_turn(text)
            if result.book_appointment and caller_phone:
                result.book_appointment["caller_phone"] = caller_phone
            return result

        timings, response = await self.pipeline.run_turn(
            user_text,
            agent_handler=handler,
            stt_ms=stt_ms,
            tts_ms=tts_ms,
        )

        TurnMetricsStore.record(timings)
        session.turn_timings.append(timings)
        session.turn_count += 1

        if persist_metrics and session.call_db_id:
            await save_turn_metric(
                self.db,
                session.call_db_id,
                session.turn_count,
                timings.stt_ms,
                timings.llm_ms,
                timings.tts_ms,
                timings.e2e_ms,
            )

        session.append_turn("assistant", response.text)
        session.structured_output["_live_phase"] = "speaking"
        await save_session(session)
        if response.structured_output:
            session.structured_output.update(response.structured_output)
        if response.llm_used:
            session.llm_calls += 1

        if response.book_appointment:
            await book_appointment_and_notify(self.db, session, response.book_appointment)

        return response.text, timings

    async def stream_turn(
        self,
        session: CallSession,
        user_text: str,
        *,
        caller_phone: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream a turn's reply as speakable sentences.

        Handles session bookkeeping (turn count, transcript, structured output,
        booking) when the stream completes. Latency metrics are owned by the
        caller, since LLM and TTS overlap in the streaming path.
        """
        session.append_turn("user", user_text)
        session.structured_output["_live_phase"] = "thinking"
        await save_session(session)

        agent = ReceptionistAgent(session)
        async for sentence in agent.stream_turn(user_text):
            yield sentence

        session.turn_count += 1
        session.append_turn("assistant", agent.full_text)
        if agent.structured_output:
            session.structured_output.update(agent.structured_output)
        if agent.llm_used:
            session.llm_calls += 1

        book = agent.book_appointment
        if book:
            if caller_phone:
                book["caller_phone"] = caller_phone
            await book_appointment_and_notify(self.db, session, book)

        session.structured_output["_live_phase"] = "speaking"
        await save_session(session)

    async def end_call(self, session: CallSession) -> None:
        if not session.call_db_id:
            return

        duration_s = max(1, int(time.monotonic() - session.started_at)) if session.started_at else 0
        # Per-call p95 from this call's own turns — worker-safe (no global state).
        call_e2e = [t.e2e_ms for t in session.turn_timings]
        p95 = percentile(call_e2e, 0.95)
        call = await get_call(self.db, session.call_db_id)
        if call.status == "completed":
            await delete_session(session.call_sid)
            return

        cost_usd = calculate_call_cost(
            duration_s=duration_s,
            llm_calls=session.llm_calls,
            tts_chars=session.tts_chars,
            direction=getattr(call, "direction", "inbound") or "inbound",
        )

        await finalize_call(
            self.db,
            call,
            transcript=session.full_transcript,
            structured_output=session.structured_output or None,
            duration_s=duration_s,
            sms_sent=session.sms_sent,
            llm_calls=session.llm_calls,
            latency_p95_ms=int(p95) if p95 else None,
            cost_usd=cost_usd,
        )
        await delete_session(session.call_sid)
