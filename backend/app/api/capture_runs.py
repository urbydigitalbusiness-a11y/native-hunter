from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.capture_runs import CaptureRunCreate, CaptureRunRead, CaptureRunStatus, CaptureRunUpdate
from app.db.session import get_db
from app.models import CaptureJob, CaptureRun, LandingPage, PublisherPage

router = APIRouter(prefix="/capture-runs", tags=["capture-runs"])

TERMINAL_STATUSES = {"succeeded", "failed", "cancelled"}


async def _get_run_or_404(db: AsyncSession, run_id: UUID) -> CaptureRun:
    run = await db.get(CaptureRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Capture run not found.")
    return run


@router.post("", response_model=CaptureRunRead, status_code=status.HTTP_201_CREATED)
async def create_capture_run(
    payload: CaptureRunCreate,
    db: AsyncSession = Depends(get_db),
) -> CaptureRun:
    data = payload.model_dump()
    job = None
    if data["capture_job_id"] is not None:
        job = await db.get(CaptureJob, data["capture_job_id"])
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Capture job not found.")
        if job.status != "running":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A capture run can only be created for a running capture job.",
            )
        if data["publisher_page_id"] is not None and data["publisher_page_id"] != job.publisher_page_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="publisher_page_id does not match the capture job.",
            )
        data["publisher_page_id"] = job.publisher_page_id

        active = await db.execute(
            select(CaptureRun).where(
                CaptureRun.capture_job_id == job.id,
                CaptureRun.status == "running",
            ).limit(1)
        )
        if active.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This capture job already has an active run.",
            )

    if data["publisher_page_id"] is not None:
        if await db.get(PublisherPage, data["publisher_page_id"]) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher page not found.")
    if data["landing_page_id"] is not None:
        if await db.get(LandingPage, data["landing_page_id"]) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Landing page not found.")

    started_at = data.pop("started_at") or datetime.now(timezone.utc)
    run = CaptureRun(**data, status="running", started_at=started_at)
    db.add(run)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture run conflicts with a referenced record.",
        ) from exc
    await db.refresh(run)
    return run


@router.get("", response_model=list[CaptureRunRead])
async def list_capture_runs(
    run_status: CaptureRunStatus | None = Query(default=None, alias="status"),
    capture_job_id: UUID | None = None,
    publisher_page_id: UUID | None = None,
    started_before: datetime | None = None,
    started_after: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[CaptureRun]:
    if started_before is not None and started_after is not None and started_before < started_after:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="started_before must be greater than or equal to started_after.",
        )
    statement = select(CaptureRun)
    if run_status is not None:
        statement = statement.where(CaptureRun.status == run_status)
    if capture_job_id is not None:
        statement = statement.where(CaptureRun.capture_job_id == capture_job_id)
    if publisher_page_id is not None:
        statement = statement.where(CaptureRun.publisher_page_id == publisher_page_id)
    if started_before is not None:
        statement = statement.where(CaptureRun.started_at <= started_before)
    if started_after is not None:
        statement = statement.where(CaptureRun.started_at >= started_after)
    statement = statement.order_by(CaptureRun.started_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{run_id}", response_model=CaptureRunRead)
async def get_capture_run(
    run_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> CaptureRun:
    return await _get_run_or_404(db, run_id)


@router.patch("/{run_id}", response_model=CaptureRunRead)
async def update_capture_run(
    run_id: UUID,
    payload: CaptureRunUpdate,
    db: AsyncSession = Depends(get_db),
) -> CaptureRun:
    run = await _get_run_or_404(db, run_id)
    changes = payload.model_dump(exclude_unset=True)
    if run.status in TERMINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A completed capture run is immutable.",
        )
    target_status = changes.get("status", run.status)
    if target_status not in {"running", *TERMINAL_STATUSES}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid capture run status.")
    if "finished_at" in changes and target_status == "running":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="finished_at can only be set when the run is completed.",
        )
    if target_status in TERMINAL_STATUSES and "finished_at" not in changes:
        changes["finished_at"] = datetime.now(timezone.utc)
    if "finished_at" in changes and changes["finished_at"] < run.started_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="finished_at cannot be earlier than started_at.",
        )
    if target_status == "succeeded" and ("error_code" in changes or "error_message" in changes):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Successful runs cannot contain error details.",
        )
    if target_status == "failed" and not (changes.get("error_code") or changes.get("error_message") or run.error_code or run.error_message):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Failed runs must include an error_code or error_message.",
        )
    for field, value in changes.items():
        setattr(run, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture run update conflicts with another record.",
        ) from exc
    await db.refresh(run)
    return run


@router.delete("/{run_id}", status_code=status.HTTP_409_CONFLICT)
async def delete_capture_run(run_id: UUID, db: AsyncSession = Depends(get_db)) -> None:
    await _get_run_or_404(db, run_id)
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Capture runs are immutable audit records and cannot be deleted.",
    )
