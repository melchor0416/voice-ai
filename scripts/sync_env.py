#!/usr/bin/env python3
"""Merge Supabase local credentials into backend/.env without overwriting API keys."""

from __future__ import annotations

import re
import sys
from pathlib import Path


def upsert_env(path: Path, updates: dict[str, str]) -> None:
    lines: list[str] = []
    seen: set[str] = set()

    if path.exists():
        for line in path.read_text().splitlines():
            match = re.match(r"^([A-Z_][A-Z0-9_]*)=", line)
            if match:
                key = match.group(1)
                if key in updates:
                    lines.append(f"{key}={updates[key]}")
                    seen.add(key)
                    continue
            lines.append(line)

    for key, value in updates.items():
        if key not in seen:
            lines.append(f"{key}={value}")

    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    if len(sys.argv) != 6:
        print("Usage: sync_env.py <env_file> <db_url> <api_url> <anon_key> <service_key>")
        sys.exit(1)

    env_file = Path(sys.argv[1])
    db_url = sys.argv[2]
    api_url = sys.argv[3]
    anon_key = sys.argv[4]
    service_key = sys.argv[5]

    # SQLAlchemy async driver
    async_db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    upsert_env(
        env_file,
        {
            "DATABASE_URL": async_db_url,
            "SUPABASE_URL": api_url,
            "SUPABASE_ANON_KEY": anon_key,
            "SUPABASE_SERVICE_ROLE_KEY": service_key,
            "REDIS_URL": "redis://127.0.0.1:6379",
        },
    )


if __name__ == "__main__":
    main()
