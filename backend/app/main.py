import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import dashboard, health, metrics, test_calls, webhooks
from app.config import cors_allowed_origins, settings
from app.logging_config import configure_logging
from app.telephony import media_stream
from app.storage.postgres import close_db, init_db
from app.storage.redis_client import close_redis, init_redis

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Re-apply after uvicorn installs its own logging config on startup.
    configure_logging(settings.log_level)
    try:
        await init_db()
        logger.info("database ready")
    except Exception:
        logger.exception("database init failed — API will run degraded")
    try:
        await init_redis()
        logger.info("redis ready")
    except Exception:
        logger.exception("redis init failed — API will run degraded")
    yield
    from app.voice_pipeline.tts import CartesiaTTS

    await CartesiaTTS.aclose()
    await close_redis()
    await close_db()


app = FastAPI(title="Voice AI Platform", version="0.1.0-m1", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(metrics.router, prefix="/metrics")
app.include_router(dashboard.router)
app.include_router(webhooks.router)
app.include_router(media_stream.router)
app.include_router(test_calls.router)
