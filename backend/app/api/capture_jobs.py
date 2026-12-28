from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.capture_jobs import CaptureJobCreate, CaptureJobRead, CaptureJobStatus, CaptureJobUpdate
from app.db.session import get_db
from app.models import CaptureJob, CaptureRun, PublisherPage

router = APIRouter(prefix="/capture-jobs", tags=["capture-jobs"])


async def _get_job_or_404(db: AsyncSession, job_id: UUID) -> CaptureJob:
    job = await db.get(CaptureJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Capture job not found.")
    return job


def _validate_transition(current: str, target: str, attempts: int, max_attempts: int) -> None:
    allowed = {
        "queued": {"running", "cancelled"},
        "running": {"queued", "succeeded", "failed", "cancelled"},
        "failed": {"queued", "cancelled"},
        "succeeded": set(),
        "cancelled": set(),
    }
    if target == current:
        return
    if target not in allowed.get(current, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Capture job cannot transition from {current} to {target}.",
        )
    if target == "queued" and attempts >= max_attempts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture job reached its maximum number of attempts.",
        )


@router.post("", response_model=CaptureJobRead, status_code=status.HTTP_201_CREATED)
async def create_capture_job(
    payload: CaptureJobCreate,
    db: AsyncSession = Depends(get_db),
) -> CaptureJob:
    if await db.get(PublisherPage, payload.publisher_page_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher page not found.")
    job = CaptureJob(**payload.model_dump())
    db.add(job)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture job conflicts with a referenced record.",
        ) from exc
    await db.refresh(job)
    return job


@router.get("", response_model=list[CaptureJobRead])
async def list_capture_jobs(
    job_status: CaptureJobStatus | None = Query(default=None, alias="status"),
    publisher_page_id: UUID | None = None,
    job_type: str | None = Query(default=None, min_length=1, max_length=40),
    scheduled_before: datetime | None = None,
    scheduled_after: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[CaptureJob]:
    if scheduled_before is not None and scheduled_after is not None and scheduled_before < scheduled_after:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="scheduled_before must be greater than or equal to scheduled_after.",
        )
    statement = select(CaptureJob)
    if job_status is not None:
        statement = statement.where(CaptureJob.status == job_status)
    if publisher_page_id is not None:
        statement = statement.where(CaptureJob.publisher_page_id == publisher_page_id)
    if job_type:
        statement = statement.where(CaptureJob.job_type == job_type.strip().lower())
    if scheduled_before is not None:
        statement = statement.where(CaptureJob.scheduled_at <= scheduled_before)
    if scheduled_after is not None:
        statement = statement.where(CaptureJob.scheduled_at >= scheduled_after)
    statement = statement.order_by(CaptureJob.priority.desc(), CaptureJob.scheduled_at.asc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())



@router.post("/claim", response_model=CaptureJobRead | None)
async def claim_capture_job(
    db: AsyncSession = Depends(get_db),
) -> CaptureJob | None:
    """Atomically claim the highest-priority due job for a worker."""
    from datetime import timezone

    now = datetime.now(timezone.utc)
    statement = (
        select(CaptureJob)
        .where(
            CaptureJob.status == "queued",
            CaptureJob.scheduled_at <= now,
            CaptureJob.attempts < CaptureJob.max_attempts,
        )
        .order_by(CaptureJob.priority.desc(), CaptureJob.scheduled_at.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    result = await db.execute(statement)
    job = result.scalar_one_or_none()
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    await db.commit()
    await db.refresh(job)
    return job

@router.get("/{job_id}", response_model=CaptureJobRead)
async def get_capture_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> CaptureJob:
    return await _get_job_or_404(db, job_id)


@router.patch("/{job_id}", response_model=CaptureJobRead)
async def update_capture_job(
    job_id: UUID,
    payload: CaptureJobUpdate,
    db: AsyncSession = Depends(get_db),
) -> CaptureJob:
    job = await _get_job_or_404(db, job_id)
    changes = payload.model_dump(exclude_unset=True)
    if "status" in changes:
        _validate_transition(job.status, changes["status"], job.attempts, changes.get("max_attempts", job.max_attempts))
    if "max_attempts" in changes and changes["max_attempts"] < job.attempts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="max_attempts cannot be lower than the current attempts count.",
        )
    for field, value in changes.items():
        setattr(job, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture job update conflicts with another record.",
        ) from exc
    await db.refresh(job)
    return job


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_capture_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    job = await _get_job_or_404(db, job_id)
    run_count = await db.scalar(
        select(func.count()).select_from(CaptureRun).where(CaptureRun.capture_job_id == job_id)
    )
    if run_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture job has execution history and cannot be deleted.",
        )
    if job.status == "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A running capture job cannot be deleted; cancel it first.",
        )
    await db.delete(job)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture job is referenced by another record and cannot be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
