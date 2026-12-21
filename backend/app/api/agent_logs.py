from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.agent_logs import AgentLogCreate, AgentLogRead
from app.api.capture_pipeline import require_pipeline_token
from app.db.session import get_db
from app.models import AgentLog, CaptureRun

router = APIRouter(prefix="/agent-logs", tags=["agent-logs"])


@router.post("", response_model=AgentLogRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_pipeline_token)])
async def create_agent_log(
    payload: AgentLogCreate,
    db: AsyncSession = Depends(get_db),
) -> AgentLog:
    data = payload.model_dump()
    if data["capture_run_id"] is not None:
        if await db.get(CaptureRun, data["capture_run_id"]) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Capture run not found.")

    log = AgentLog(**data)
    db.add(log)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Agent log conflicts with a referenced record.",
        ) from exc
    await db.refresh(log)
    return log


@router.get("", response_model=list[AgentLogRead])
async def list_agent_logs(
    capture_run_id: UUID | None = None,
    agent_name: str | None = Query(default=None, min_length=1, max_length=120),
    level: str | None = Query(default=None, min_length=1, max_length=20),
    event_type: str | None = Query(default=None, min_length=1, max_length=100),
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[AgentLog]:
    if created_after is not None and created_before is not None and created_before < created_after:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="created_before must be greater than or equal to created_after.",
        )

    statement = select(AgentLog)
    if capture_run_id is not None:
        statement = statement.where(AgentLog.capture_run_id == capture_run_id)
    if agent_name is not None:
        statement = statement.where(AgentLog.agent_name == agent_name.strip())
    if level is not None:
        normalized_level = level.strip().lower()
        if normalized_level not in {"debug", "info", "warning", "error", "critical"}:
            raise HTTPException(status_code=422, detail="Invalid log level.")
        statement = statement.where(AgentLog.level == normalized_level)
    if event_type is not None:
        statement = statement.where(AgentLog.event_type == event_type.strip())
    if created_after is not None:
        statement = statement.where(AgentLog.created_at >= created_after)
    if created_before is not None:
        statement = statement.where(AgentLog.created_at <= created_before)

    statement = statement.order_by(AgentLog.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())
