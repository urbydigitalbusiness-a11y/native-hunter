from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.advertisers import AdvertiserCreate, AdvertiserRead, AdvertiserUpdate
from app.db.session import get_db
from app.models import Ad, Advertiser, Offer

router = APIRouter(prefix="/advertisers", tags=["advertisers"])


async def _get_advertiser_or_404(db: AsyncSession, advertiser_id: UUID) -> Advertiser:
    advertiser = await db.get(Advertiser, advertiser_id)
    if advertiser is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Advertiser not found.")
    return advertiser


@router.post("", response_model=AdvertiserRead, status_code=status.HTTP_201_CREATED)
async def create_advertiser(
    payload: AdvertiserCreate,
    db: AsyncSession = Depends(get_db),
) -> Advertiser:
    advertiser = Advertiser(**payload.model_dump())
    db.add(advertiser)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Advertiser conflicts with an existing record.",
        ) from exc
    await db.refresh(advertiser)
    return advertiser


@router.get("", response_model=list[AdvertiserRead])
async def list_advertisers(
    country_code: str | None = Query(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
    search: str | None = Query(default=None, min_length=1, max_length=200),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[Advertiser]:
    statement = select(Advertiser)
    if country_code:
        statement = statement.where(Advertiser.country_code == country_code.upper())
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(Advertiser.name.ilike(term) | Advertiser.website.ilike(term))
    statement = statement.order_by(Advertiser.updated_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{advertiser_id}", response_model=AdvertiserRead)
async def get_advertiser(
    advertiser_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Advertiser:
    return await _get_advertiser_or_404(db, advertiser_id)


@router.patch("/{advertiser_id}", response_model=AdvertiserRead)
async def update_advertiser(
    advertiser_id: UUID,
    payload: AdvertiserUpdate,
    db: AsyncSession = Depends(get_db),
) -> Advertiser:
    advertiser = await _get_advertiser_or_404(db, advertiser_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(advertiser, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Advertiser update conflicts with an existing record.",
        ) from exc
    await db.refresh(advertiser)
    return advertiser


@router.delete("/{advertiser_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_advertiser(
    advertiser_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    advertiser = await _get_advertiser_or_404(db, advertiser_id)
    for model, column in ((Offer, Offer.advertiser_id), (Ad, Ad.advertiser_id)):
        count = await db.scalar(select(func.count()).select_from(model).where(column == advertiser_id))
        if count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Advertiser has associated offers or ads. Keep it instead of deleting it.",
            )
    await db.delete(advertiser)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Advertiser is referenced by other records and cannot be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
