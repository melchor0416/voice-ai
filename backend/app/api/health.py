from fastapi import APIRouter

import app.storage.postgres as pg
import app.storage.redis_client as rc

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    db_ok = pg.engine is not None and pg.SessionLocal is not None
    redis_ok = rc._redis is not None
    return {
        "status": "ok" if db_ok and redis_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "redis": "connected" if redis_ok else "disconnected",
        "milestone": "m1-foundation",
    }
