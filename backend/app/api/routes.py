from fastapi import APIRouter, Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.capture_pipeline import require_pipeline_token
from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter()


@router.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "native-hunter-api"}


@router.get("/health/database", tags=["system"], dependencies=[Depends(require_pipeline_token)])
async def database_health(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed. Check runtime configuration and network access.",
        ) from exc
    return {"status": "ok", "database": "reachable"}


@router.get("/health/redis", tags=["system"], dependencies=[Depends(require_pipeline_token)])
async def redis_health() -> dict[str, str]:
    client = Redis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    try:
        await client.ping()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Redis connection failed. Check runtime configuration and network access.",
        ) from exc
    finally:
        await client.aclose()

    return {"status": "ok", "redis": "reachable"}
