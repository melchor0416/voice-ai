#!/usr/bin/env python3
"""Apply M1 KPI migration when the local DB predates 20250603000002."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import text  # noqa: E402

from app.config import settings  # noqa: E402
from app.storage.postgres import close_db, init_db  # noqa: E402

MIGRATION = ROOT / "supabase/migrations/20250603000002_m1_kpi_fields.sql"


async def main() -> int:
    await init_db()
    from app.storage import postgres

    if postgres.engine is None:
        print("Database engine not initialized", file=sys.stderr)
        return 1

    async with postgres.engine.connect() as conn:
        row = await conn.execute(
            text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'calls' AND column_name = 'turn_count'"
            )
        )
        if row.first():
            return 0

    sql = MIGRATION.read_text()
    print(f"Applying missing schema from {MIGRATION.name} ...")
    async with postgres.engine.begin() as conn:
        await conn.execute(text(sql))
    print("M1 KPI schema ready.")
    await close_db()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
