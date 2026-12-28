from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import Publisher, PublisherPage
from app.api.schemas.publishers import PublisherCreate, PublisherRead, PublisherUpdate

router = APIRouter(prefix="/publishers", tags=["publishers"])


@router.post("", response_model=PublisherRead, status_code=status.HTTP_201_CREATED)
async def create_publisher(
    payload: PublisherCreate,
    db: AsyncSession = Depends(get_db),
) -> Publisher:
    publisher = Publisher(**payload.model_dump())
    db.add(publisher)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A publisher with this domain already exists.",
        ) from exc
    await db.refresh(publisher)
    return publisher


@router.get("", response_model=list[PublisherRead])
async def list_publishers(
    country_code: str | None = Query(default=None, min_length=2, max_length=2),
    monitoring_status: str | None = Query(default=None, pattern="^(active|paused|disabled)$"),
    search: str | None = Query(default=None, min_length=1, max_length=255),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[Publisher]:
    statement = select(Publisher)
    if country_code:
        statement = statement.where(Publisher.country_code == country_code.upper())
    if monitoring_status:
        statement = statement.where(Publisher.monitoring_status == monitoring_status)
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            (Publisher.name.ilike(term)) | (Publisher.domain.ilike(term))
        )
    statement = statement.order_by(Publisher.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{publisher_id}", response_model=PublisherRead)
async def get_publisher(
    publisher_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Publisher:
    publisher = await db.get(Publisher, publisher_id)
    if publisher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher not found.")
    return publisher


@router.patch("/{publisher_id}", response_model=PublisherRead)
async def update_publisher(
    publisher_id: UUID,
    payload: PublisherUpdate,
    db: AsyncSession = Depends(get_db),
) -> Publisher:
    publisher = await db.get(Publisher, publisher_id)
    if publisher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher not found.")

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(publisher, field, value)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The requested update conflicts with an existing publisher.",
        ) from exc
    await db.refresh(publisher)
    return publisher


@router.delete("/{publisher_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_publisher(
    publisher_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    publisher = await db.get(Publisher, publisher_id)
    if publisher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publisher not found.")

    page_count = await db.scalar(
        select(func.count()).select_from(PublisherPage).where(
            PublisherPage.publisher_id == publisher_id
        )
    )
    if page_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Publisher has registered pages. Disable monitoring instead of deleting it.",
        )

    await db.delete(publisher)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Publisher is referenced by other records and cannot be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
