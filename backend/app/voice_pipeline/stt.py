from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveOptions,
    LiveTranscriptionEvents,
)

from app.config import settings

logger = logging.getLogger(__name__)

OnFinalTranscript = Callable[[str, float], Awaitable[None]]
OnInterimTranscript = Callable[[str], Awaitable[None]]


class DeepgramStreamingSTT:
    """Stream mulaw/8kHz audio to Deepgram; invoke callback on finalized utterances.

    Built-in KeepAlive (enabled via client options) prevents idle disconnects
    during silence, and an unexpected close triggers a bounded reconnect so the
    agent does not go deaf mid-call.
    """

    MAX_RECONNECTS = 3

    def __init__(
        self,
        on_final: OnFinalTranscript,
        on_interim: OnInterimTranscript | None = None,
    ) -> None:
        self._on_final = on_final
        self._on_interim = on_interim
        self._client: DeepgramClient | None = None
        self._connection = None
        self._speech_started_at: float | None = None
        self._pending_text = ""
        self._intentional_close = False
        self._reconnecting = False
        self._reconnects = 0

    def _build_options(self) -> LiveOptions:
        # Deepgram requires utterance_end_ms >= 1000; lower values are rejected
        # with an HTTP 400 during the WebSocket handshake.
        utterance_end_ms = max(1000, settings.deepgram_utterance_end_ms)
        return LiveOptions(
            model=settings.deepgram_model,
            encoding="mulaw",
            sample_rate=8000,
            channels=1,
            interim_results=True,
            utterance_end_ms=str(utterance_end_ms),
            endpointing=settings.deepgram_endpointing_ms,
            punctuate=True,
            smart_format=True,
        )

    async def start(self) -> None:
        if not settings.deepgram_api_key:
            raise RuntimeError("DEEPGRAM_API_KEY is required for streaming STT")
        # keepalive=true makes the SDK send periodic KeepAlive frames during silence.
        config = DeepgramClientOptions(options={"keepalive": "true"})
        self._client = DeepgramClient(settings.deepgram_api_key, config)
        await self._open()

    async def _open(self) -> None:
        assert self._client is not None
        self._connection = self._client.listen.asyncwebsocket.v("1")
        self._connection.on(LiveTranscriptionEvents.Transcript, self._on_transcript)
        self._connection.on(LiveTranscriptionEvents.UtteranceEnd, self._on_utterance_end)
        self._connection.on(LiveTranscriptionEvents.SpeechStarted, self._on_speech_started)
        self._connection.on(LiveTranscriptionEvents.Error, self._on_error)
        self._connection.on(LiveTranscriptionEvents.Close, self._on_close)
        self._connection.on(LiveTranscriptionEvents.Unhandled, self._on_unhandled)

        started = await self._connection.start(self._build_options())
        if not started:
            raise RuntimeError("Deepgram live transcription failed to start")

    async def _on_transcript(self, _conn, result=None, **kwargs) -> None:
        if result is None:
            return
        try:
            alt = result.channel.alternatives[0]
        except (AttributeError, IndexError):
            return
        text = (alt.transcript or "").strip()
        if not text:
            return
        if self._speech_started_at is None:
            self._speech_started_at = time.monotonic()
        # Deepgram emits several is_final segments per utterance; accumulate them
        # so a long sentence is not truncated to its last fragment.
        #
        # We deliberately do NOT flush on speech_final: it fires after only a
        # short endpointing pause, which splits a caller who pauses mid-thought
        # ("My name is X." <pause> "My DOB is Y.") into two turns and makes the
        # agent reply in between. We flush only on UtteranceEnd (driven by
        # utterance_end_ms), so brief pauses keep the whole turn intact.
        if result.is_final:
            self._pending_text = f"{self._pending_text} {text}".strip() if self._pending_text else text
        # Surface a live partial (accumulated finals + current interim) so the
        # dashboard can show speech as it is recognized, before the utterance ends.
        if self._on_interim:
            live_text = (
                f"{self._pending_text} {text}".strip()
                if not result.is_final and self._pending_text
                else (self._pending_text or text)
            )
            if live_text:
                logger.debug("STT interim: %r", live_text)
                await self._on_interim(live_text)

    async def _flush_pending(self) -> None:
        """Emit the accumulated utterance as a finalized transcript, if any."""
        if not self._pending_text:
            return
        stt_ms = (
            round((time.monotonic() - self._speech_started_at) * 1000, 1)
            if self._speech_started_at
            else 0.0
        )
        pending = self._pending_text
        self._pending_text = ""
        self._speech_started_at = None
        logger.info("STT final (%.0fms): %r", stt_ms, pending)

        async def _run_final() -> None:
            try:
                await self._on_final(pending, stt_ms)
            except Exception:
                logger.exception("on_final handler failed for %r", pending)

        task = asyncio.create_task(_run_final())
        task.add_done_callback(self._log_final_task_result)

    async def _on_utterance_end(self, _conn, utterance_end=None, **kwargs) -> None:
        # Fallback flush: speech_final is not always emitted for continuous
        # speech, but UtteranceEnd (driven by utterance_end_ms) reliably fires
        # once the caller pauses.
        await self._flush_pending()

    @staticmethod
    def _log_final_task_result(task: asyncio.Task) -> None:
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.error("on_final task raised: %s", exc, exc_info=exc)

    async def _on_speech_started(self, _conn, speech_started=None, **kwargs) -> None:
        self._speech_started_at = time.monotonic()

    async def _on_error(self, _conn, error=None, **kwargs) -> None:
        logger.warning("Deepgram STT error: %s", error)

    async def _on_unhandled(self, _conn, unhandled=None, **kwargs) -> None:
        logger.debug("Deepgram STT unhandled message: %s", unhandled)

    async def _on_close(self, _conn, close=None, **kwargs) -> None:
        if self._intentional_close:
            return
        if self._reconnecting or self._reconnects >= self.MAX_RECONNECTS:
            if self._reconnects >= self.MAX_RECONNECTS:
                logger.error("Deepgram STT closed; max reconnects reached")
            return
        self._reconnecting = True
        self._reconnects += 1
        logger.warning("Deepgram STT closed unexpectedly; reconnecting (%d)", self._reconnects)
        try:
            await self._open()
        except Exception:
            logger.exception("Deepgram STT reconnect failed")
        finally:
            self._reconnecting = False

    def reset_utterance_clock(self) -> None:
        """Reset only the STT timing clock after agent TTS.

        We intentionally do NOT clear ``_pending_text`` here: the Twilio inbound
        track is caller-only (no agent echo), so any finalized text already
        buffered is genuine caller speech that overlapped the agent's reply.
        Dropping it truncated callers mid-sentence.
        """
        self._speech_started_at = None

    async def send_audio(self, mulaw_chunk: bytes) -> None:
        if self._connection and mulaw_chunk:
            try:
                await self._connection.send(mulaw_chunk)
            except Exception:
                logger.debug("Deepgram send failed (connection may be reconnecting)")

    async def close(self) -> None:
        self._intentional_close = True
        conn = self._connection
        self._connection = None
        if not conn:
            return
        try:
            await asyncio.wait_for(conn.finish(), timeout=3.0)
        except (RecursionError, asyncio.TimeoutError, Exception):
            logger.warning("Deepgram finish() failed; forcing websocket exit", exc_info=True)
            # If start() never completed the handshake, the SDK never set up its
            # socket attributes, so _signal_exit() would raise AttributeError.
            if getattr(conn, "_socket", None) is not None:
                try:
                    await conn._signal_exit()
                except Exception:
                    pass
