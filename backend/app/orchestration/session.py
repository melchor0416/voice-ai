from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from app.voice_pipeline.metrics import TurnTimings


@dataclass
class CallSession:
    call_sid: str
    clinic_id: uuid.UUID
    clinic_name: str
    clinic_hours: str = ""
    clinic_address: str = ""
    greeting: str = ""
    call_db_id: uuid.UUID | None = None
    history: list[dict[str, str]] = field(default_factory=list)
    transcript_lines: list[str] = field(default_factory=list)
    turn_count: int = 0
    llm_calls: int = 0
    structured_output: dict[str, Any] = field(default_factory=dict)
    sms_sent: bool = False
    started_at: float = 0.0
    last_activity_at: float = 0.0
    tts_chars: int = 0
    turn_timings: list[TurnTimings] = field(default_factory=list)

    def append_turn(self, role: str, text: str) -> None:
        self.history.append({"role": role, "content": text})
        label = "Patient" if role == "user" else "AI"
        self.transcript_lines.append(f"{label}: {text}")
        if role == "assistant":
            # Assistant text is synthesized to speech — track for TTS cost.
            self.tts_chars += len(text or "")

    @property
    def full_transcript(self) -> str:
        return "\n".join(self.transcript_lines)

    def to_redis(self) -> str:
        last_turn = None
        if self.turn_timings:
            t = self.turn_timings[-1]
            last_turn = {
                "turn": self.turn_count,
                "stt_ms": t.stt_ms,
                "llm_ms": t.llm_ms,
                "tts_ms": t.tts_ms,
                "e2e_ms": t.e2e_ms,
            }
        return json.dumps(
            {
                "call_sid": self.call_sid,
                "clinic_id": str(self.clinic_id),
                "clinic_name": self.clinic_name,
                "clinic_hours": self.clinic_hours,
                "clinic_address": self.clinic_address,
                "greeting": self.greeting,
                "call_db_id": str(self.call_db_id) if self.call_db_id else None,
                "history": self.history,
                "transcript_lines": self.transcript_lines,
                "turn_count": self.turn_count,
                "llm_calls": self.llm_calls,
                "structured_output": self.structured_output,
                "sms_sent": self.sms_sent,
                "started_at": self.started_at,
                "last_activity_at": self.last_activity_at,
                "tts_chars": self.tts_chars,
                "last_turn": last_turn,
                "phase": self.structured_output.get("_live_phase", "listening"),
            }
        )

    @classmethod
    def from_redis(cls, raw: str) -> CallSession:
        data = json.loads(raw)
        return cls(
            call_sid=data["call_sid"],
            clinic_id=uuid.UUID(data["clinic_id"]),
            clinic_name=data.get("clinic_name", ""),
            clinic_hours=data.get("clinic_hours", ""),
            clinic_address=data.get("clinic_address", ""),
            greeting=data.get("greeting", ""),
            call_db_id=uuid.UUID(data["call_db_id"]) if data.get("call_db_id") else None,
            history=data.get("history", []),
            transcript_lines=data.get("transcript_lines", []),
            turn_count=data.get("turn_count", 0),
            llm_calls=data.get("llm_calls", 0),
            structured_output=data.get("structured_output", {}),
            sms_sent=data.get("sms_sent", False),
            started_at=float(data.get("started_at") or 0),
            last_activity_at=float(data.get("last_activity_at") or 0),
            tts_chars=int(data.get("tts_chars") or 0),
        )
