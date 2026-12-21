from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.capture_pipeline import require_pipeline_token
from app.db.session import get_db
from app.core.config import get_settings
from app.models import CaptureJob, Publisher, PublisherPage

router = APIRouter(
    prefix="/capture-pipeline",
    tags=["capture-pipeline"],
    dependencies=[Depends(require_pipeline_token)],
)


@router.post("/schedule-due")
async def schedule_due_pages(
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Create one queued capture job for each due active publisher page."""
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(PublisherPage)
        .join(Publisher, Publisher.id == PublisherPage.publisher_id)
        .where(
            PublisherPage.status == "active",
            Publisher.monitoring_status == "active",
            Publisher.country_code == get_settings().capture_country_code,
            or_(PublisherPage.next_visit_at.is_(None), PublisherPage.next_visit_at <= now),
        )
        .order_by(PublisherPage.priority.desc(), PublisherPage.next_visit_at.asc().nullsfirst())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    pages = list(result.scalars().all())
    scheduled = skipped = 0

    for page in pages:
        active_job = await db.scalar(
            select(CaptureJob.id)
            .where(
                CaptureJob.publisher_page_id == page.id,
                CaptureJob.status.in_(("queued", "running")),
            )
            .limit(1)
        )
        if active_job is not None:
            # Avoid repeatedly selecting this due page ahead of other pages.
            page.next_visit_at = now + timedelta(minutes=page.crawl_frequency_minutes)
            skipped += 1
            continue

        db.add(
            CaptureJob(
                publisher_page_id=page.id,
                job_type="publisher_page",
                priority=page.priority,
                status="queued",
                scheduled_at=now,
                attempts=0,
                max_attempts=3,
            )
        )
        page.next_visit_at = now + timedelta(minutes=page.crawl_frequency_minutes)
        scheduled += 1

    await db.commit()
    return {"scheduled": scheduled, "skipped_active": skipped, "checked": len(pages)}
