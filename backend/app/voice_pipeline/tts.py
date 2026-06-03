from __future__ import annotations

import base64
import json
import logging
import time
from collections.abc import AsyncIterator

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

CARTESIA_BYTES_URL = "https://api.cartesia.ai/tts/bytes"
CARTESIA_SSE_URL = "https://api.cartesia.ai/tts/sse"
CARTESIA_VERSION = "2024-06-10"
# Default voice — override with CARTESIA_VOICE_ID in .env
DEFAULT_VOICE_ID = "f786b574-daa5-4673-aa0c-cbe3e8534c02"

# Cache short, frequently-repeated phrases (greetings, confirmations) as full mulaw.
_PHRASE_CACHE_MAX_CHARS = 90
_PHRASE_CACHE_MAX_ENTRIES = 64


class CartesiaTTS:
    """Streaming telephony TTS (mulaw/8kHz) via Cartesia SSE, with phrase cache.

    A single shared httpx client is reused across calls to avoid per-utterance
    TLS handshakes. ``stream_mulaw`` yields audio chunks as they arrive so the
    caller can begin playback at first-audio latency instead of waiting for the
    whole file.
    """

    _client: httpx.AsyncClient | None = None
    _cache: dict[str, bytes] = {}

    @classmethod
    def _get_client(cls) -> httpx.AsyncClient:
        if cls._client is None or cls._client.is_closed:
            cls._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=5.0),
                limits=httpx.Limits(max_keepalive_connections=8, keepalive_expiry=60.0),
            )
        return cls._client

    @classmethod
    async def aclose(cls) -> None:
        if cls._client is not None and not cls._client.is_closed:
            await cls._client.aclose()
        cls._client = None

    def _payload(self, text: str) -> dict:
        return {
            "model_id": settings.cartesia_model_id,
            "transcript": text,
            "voice": {"mode": "id", "id": settings.cartesia_voice_id or DEFAULT_VOICE_ID},
            "output_format": {
                "container": "raw",
                "encoding": "pcm_mulaw",
                "sample_rate": 8000,
            },
        }

    def _headers(self) -> dict:
        return {
            "X-API-Key": settings.cartesia_api_key,
            "Cartesia-Version": CARTESIA_VERSION,
            "Content-Type": "application/json",
        }

    def _cache_put(self, key: str, audio: bytes) -> None:
        if len(key) > _PHRASE_CACHE_MAX_CHARS or not audio:
            return
        if len(self._cache) >= _PHRASE_CACHE_MAX_ENTRIES:
            # Drop oldest entry (insertion-ordered dict).
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = audio

    async def stream_mulaw(self, text: str) -> AsyncIterator[bytes]:
        """Yield raw mulaw/8kHz audio chunks as Cartesia produces them."""
        if not settings.cartesia_api_key:
            raise RuntimeError("CARTESIA_API_KEY is required for streaming TTS")
        key = text.strip()
        if not key:
            return

        cached = self._cache.get(key)
        if cached is not None:
            yield cached
            return

        client = self._get_client()
        buf = bytearray()
        try:
            async with client.stream(
                "POST", CARTESIA_SSE_URL, json=self._payload(text), headers=self._headers()
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    if line.startswith("data:"):
                        line = line[5:].strip()
                    if not line or line == "[DONE]":
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    etype = event.get("type")
                    if etype == "chunk" and event.get("data"):
                        audio = base64.b64decode(event["data"])
                        if audio:
                            buf.extend(audio)
                            yield audio
                    elif etype in ("done", "error"):
                        if etype == "error":
                            logger.warning("Cartesia stream error: %s", event.get("error"))
                        break
        except httpx.HTTPError:
            logger.exception("Cartesia SSE failed; falling back to batch synthesis")
            audio, _ = await self.synthesize_mulaw(text)
            if audio:
                buf.extend(audio)
                yield audio

        self._cache_put(key, bytes(buf))

    async def synthesize_mulaw(self, text: str) -> tuple[bytes, float]:
        """Batch synthesis — returns full audio and time-to-complete in ms."""
        if not settings.cartesia_api_key:
            raise RuntimeError("CARTESIA_API_KEY is required for streaming TTS")
        if not text.strip():
            return b"", 0.0

        key = text.strip()
        cached = self._cache.get(key)
        if cached is not None:
            return cached, 0.0

        t0 = time.monotonic()
        client = self._get_client()
        resp = await client.post(
            CARTESIA_BYTES_URL, json=self._payload(text), headers=self._headers()
        )
        resp.raise_for_status()
        audio = resp.content
        tts_ms = round((time.monotonic() - t0) * 1000, 1)
        self._cache_put(key, audio)
        return audio, tts_ms
