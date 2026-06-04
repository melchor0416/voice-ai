from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import anthropic

from app.config import settings
from app.orchestration.session import CallSession
from app.voice_pipeline.pipeline import AgentTurnResult

# Sentence boundary: punctuation followed by whitespace or end-of-buffer.
_SENTENCE_END = re.compile(r"[.!?](?:\s+|$)")
# Phone replies are short; 8 chars blocked "Hello?" / "Yes." from streaming TTS.
_MIN_SENTENCE_CHARS = 4

# Date of birth: MM/DD/YYYY (or with dashes), e.g. "01/05/1990".
_DOB_SLASH_RE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-](?:19|20)\d{2}\b")
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
# Real visit reasons (a generic utterance must not count as a reason).
_REASONS = (
    "cleaning", "exam", "check-up", "checkup", "check up", "filling", "whitening",
    "toothache", "tooth ache", "tooth pain", "crown", "root canal", "consultation",
    "emergency", "extraction", "braces", "denture", "implant", "x-ray", "pain",
)
# Clear confirmations the caller gives when the agent reads back the details.
_AFFIRMATIONS = (
    "yes", "yeah", "yep", "yup", "correct", "that's right", "thats right",
    "sounds good", "confirm", "go ahead", "please do", "absolutely", "perfect",
)


def _drain_sentences(buffer: str) -> tuple[list[str], str]:
    """Split off complete sentences from a streaming buffer.

    Returns (complete_sentences, remainder). Short fragments are kept in the
    remainder so abbreviations like "Dr." don't trigger premature playback.
    """
    sentences: list[str] = []
    last = 0
    for match in _SENTENCE_END.finditer(buffer):
        end = match.end()
        segment = buffer[last:end].strip()
        if len(segment) >= _MIN_SENTENCE_CHARS:
            sentences.append(segment)
            last = end
    return sentences, buffer[last:]


logger = logging.getLogger(__name__)

_anthropic_client: anthropic.AsyncAnthropic | None = None
_LLM_STREAM_TIMEOUT_S = 45.0


def _get_anthropic_client() -> anthropic.AsyncAnthropic:
    """Reuse one client process-wide so the HTTP/2 pool stays warm across turns."""
    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key or None)
    return _anthropic_client


@dataclass
class ReceptionistContext:
    clinic_name: str
    hours: str
    address: str


class ReceptionistAgent:
    OUTPUT_FIELDS = (
        "patient_name",
        "dob",
        "reason",
        "appointment_requested",
        "preferred_time",
        "insurance_name",
    )

    def __init__(self, session: CallSession):
        self.session = session
        self.client = _get_anthropic_client()
        # Populated by stream_turn() once the stream is exhausted.
        self.full_text: str = ""
        self.llm_used: bool = False
        self.structured_output: dict[str, Any] = {}
        self.book_appointment: dict | None = None

    async def stream_turn(self, transcript: str) -> AsyncIterator[str]:
        """Yield the reply as speakable sentences as the LLM produces them.

        Deterministic and no-key replies are yielded as a single chunk. Final
        metadata (full_text, llm_used, structured_output, book_appointment) is
        available on the instance after the generator is exhausted.
        """
        structured = self._extract_structured(transcript, "")
        self.session.structured_output.update(structured)
        self.structured_output = structured
        self.llm_used = False
        self.book_appointment = None
        self.full_text = ""

        deterministic = self._try_deterministic(transcript)
        if deterministic:
            self.full_text = deterministic.text
            yield deterministic.text
            return

        if not settings.anthropic_api_key:
            merged = self.session.structured_output
            book = self._booking_payload(merged, transcript)
            self.book_appointment = book
            text = (
                "Perfect, I've noted your appointment request."
                if book
                else "I'd be happy to help you schedule. May I have your name and preferred day?"
            )
            self.full_text = text
            yield text
            return

        system = self._system_prompt()
        messages = self._recent_messages(transcript)

        buffer = ""
        full = ""
        try:
            async with asyncio.timeout(_LLM_STREAM_TIMEOUT_S):
                async with self.client.messages.stream(
                    model=settings.llm_realtime_model,
                    max_tokens=300,
                    system=system,
                    messages=messages,
                ) as stream:
                    async for delta in stream.text_stream:
                        buffer += delta
                        full += delta
                        sentences, buffer = _drain_sentences(buffer)
                        for sentence in sentences:
                            yield sentence
        except TimeoutError:
            logger.warning("LLM stream timed out after %.0fs", _LLM_STREAM_TIMEOUT_S)
            full = full.strip() or "Sorry, I need a moment. Could you repeat that?"
            yield full
        except anthropic.APIError as exc:
            logger.error("Anthropic API error during stream_turn: %s", exc)
            full = "I'm having trouble connecting right now. Please hold for a moment."
            yield full
        tail = buffer.strip()
        if tail:
            yield tail

        self.full_text = full.strip() or "How can I help you?"
        self.llm_used = True
        result_structured = self._extract_structured(transcript, self.full_text)
        self.structured_output = result_structured
        merged = {**self.session.structured_output, **result_structured}
        self.book_appointment = self._booking_payload(merged, transcript)

    async def handle_turn(self, transcript: str) -> AgentTurnResult:
        structured = self._extract_structured(transcript, "")
        self.session.structured_output.update(structured)

        deterministic = self._try_deterministic(transcript)
        if deterministic:
            return deterministic

        if not settings.anthropic_api_key:
            merged = self.session.structured_output
            book = self._booking_payload(merged, transcript)
            text = (
                "Perfect, I've noted your appointment request."
                if book
                else "I'd be happy to help you schedule. May I have your name and preferred day?"
            )
            return AgentTurnResult(text, llm_used=False, structured_output=structured, book_appointment=book)

        system = self._system_prompt()
        messages = self._recent_messages(transcript)

        response = await self.client.messages.create(
            model=settings.llm_realtime_model,
            max_tokens=300,
            system=system,
            messages=messages,
        )
        text = response.content[0].text if response.content else "How can I help you?"
        structured = self._extract_structured(transcript, text)
        merged = {**self.session.structured_output, **structured}
        book = self._booking_payload(merged, transcript)
        return AgentTurnResult(text, llm_used=True, structured_output=structured, book_appointment=book)

    def _try_deterministic(self, text: str) -> AgentTurnResult | None:
        lower = text.lower()
        if "hour" in lower or "open" in lower:
            return AgentTurnResult(self.session.clinic_hours or "We're open Monday through Friday, 8am to 5pm.")
        if "address" in lower or "location" in lower or "where" in lower:
            return AgentTurnResult(self.session.clinic_address or "Please check our website for the clinic address.")
        return None

    def _booking_payload(self, merged: dict, transcript: str) -> dict | None:
        """Only book once every detail is gathered AND the caller confirms.

        Required: appointment requested, preferred time, a real name, a date of
        birth, and a real visit reason — plus an explicit affirmation in the
        current turn (the agent reads back the details and the caller says yes).
        """
        name = merged.get("patient_name")
        if not name or name == "Guest":
            return None
        if not merged.get("appointment_requested") or not merged.get("preferred_time"):
            return None
        if not merged.get("dob") or not merged.get("reason"):
            return None
        if not self._is_affirmation(transcript):
            return None
        return {
            "patient_name": name,
            "preferred_time": merged["preferred_time"],
            "reason": merged.get("reason", "Appointment"),
            "dob": merged.get("dob"),
        }

    def _is_affirmation(self, text: str) -> bool:
        lower = text.strip().lower()
        if not lower:
            return False
        return any(phrase in lower for phrase in _AFFIRMATIONS)

    def _recent_messages(self, transcript: str) -> list[dict[str, str]]:
        """Last N turns of history — caps token growth per call.

        The caller has already appended the current user turn to history, so we
        build directly from history (no extra append) to avoid a duplicate
        trailing user message. ``transcript`` is used only when history is empty.
        """
        max_msgs = max(2, settings.max_call_history_turns * 2)
        recent = self.session.history[-max_msgs:]
        if not recent:
            return [{"role": "user", "content": transcript}]
        return [{"role": m["role"], "content": m["content"]} for m in recent]

    def _system_prompt(self) -> str:
        return (
            f"You are the AI receptionist for {self.session.clinic_name}. "
            f"Hours: {self.session.clinic_hours}. Address: {self.session.clinic_address}. "
            "Book or reschedule appointments. Collect the caller's name, date of birth, "
            "reason for the visit, and preferred time. Ask for only one or two missing "
            "items at a time. Once you have all four, read them back in a single short "
            "summary and ask the caller to confirm (e.g. 'Shall I book that?'). Do not "
            "treat the appointment as booked until the caller explicitly says yes. "
            "Keep replies under 2 sentences for phone conversation."
        )

    def _extract_structured(self, user_text: str, ai_text: str) -> dict[str, Any]:
        user_lower = user_text.lower()
        structured: dict[str, Any] = {}
        if any(w in user_lower for w in ("book", "schedule", "appointment", "cleaning", "exam")):
            structured["appointment_requested"] = True
        if "jane doe" in user_lower:
            structured["patient_name"] = "Jane Doe"
        if "my name is" in user_lower:
            structured["patient_name"] = self._guess_name(user_text)
        if "tuesday" in user_lower:
            structured["preferred_time"] = "Tuesday"
        elif "monday" in user_lower:
            structured["preferred_time"] = "Monday"
        carriers = ("delta", "cigna", "aetna", "united", "metlife", "guardian", "humana", "blue cross")
        if any(c in user_lower for c in carriers):
            structured["insurance_name"] = "provided"
        elif "no insurance" in user_lower or "don't have insurance" in user_lower:
            structured["insurance_name"] = "none"
        dob = self._detect_dob(user_text)
        if dob:
            structured["dob"] = dob
        reason = next((r for r in _REASONS if r in user_lower), None)
        if reason:
            structured["reason"] = reason
        return structured

    def _detect_dob(self, text: str) -> str | None:
        match = _DOB_SLASH_RE.search(text)
        if match:
            return match.group(0)
        lower = text.lower()
        if any(m in lower for m in _MONTHS) and _YEAR_RE.search(text):
            return text.strip()[:40]
        return None

    def _guess_name(self, text: str) -> str:
        lower = text.lower()
        if "jane doe" in lower:
            return "Jane Doe"
        if "my name is" in lower:
            part = text.lower().split("my name is", 1)[1].strip()
            for stop in (" and birthday", " birthday", " date of birth", " dob", ","):
                if stop in part:
                    part = part.split(stop, 1)[0]
            return part.split(".")[0].strip().title()[:80]
        return "Guest"
