from datetime import datetime, timedelta, timezone
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.capture_pipeline import (
    PipelineClaimRead,
    PipelineClaimRequest,
    PipelineFinishRead,
    PipelineFinishRequest,
    PipelineHeartbeatRequest,
    PipelineRecoveryRead,
)
from app.core.config import get_settings
from app.db.session import get_db
from app.models import CaptureJob, CaptureRun, Publisher, PublisherPage

async def require_pipeline_token(x_pipeline_token: str | None = Header(default=None)) -> None:
    expected = get_settings().capture_pipeline_token
    if not expected:
        raise HTTPException(status_code=503, detail="Capture pipeline token is not configured.")
    if not x_pipeline_token or not secrets.compare_digest(x_pipeline_token, expected):
        raise HTTPException(status_code=401, detail="Invalid capture pipeline token.")


router = APIRouter(
    prefix="/capture-pipeline",
    tags=["capture-pipeline"],
    dependencies=[Depends(require_pipeline_token)],
)

DEFAULT_LEASE_SECONDS = 900
BASE_RETRY_DELAY_SECONDS = 60
MAX_RETRY_DELAY_SECONDS = 3600


def _retry_delay(attempts: int) -> int:
    exponent = max(0, attempts - 1)
    return min(BASE_RETRY_DELAY_SECONDS * (2 ** exponent), MAX_RETRY_DELAY_SECONDS)


def _heartbeat_at(run: CaptureRun) -> datetime:
    value = (run.result_metadata or {}).get("heartbeat_at")
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=timezone.utc)


def _assert_worker(run: CaptureRun, worker_name: str) -> None:
    if run.status != "running":
        raise HTTPException(status_code=409, detail="Capture run is not active.")
    if run.worker_name != worker_name:
        raise HTTPException(status_code=409, detail="Capture run is owned by another worker.")


@router.post("/claim", response_model=PipelineClaimRead | None)
async def claim_next_job(
    payload: PipelineClaimRequest,
    db: AsyncSession = Depends(get_db),
) -> PipelineClaimRead | None:
    now = datetime.now(timezone.utc)
    statement = (
        select(CaptureJob)
        .join(PublisherPage, PublisherPage.id == CaptureJob.publisher_page_id)
        .join(Publisher, Publisher.id == PublisherPage.publisher_id)
        .where(
            PublisherPage.status == "active",
            Publisher.monitoring_status == "active",
            Publisher.country_code == get_settings().capture_country_code,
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
    run = CaptureRun(
        capture_job_id=job.id,
        publisher_page_id=job.publisher_page_id,
        status="running",
        started_at=now,
        worker_name=payload.worker_name,
        result_metadata={"heartbeat_at": now.isoformat()},
    )
    db.add(run)
    try:
        await db.flush()
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Unable to claim capture job.") from exc
    await db.refresh(run)
    return PipelineClaimRead(
        job_id=job.id,
        run_id=run.id,
        publisher_page_id=job.publisher_page_id,
        attempt=job.attempts,
        max_attempts=job.max_attempts,
        worker_name=payload.worker_name,
        lease_expires_at=now + timedelta(seconds=DEFAULT_LEASE_SECONDS),
    )


@router.post("/{run_id}/heartbeat", status_code=status.HTTP_204_NO_CONTENT)
async def heartbeat_run(
    run_id: UUID,
    payload: PipelineHeartbeatRequest,
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(select(CaptureRun).where(CaptureRun.id == run_id).with_for_update())
    run = result.scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Capture run not found.")
    _assert_worker(run, payload.worker_name)
    metadata = dict(run.result_metadata or {})
    metadata["heartbeat_at"] = datetime.now(timezone.utc).isoformat()
    if payload.progress:
        metadata["progress"] = payload.progress
    run.result_metadata = metadata
    await db.commit()


@router.post("/{run_id}/finish", response_model=PipelineFinishRead)
async def finish_run(
    run_id: UUID,
    payload: PipelineFinishRequest,
    db: AsyncSession = Depends(get_db),
) -> PipelineFinishRead:
    result = await db.execute(select(CaptureRun).where(CaptureRun.id == run_id).with_for_update())
    run = result.scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Capture run not found.")
    _assert_worker(run, payload.worker_name)

    job = None
    if run.capture_job_id is not None:
        job_result = await db.execute(
            select(CaptureJob).where(CaptureJob.id == run.capture_job_id).with_for_update()
        )
        job = job_result.scalar_one_or_none()
        if job is None or job.status != "running":
            raise HTTPException(status_code=409, detail="The capture job is no longer active.")

    now = datetime.now(timezone.utc)
    if payload.status == "failed" and not (payload.error_code or payload.error_message):
        raise HTTPException(status_code=422, detail="Failed runs must include an error_code or error_message.")
    if payload.status == "succeeded" and (payload.error_code or payload.error_message):
        raise HTTPException(status_code=422, detail="Successful runs cannot contain error details.")

    run.status = payload.status
    run.finished_at = now
    run.pages_checked = payload.pages_checked
    run.ads_detected = payload.ads_detected
    run.error_code = payload.error_code
    run.error_message = payload.error_message
    metadata = dict(run.result_metadata or {})
    metadata.update(payload.result_metadata)
    metadata["finished_by"] = payload.worker_name
    run.result_metadata = metadata

    retry_at = None
    if job is not None:
        if payload.status == "succeeded":
            job.status = "succeeded"
        elif payload.status == "cancelled":
            job.status = "cancelled"
        elif job.attempts < job.max_attempts:
            retry_at = now + timedelta(seconds=_retry_delay(job.attempts))
            job.status = "queued"
            job.scheduled_at = retry_at
        else:
            job.status = "failed"

    await db.commit()
    return PipelineFinishRead(
        job_id=job.id if job else None,
        run_id=run.id,
        run_status=run.status,
        job_status=job.status if job else run.status,
        retry_scheduled_at=retry_at,
    )


@router.post("/recover-expired", response_model=PipelineRecoveryRead)
async def recover_expired_runs(
    lease_timeout_seconds: int = Query(default=900, ge=60, le=86400),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PipelineRecoveryRead:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=lease_timeout_seconds)
    result = await db.execute(
        select(CaptureRun)
        .where(
            CaptureRun.status == "running",
            or_(
                CaptureRun.result_metadata["heartbeat_at"].as_string() <= cutoff.isoformat(),
                and_(
                    CaptureRun.result_metadata["heartbeat_at"].as_string().is_(None),
                    CaptureRun.started_at <= cutoff,
                ),
            ),
        )
        .order_by(CaptureRun.started_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    runs = list(result.scalars().all())
    recovered = requeued = failed = 0

    for run in runs:
        run.status = "failed"
        run.finished_at = now
        run.error_code = "WORKER_LEASE_EXPIRED"
        run.error_message = "Worker heartbeat expired before the capture run completed."
        job = None
        if run.capture_job_id is not None:
            job_result = await db.execute(
                select(CaptureJob).where(CaptureJob.id == run.capture_job_id).with_for_update()
            )
            job = job_result.scalar_one_or_none()
        if job is not None and job.status == "running":
            if job.attempts < job.max_attempts:
                job.status = "queued"
                job.scheduled_at = now + timedelta(seconds=_retry_delay(job.attempts))
                requeued += 1
            else:
                job.status = "failed"
                failed += 1
        recovered += 1

    await db.commit()
    return PipelineRecoveryRead(recovered=recovered, requeued=requeued, failed=failed)
