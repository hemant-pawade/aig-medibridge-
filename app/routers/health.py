from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.common import HealthResponse
from app.services.idempotency import get_async_redis

router = APIRouter(tags=["health"])


@router.get("/health")
async def liveness() -> dict:
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@router.get("/health/ready", response_model=HealthResponse)
async def readiness(db: Annotated[AsyncSession, Depends(get_db)]) -> HealthResponse:
    settings = get_settings()
    pg_ok = "ok"
    redis_ok = "ok"

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        pg_ok = "down"

    try:
        r = get_async_redis()
        await r.ping()
    except Exception:
        redis_ok = "down"

    celery_status = "eager" if settings.CELERY_ALWAYS_EAGER else "ok"
    overall = "ok" if pg_ok == "ok" and redis_ok == "ok" else "degraded"
    resp = HealthResponse(
        status=overall,
        postgres=pg_ok,
        redis=redis_ok,
        celery=celery_status,
        timestamp=datetime.now(timezone.utc),
    )
    if overall != "ok":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=resp.model_dump(mode="json"))
    return resp
