from __future__ import annotations

import json
import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.orchestration.session import CallSession
from app.storage.redis_client import get_redis
from app.storage.repositories import get_call_by_sid

SESSION_TTL = 4 * 60 * 60  # 4 hours
# Greeting-only sessions (no gather yet) — likely abandoned if idle this long
IDLE_GREETING_SEC = 120
# Sessions with at least one turn — allow longer pauses between utterances
IDLE_IN_CALL_SEC = 15 * 60
# Stuck mid-turn (crash / test artifact) — thinking/speaking with no heartbeat
STUCK_PHASE_SEC = 45


def _key(call_sid: str) -> str:
    return f"call_session:{call_sid}"


async def save_session(session: CallSession) -> None:
    session.last_activity_at = time.time()
    redis = get_redis()
    await redis.set(_key(session.call_sid), session.to_redis(), ex=SESSION_TTL)


async def load_session(call_sid: str) -> CallSession | None:
    redis = get_redis()
    raw = await redis.get(_key(call_sid))
    if not raw:
        return None
    return CallSession.from_redis(raw)


async def delete_session(call_sid: str) -> None:
    redis = get_redis()
    await redis.delete(_key(call_sid))


def _is_test_or_orphan_sid(call_sid: str) -> bool:
    """SIM_* and other non-Twilio keys should never appear as live calls."""
    upper = call_sid.upper()
    if upper.startswith("SIM_"):
        return True
    if upper.startswith("CA_DEMO") or upper.startswith("CA_TEST"):
        return True
    # Real Twilio SIDs are CA + 32 hex chars (34 total)
    if call_sid.startswith("CA") and len(call_sid) == 34:
        return False
    return True


def _session_is_stale(data: dict) -> bool:
    last = float(data.get("last_activity_at") or 0)
    if not last:
        # Legacy keys from before activity tracking — treat as ended
        return True
    idle_sec = time.time() - last
    turn_count = int(data.get("turn_count") or 0)
    phase = data.get("phase") or data.get("structured_output", {}).get("_live_phase", "listening")
    if phase in ("thinking", "speaking") and idle_sec > STUCK_PHASE_SEC:
        return True
    limit = IDLE_IN_CALL_SEC if turn_count > 0 else IDLE_GREETING_SEC
    return idle_sec > limit


def _to_live_dict(data: dict) -> dict:
    structured = dict(data.get("structured_output") or {})
    structured.pop("_live_phase", None)
    live_partial = structured.pop("_live_partial", None)
    return {
        "call_sid": data.get("call_sid"),
        "clinic_name": data.get("clinic_name"),
        "turn_count": data.get("turn_count", 0),
        "llm_calls": data.get("llm_calls", 0),
        "sms_sent": data.get("sms_sent", False),
        "transcript_lines": data.get("transcript_lines", [])[-8:],
        "live_partial": live_partial,
        "structured_output": structured,
        "last_turn": data.get("last_turn"),
        "phase": data.get("phase", "listening"),
        "last_activity_at": data.get("last_activity_at"),
    }


async def list_active_sessions(db: AsyncSession | None = None) -> list[dict]:
    redis = get_redis()
    keys = await redis.keys("call_session:*")
    sessions: list[dict] = []
    for key in keys:
        raw = await redis.get(key)
        if not raw:
            continue
        data = json.loads(raw)
        call_sid = data.get("call_sid")
        if not call_sid:
            continue

        if _is_test_or_orphan_sid(call_sid):
            await delete_session(call_sid)
            continue

        # Real calls always get a Postgres row before the first Redis write.
        if not data.get("call_db_id"):
            await delete_session(call_sid)
            continue

        if db is not None:
            call = await get_call_by_sid(db, call_sid)
            if call is None:
                await delete_session(call_sid)
                continue
            if call.status != "active":
                await delete_session(call_sid)
                continue

        if _session_is_stale(data):
            await delete_session(call_sid)
            continue

        sessions.append(_to_live_dict(data))
    return sessions
