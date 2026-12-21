from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.publisher_pages import (
    PublisherPageCreate,
    PublisherPageRead,
    PublisherPageUpdate,
    normalize_page_url,
)
from app.db.session import get_db
from app.muse_agents.safety import domain_allowed
from app.models import AdObservation, CaptureJob, CaptureRun, Publisher, PublisherPage

router = APIRouter(tags=["publisher-pages"])


async def _get_page_or_404(db: AsyncSession, page_id: UUID) -> PublisherPage:
    page = await db.get(PublisherPage, page_id)
    if page is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher page not found.")
    return page


@router.post(
    "/publishers/{publisher_id}/pages",
    response_model=PublisherPageRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_publisher_page(
    publisher_id: UUID,
    payload: PublisherPageCreate,
    db: AsyncSession = Depends(get_db),
) -> PublisherPage:
    publisher = await db.get(Publisher, publisher_id)
    if publisher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher not found.")
    if not domain_allowed(payload.url, [publisher.domain]):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Publisher page URL must belong to the publisher domain.",
        )

    page = PublisherPage(
        publisher_id=publisher_id,
        normalized_url=normalize_page_url(payload.url),
        **payload.model_dump(),
    )
    db.add(page)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A page with this normalized URL is already registered.",
        ) from exc
    await db.refresh(page)
    return page


@router.get("/publishers/{publisher_id}/pages", response_model=list[PublisherPageRead])
async def list_publisher_pages(
    publisher_id: UUID,
    page_status: str | None = Query(default=None, alias="status", pattern="^(pending|active|paused|blocked)$"),
    search: str | None = Query(default=None, min_length=1, max_length=2048),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[PublisherPage]:
    if await db.get(Publisher, publisher_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher not found.")

    statement = select(PublisherPage).where(PublisherPage.publisher_id == publisher_id)
    if page_status:
        statement = statement.where(PublisherPage.status == page_status)
    if search:
        statement = statement.where(PublisherPage.url.ilike(f"%{search.strip()}%"))
    statement = statement.order_by(PublisherPage.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/publisher-pages/{page_id}", response_model=PublisherPageRead)
async def get_publisher_page(
    page_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> PublisherPage:
    return await _get_page_or_404(db, page_id)


@router.patch("/publisher-pages/{page_id}", response_model=PublisherPageRead)
async def update_publisher_page(
    page_id: UUID,
    payload: PublisherPageUpdate,
    db: AsyncSession = Depends(get_db),
) -> PublisherPage:
    page = await _get_page_or_404(db, page_id)
    changes = payload.model_dump(exclude_unset=True)
    if "url" in changes:
        publisher = await db.get(Publisher, page.publisher_id)
        if publisher is None or not domain_allowed(changes["url"], [publisher.domain]):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Publisher page URL must belong to the publisher domain.",
            )
        changes["normalized_url"] = normalize_page_url(changes["url"])
    for field, value in changes.items():
        setattr(page, field, value)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The requested page URL conflicts with an existing page.",
        ) from exc
    await db.refresh(page)
    return page


@router.delete("/publisher-pages/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_publisher_page(
    page_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    page = await _get_page_or_404(db, page_id)
    references = (
        (CaptureJob, CaptureJob.publisher_page_id),
        (CaptureRun, CaptureRun.publisher_page_id),
        (AdObservation, AdObservation.publisher_page_id),
    )
    for model, column in references:
        count = await db.scalar(select(func.count()).select_from(model).where(column == page_id))
        if count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Publisher page has capture history or observations. Pause it instead of deleting it.",
            )

    await db.delete(page)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Publisher page is referenced by other records and cannot be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
