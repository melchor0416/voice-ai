from fastapi import APIRouter, Depends
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from app.services.kpi import kpi_summary
from app.storage.postgres import get_session
from app.voice_pipeline.metrics import latency_summary

router = APIRouter(tags=["metrics"])


@router.get("/latency")
async def get_latency():
    return latency_summary()


@router.get("/kpi-summary")
async def get_kpi_summary(db: AsyncSession = Depends(get_session)):
    """CEO/M1 board — polls every 5s in dashboard (M3). All M1 gates in one payload."""
    return await kpi_summary(db)


@router.get("/prometheus")
async def prometheus():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
