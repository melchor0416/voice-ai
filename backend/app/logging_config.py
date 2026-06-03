"""Logging setup: readable pipeline logs + quiet dashboard polling access logs."""

from __future__ import annotations

import logging

# High-frequency dashboard polling endpoints whose uvicorn access logs would
# otherwise flood the console twice a second.
_NOISY_ACCESS_PATHS = (
    "/api/dashboard/live",
    "/api/dashboard/kpi",
)


class _AccessLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        return not any(path in message for path in _NOISY_ACCESS_PATHS)


def configure_logging(level: str = "INFO") -> None:
    """Idempotently configure root logging and quiet noisy access logs.

    Safe to call multiple times (e.g. at import and again on startup after
    uvicorn installs its own logging config).
    """
    log_level = getattr(logging, level.upper(), logging.INFO)

    root = logging.getLogger()
    if not any(getattr(h, "_voiceai", False) for h in root.handlers):
        handler = logging.StreamHandler()
        handler._voiceai = True  # type: ignore[attr-defined]
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-7s %(name)s | %(message)s", "%H:%M:%S")
        )
        root.addHandler(handler)
    root.setLevel(log_level)
    logging.getLogger("app").setLevel(log_level)

    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _AccessLogFilter) for f in access.filters):
        access.addFilter(_AccessLogFilter())

    # Per-request httpx lines (one per LLM/TTS call) clutter the pipeline view;
    # our own logs already cover the conversation.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # The Deepgram SDK logs "tasks cancelled error" at ERROR when we close the
    # websocket at end of call — it is benign teardown noise.
    logging.getLogger("deepgram.clients.listen.v1.websocket.async_client").setLevel(
        logging.CRITICAL
    )
