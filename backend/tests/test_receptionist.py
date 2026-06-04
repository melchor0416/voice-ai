import uuid

import pytest

from app.agents.receptionist import ReceptionistAgent
from app.orchestration.session import CallSession


@pytest.fixture
def session():
    return CallSession(
        call_sid="TEST123",
        clinic_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        clinic_name="Sunrise Dental",
        clinic_hours="Mon-Fri 8-5",
        clinic_address="123 Main St",
    )


@pytest.mark.asyncio
async def test_deterministic_hours(session):
    agent = ReceptionistAgent(session)
    result = await agent.handle_turn("What are your hours?")
    assert "Mon-Fri" in result.text
    assert result.llm_used is False


@pytest.mark.asyncio
async def test_booking_requires_all_details_and_confirmation(session):
    agent = ReceptionistAgent(session)
    r1 = await agent.handle_turn("I want to book a cleaning next Tuesday")
    assert session.structured_output.get("appointment_requested") is True
    assert session.structured_output.get("preferred_time") == "Tuesday"
    assert session.structured_output.get("reason") == "cleaning"
    # Reason + time known, but no name/DOB and no confirmation yet.
    assert r1.book_appointment is None

    # Name + DOB gathered, but the caller has not confirmed — must not book.
    r2 = await agent.handle_turn("My name is Jane Doe, DOB 01/15/1990")
    assert session.structured_output.get("dob") == "01/15/1990"
    assert r2.book_appointment is None

    # Explicit confirmation with everything gathered — now it books.
    r3 = await agent.handle_turn("Yes, please book it")
    assert r3.book_appointment is not None
    assert r3.book_appointment["patient_name"] == "Jane Doe"
    assert r3.book_appointment["reason"] == "cleaning"
    assert r3.book_appointment["dob"] == "01/15/1990"
