#!/usr/bin/env python3
"""Apply supabase/migrations/*.sql to any Postgres (local, Railway, Supabase hosted).

Usage:
  python3 scripts/migrate_db.py                    # uses backend/.env DATABASE_URL
  python3 scripts/migrate_db.py --env production   # uses backend/.env.production
  python3 scripts/migrate_db.py --seed             # also run supabase/seed.sql
  python3 scripts/migrate_db.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import os
import ssl
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"
SEED_FILE = ROOT / "supabase" / "seed.sql"


def load_env_file(path: Path) -> None:
    if not path.exists():
        print(f"Env file not found: {path}", file=sys.stderr)
        sys.exit(1)
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ[key.strip()] = val.strip()


def database_url() -> str:
    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        print("DATABASE_URL is not set", file=sys.stderr)
        sys.exit(1)
    return raw.replace("postgresql+asyncpg://", "postgresql://", 1)


def ssl_context_for(url: str) -> ssl.SSLContext | None:
    if any(marker in url for marker in ("rlwy.net", "railway.app")):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return None


async def ensure_history_table(conn) -> None:
    await conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )


async def applied_versions(conn) -> set[str]:
    rows = await conn.fetch("SELECT version FROM schema_migrations")
    return {r["version"] for r in rows}


async def apply_sql(conn, sql: str) -> None:
    await conn.execute(sql)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Apply SQL migrations to Postgres")
    parser.add_argument(
        "--env",
        choices=("local", "production"),
        default="local",
        help="Which backend env file to load (default: backend/.env)",
    )
    parser.add_argument("--seed", action="store_true", help="Run supabase/seed.sql after migrations")
    parser.add_argument("--dry-run", action="store_true", help="List pending migrations only")
    args = parser.parse_args()

    env_name = ".env.production" if args.env == "production" else ".env"
    load_env_file(ROOT / "backend" / env_name)
    url = database_url()
    host = url.split("@")[-1].split("/")[0] if "@" in url else url
    print(f"Target ({args.env}): {host}")

    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not migration_files:
        print(f"No migrations in {MIGRATIONS_DIR}", file=sys.stderr)
        return 1

    import asyncpg

    ssl_ctx = ssl_context_for(url)
    conn = await asyncpg.connect(url, ssl=ssl_ctx, timeout=30)
    try:
        await ensure_history_table(conn)
        done = await applied_versions(conn)
        pending = [f for f in migration_files if f.stem not in done]

        if not pending:
            print("All migrations already applied.")
        else:
            print("Pending migrations:")
            for f in pending:
                print(f"  - {f.name}")

        if args.dry_run:
            if args.seed and SEED_FILE.exists():
                print(f"Would also run seed: {SEED_FILE.name}")
            return 0

        for path in pending:
            sql = path.read_text()
            print(f"Applying {path.name} ...")
            async with conn.transaction():
                await apply_sql(conn, sql)
                await conn.execute(
                    "INSERT INTO schema_migrations (version) VALUES ($1)",
                    path.stem,
                )
            print(f"  OK {path.name}")

        if args.seed and SEED_FILE.exists():
            print(f"Running {SEED_FILE.name} ...")
            await apply_sql(conn, SEED_FILE.read_text())
            print("  OK seed")

        tables = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
        )
        print("Public tables:", ", ".join(r["tablename"] for r in tables))
    finally:
        await conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
