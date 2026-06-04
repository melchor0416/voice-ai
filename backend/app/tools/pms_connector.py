from __future__ import annotations

from typing import Protocol


class PMSConnector(Protocol):
    async def book_appointment(self, data: dict) -> dict: ...


class MockPMSConnector:
    async def book_appointment(self, data: dict) -> dict:
        return {
            "appointment_id": "mock_appt_001",
            "patient_name": data.get("patient_name", "Guest"),
            "scheduled_at": data.get("preferred_time", "TBD"),
            "status": "confirmed",
        }


def get_pms_connector(clinic_id: str) -> PMSConnector:
    return MockPMSConnector()
