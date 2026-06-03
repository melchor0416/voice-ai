"""Twilio Media Streams WebSocket — Deepgram STT + Cartesia TTS + agent."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.orchestration.call_controller import CallController
from app.orchestration.redis_session import delete_session, save_session
from app.orchestration.session import CallSession
from app.storage.postgres import db_session
from app.storage.repositories import get_clinic_by_twilio_number
from app.telephony.audio import twilio_clear_message, twilio_media_message
from app.voice_pipeline.metrics import TurnMetricsStore, TurnTimings
from app.voice_pipeline.stt import DeepgramStreamingSTT
from app.voice_pipeline.tts import CartesiaTTS

logger = logging.getLogger(__name__)

router = APIRouter(tags=["media-stream"])

# ~20ms of mulaw at 8kHz
MULAW_CHUNK_SIZE = 160


class TwilioMediaStreamSession:
    def __init__(self, websocket: WebSocket) -> None:
        self.ws = websocket
        self.stream_sid: str | None = None
        self.call_sid: str | None = None
        self.caller_phone: str = ""
        self.to_number: str = ""
        self.session: CallSession | None = None
        self._tts = CartesiaTTS()
        self._stt: DeepgramStreamingSTT | None = None
        self._turn_lock = asyncio.Lock()
        self._speaking = False
        self._barge_in = False
        self._closed = False
        self._call_finalized = False
        self._live_refresh_task: asyncio.Task | None = None
        self._last_partial_save = 0.0

    async def _touch_live_session(self) -> None:
        if self.session and not self._closed:
            await save_session(self.session)

    async def _live_refresh_loop(self) -> None:
        try:
            while not self._closed:
                await asyncio.sleep(1)
                await self._touch_live_session()
        except asyncio.CancelledError:
            pass

    def _start_live_refresh(self) -> None:
        if self._live_refresh_task is None:
            self._live_refresh_task = asyncio.create_task(self._live_refresh_loop())

    async def _stop_live_refresh(self) -> None:
        if self._live_refresh_task:
            self._live_refresh_task.cancel()
            try:
                await self._live_refresh_task
            except asyncio.CancelledError:
                pass
            self._live_refresh_task = None

    async def speak(self, text: str) -> float:
        """Stream TTS to Twilio as it is synthesized; return first-audio latency (ms)."""
        if not self.stream_sid or not text.strip():
            return 0.0

        if self.session:
            self.session.structured_output["_live_phase"] = "speaking"
            await self._touch_live_session()

        t0 = time.monotonic()
        first_audio_ms = 0.0
        leftover = b""
        self._speaking = True
        try:
            async for audio in self._tts.stream_mulaw(text):
                if self._barge_in or self._closed:
                    break
                if not first_audio_ms:
                    first_audio_ms = round((time.monotonic() - t0) * 1000, 1)
                buf = leftover + audio
                offset = 0
                while len(buf) - offset >= MULAW_CHUNK_SIZE:
                    if self._barge_in or self._closed:
                        break
                    chunk = buf[offset : offset + MULAW_CHUNK_SIZE]
                    await self.ws.send_text(twilio_media_message(self.stream_sid, chunk))
                    await asyncio.sleep(0.018)
                    offset += MULAW_CHUNK_SIZE
                leftover = buf[offset:]
            if leftover and not self._barge_in and not self._closed:
                await self.ws.send_text(twilio_media_message(self.stream_sid, leftover))
        finally:
            self._speaking = False
            if self._stt:
                self._stt.reset_utterance_clock()
            if self.session and not self._closed:
                self.session.structured_output["_live_phase"] = "listening"
                await self._touch_live_session()
        return first_audio_ms

    async def _synth_full(self, text: str) -> bytes:
        """Synthesize a sentence to complete mulaw audio (cached by Cartesia)."""
        chunks: list[bytes] = []
        try:
            async for audio in self._tts.stream_mulaw(text):
                if self._closed:
                    break
                chunks.append(audio)
        except Exception:
            logger.exception("TTS synthesis failed")
        return b"".join(chunks)

    async def _play(self, audio: bytes) -> float:
        """Stream pre-synthesized mulaw to Twilio in real time; return first-audio ms."""
        if not self.stream_sid or not audio:
            return 0.0
        if self.session:
            self.session.structured_output["_live_phase"] = "speaking"
            await self._touch_live_session()
        t0 = time.monotonic()
        first_audio_ms = 0.0
        self._speaking = True
        try:
            offset = 0
            while offset < len(audio):
                if self._barge_in or self._closed:
                    break
                if not first_audio_ms:
                    first_audio_ms = round((time.monotonic() - t0) * 1000, 1)
                chunk = audio[offset : offset + MULAW_CHUNK_SIZE]
                await self.ws.send_text(twilio_media_message(self.stream_sid, chunk))
                await asyncio.sleep(0.018)
                offset += MULAW_CHUNK_SIZE
        finally:
            self._speaking = False
            if self._stt:
                self._stt.reset_utterance_clock()
            if self.session and not self._closed:
                self.session.structured_output["_live_phase"] = "listening"
                await self._touch_live_session()
        return first_audio_ms

    async def _on_partial_transcript(self, partial: str) -> None:
        """Push in-progress (interim) STT to the live session for the dashboard."""
        if self._closed or not self.session or not partial:
            return
        self.session.structured_output["_live_partial"] = partial
        now = time.monotonic()
        if now - self._last_partial_save < 0.25:
            return
        self._last_partial_save = now
        await self._touch_live_session()

    async def handle_final_transcript(self, text: str, stt_ms: float) -> None:
        if self._closed or not self.session:
            return
        # The full utterance is now known; drop the interim partial.
        self.session.structured_output.pop("_live_partial", None)
        logger.info("Caller: %s", text)
        # Barge-in: caller spoke while the agent was talking.
        if self._speaking and self.stream_sid:
            if len(text.split()) < settings.barge_in_min_words:
                # Short backchannel ("yeah", "mhm") — let the agent keep talking.
                logger.debug("Ignoring backchannel while speaking: %r", text)
                return
            logger.info("Barge-in: caller interrupted agent")
            self._barge_in = True
            await self.ws.send_text(twilio_clear_message(self.stream_sid))
            self._speaking = False

        async with self._turn_lock:
            self._barge_in = False
            try:
                await self._process_caller_turn(text, stt_ms)
            except Exception:
                logger.exception("Turn failed for %r", text)
                if not self._closed and self.stream_sid:
                    await self.speak(
                        "I'm sorry, I had a technical issue. Could you say that again?"
                    )

    async def _process_caller_turn(self, text: str, stt_ms: float) -> None:
        if not self.session:
            return
        async with db_session() as db:
            controller = CallController(db)
            t_start = time.monotonic()
            first_sentence_ms = 0.0
            tts_first_audio_ms = 0.0

            stream = controller.stream_turn(
                self.session, text, caller_phone=self.caller_phone or None
            )

            # the caller is not left in silence while the LLM responds.
            # NOTE: do NOT use asyncio.wait_for here — on timeout it cancels
            # the pending __anext__(), which throws CancelledError into the
            # LLM generator and closes it, so the real reply is lost and the
            # caller only ever hears the filler. Instead, run __anext__() as a
            # task and wait on it without cancelling, so generation survives
            # the filler.
            first_sentence: str | None = None
            first_task = asyncio.ensure_future(stream.__anext__())
            done, _ = await asyncio.wait(
                {first_task}, timeout=settings.thinking_filler_after_ms / 1000
            )
            if first_task not in done:
                if settings.thinking_filler and not self._barge_in and not self._closed:
                    await self.speak(settings.thinking_filler)
            try:
                first_sentence = await first_task
            except StopAsyncIteration:
                first_sentence = None

            if first_sentence is None:
                logger.warning("No LLM/TTS sentence produced for caller: %r", text)
                async for _ in stream:
                    if self._barge_in or self._closed:
                        break
            elif not self._barge_in and not self._closed:
                first_sentence_ms = round((time.monotonic() - t_start) * 1000, 1)
                spoken = [first_sentence]

                t_synth = time.monotonic()
                cur_audio = await self._synth_full(first_sentence)
                if not cur_audio:
                    logger.warning("TTS returned no audio for: %r", first_sentence[:80])
                tts_first_audio_ms = round((time.monotonic() - t_synth) * 1000, 1)

                next_task: asyncio.Future | None = None
                try:
                    async for sentence in stream:
                        if self._barge_in or self._closed:
                            break
                        spoken.append(sentence)
                        next_task = asyncio.ensure_future(self._synth_full(sentence))
                        await self._play(cur_audio)
                        if self._barge_in or self._closed:
                            break
                        cur_audio = await next_task
                        next_task = None
                    if cur_audio and not self._barge_in and not self._closed:
                        await self._play(cur_audio)
                finally:
                    if next_task is not None:
                        next_task.cancel()
                logger.info("Agent: %s", " ".join(spoken))
            else:
                async for _ in stream:
                    if self._barge_in or self._closed:
                        break

            await stream.aclose()

            timings = TurnTimings(
                stt_ms=round(stt_ms, 1),
                llm_ms=first_sentence_ms,
                tts_ms=tts_first_audio_ms,
                e2e_ms=round(stt_ms + first_sentence_ms + tts_first_audio_ms, 1),
            )
            TurnMetricsStore.record(timings)
            self.session.turn_timings.append(timings)
            logger.info(
                "Turn %d timings: stt=%.0fms llm=%.0fms tts=%.0fms e2e=%.0fms",
                self.session.turn_count,
                timings.stt_ms,
                timings.llm_ms,
                timings.tts_ms,
                timings.e2e_ms,
            )

            if self.session.call_db_id:
                from app.storage.repositories import save_turn_metric

                await save_turn_metric(
                    db,
                    self.session.call_db_id,
                    self.session.turn_count,
                    timings.stt_ms,
                    timings.llm_ms,
                    timings.tts_ms,
                    timings.e2e_ms,
                )

            if self.session:
                self.session.structured_output["_live_phase"] = "listening"
                await save_session(self.session)

            done = self.session.sms_sent or self.session.turn_count >= 20
            if done:
                if self._stt:
                    try:
                        await self._stt.close()
                    except Exception:
                        logger.exception("STT close failed on call end")
                    self._stt = None
                await controller.end_call(self.session)
                self._call_finalized = True
                self._closed = True
                await self._stop_live_refresh()

    async def on_start(self, data: dict) -> None:
        start = data.get("start", {})
        self.stream_sid = start.get("streamSid")
        self.call_sid = start.get("callSid")
        custom = start.get("customParameters") or {}
        self.caller_phone = custom.get("caller", "") or custom.get("From", "")
        self.to_number = custom.get("to", "") or custom.get("To", "")

        if not self.call_sid:
            return

        async with db_session() as db:
            clinic = await get_clinic_by_twilio_number(db, self.to_number)
            if not clinic:
                logger.warning("No clinic for to_number=%s", self.to_number)
                return

            agent_cfg = clinic.agent_config.get("receptionist", {}) if clinic.agent_config else {}
            self.session = CallSession(
                call_sid=self.call_sid,
                clinic_id=clinic.id,
                clinic_name=clinic.name,
                clinic_hours=clinic.hours or "",
                clinic_address=clinic.address or "",
                greeting=agent_cfg.get("greeting", ""),
            )
            self.session.structured_output["caller_phone"] = self.caller_phone

            controller = CallController(db)
            greeting = await controller.start_inbound_call(self.session, twilio_call_sid=self.call_sid)
            logger.info(
                "Call %s started (clinic=%s, from=%s)",
                self.call_sid, clinic.name, self.caller_phone or "?",
            )
            self.session.structured_output["_live_phase"] = "speaking"
            await save_session(self.session)
            self._start_live_refresh()
            logger.info("Agent (greeting): %s", greeting)
            await self.speak(greeting)

        self._stt = DeepgramStreamingSTT(
            self.handle_final_transcript, on_interim=self._on_partial_transcript
        )
        await self._stt.start()
        if self.session:
            self.session.structured_output["_live_phase"] = "listening"
            await save_session(self.session)

    async def on_media(self, data: dict) -> None:
        # Keep feeding STT even while speaking so the caller can barge in.
        # Twilio's inbound track is caller-only, so there is no agent echo.
        if self._closed or not self._stt:
            return
        payload = data.get("media", {}).get("payload")
        if not payload:
            return
        await self._stt.send_audio(base64.b64decode(payload))

    async def on_stop(self) -> None:
        self._closed = True
        await self._stop_live_refresh()
        if self._stt:
            try:
                await self._stt.close()
            except Exception:
                logger.exception("STT close failed on stream stop")
            self._stt = None
        if self._call_finalized:
            return
        if self.session and self.session.call_db_id:
            async with db_session() as db:
                controller = CallController(db)
                await controller.end_call(self.session)
                self._call_finalized = True
        elif self.call_sid:
            await delete_session(self.call_sid)


@router.websocket("/ws/twilio/media")
async def twilio_media_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    handler = TwilioMediaStreamSession(websocket)
    try:
        while not handler._closed:
            try:
                raw = await websocket.receive_text()
            except (WebSocketDisconnect, RuntimeError):
                break
            data = json.loads(raw)
            event = data.get("event")
            if event == "connected":
                continue
            if event == "start":
                await handler.on_start(data)
            elif event == "media":
                await handler.on_media(data)
            elif event == "stop":
                await handler.on_stop()
                break
    except WebSocketDisconnect:
        await handler.on_stop()
    except Exception:
        logger.exception("Media stream error")
        await handler.on_stop()
