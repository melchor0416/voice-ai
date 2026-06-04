#!/usr/bin/env python3
"""Upsert dev clinic twilio_number from backend/.env (no db-reset required)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "backend" / ".env"
CLINIC_ID = "11111111-1111-1111-1111-111111111111"


def read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        out[key.strip()] = val.strip()
    return out


async def main() -> None:
    sys.path.insert(0, str(ROOT / "backend"))
    import asyncpg

    env = read_env(ENV_FILE)
    phone = env.get("TWILIO_PHONE_NUMBER", "")
    if not phone:
        print("TWILIO_PHONE_NUMBER not set in backend/.env", file=sys.stderr)
        sys.exit(1)

    db_url = env.get("DATABASE_URL", "").replace("postgresql+asyncpg://", "postgresql://", 1)
    if not db_url:
        print("DATABASE_URL not set — run: make env-sync", file=sys.stderr)
        sys.exit(1)

    conn = await asyncpg.connect(db_url)
    try:
        await conn.execute(
            """
            INSERT INTO clinics (id, name, twilio_number, address, hours, pms_type, npi, tin, agent_config)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb)
            ON CONFLICT (id) DO UPDATE SET twilio_number = EXCLUDED.twilio_number
            """,
            CLINIC_ID,
            "Sunrise Dental (Dev)",
            phone,
            "123 Main Street, Austin, TX 78701",
            "Mon–Fri 8am–5pm, Sat 9am–1pm",
            "mock",
            "1234567890",
            "12-3456789",
            '{"receptionist":{"greeting":"Good morning, thank you for calling Sunrise Dental. How can I help you today?"}}',
        )
        row = await conn.fetchrow(
            "SELECT name, twilio_number FROM clinics WHERE id = $1", CLINIC_ID
        )
    finally:
        await conn.close()

    base = env.get("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    print(f"Clinic synced: {row['name']} → {row['twilio_number']}")
    print(f"Voice webhook: {base}/webhooks/twilio/voice")


if __name__ == "__main__":
    asyncio.run(main())
