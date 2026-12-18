from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.ads import AdCreate, AdRead, AdUpdate
from app.db.session import get_db
from app.models import (
    Ad, AdCreativeAssignment, AdNetwork, AdObservation, Advertiser, Offer,
)

router = APIRouter(prefix="/ads", tags=["ads"])


async def _get_ad_or_404(db: AsyncSession, ad_id: UUID) -> Ad:
    ad = await db.get(Ad, ad_id)
    if ad is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ad not found.")
    return ad


async def _validate_references(
    db: AsyncSession,
    values: dict,
) -> None:
    for field, model, label in (
        ("advertiser_id", Advertiser, "Advertiser"),
        ("offer_id", Offer, "Offer"),
        ("network_id", AdNetwork, "Ad network"),
    ):
        if field in values and values[field] is not None and await db.get(model, values[field]) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found.")


def _ad_values(payload: AdCreate | AdUpdate) -> dict:
    values = payload.model_dump(exclude_unset=isinstance(payload, AdUpdate))
    if "metadata" in values:
        values["extra_data"] = values.pop("metadata")
    return values


def _validate_seen_order(first_seen_at, last_seen_at) -> None:
    if first_seen_at is not None and last_seen_at is not None and last_seen_at < first_seen_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="last_seen_at must be greater than or equal to first_seen_at.",
        )


@router.post("", response_model=AdRead, status_code=status.HTTP_201_CREATED)
async def create_ad(payload: AdCreate, db: AsyncSession = Depends(get_db)) -> Ad:
    values = _ad_values(payload)
    await _validate_references(db, values)
    ad = Ad(**values)
    db.add(ad)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ad conflicts with an existing record.") from exc
    await db.refresh(ad)
    return ad


@router.get("", response_model=list[AdRead])
async def list_ads(
    ad_status: str | None = Query(default=None, alias="status", pattern="^(active|paused|archived|rejected)$"),
    advertiser_id: UUID | None = None,
    offer_id: UUID | None = None,
    network_id: UUID | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=255),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[Ad]:
    statement = select(Ad)
    if ad_status:
        statement = statement.where(Ad.status == ad_status)
    if advertiser_id:
        statement = statement.where(Ad.advertiser_id == advertiser_id)
    if offer_id:
        statement = statement.where(Ad.offer_id == offer_id)
    if network_id:
        statement = statement.where(Ad.network_id == network_id)
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(Ad.external_id.ilike(term))
    statement = statement.order_by(Ad.updated_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{ad_id}", response_model=AdRead)
async def get_ad(ad_id: UUID, db: AsyncSession = Depends(get_db)) -> Ad:
    return await _get_ad_or_404(db, ad_id)


@router.patch("/{ad_id}", response_model=AdRead)
async def update_ad(
    ad_id: UUID,
    payload: AdUpdate,
    db: AsyncSession = Depends(get_db),
) -> Ad:
    ad = await _get_ad_or_404(db, ad_id)
    changes = _ad_values(payload)
    await _validate_references(db, changes)
    _validate_seen_order(
        changes.get("first_seen_at", ad.first_seen_at),
        changes.get("last_seen_at", ad.last_seen_at),
    )
    for field, value in changes.items():
        setattr(ad, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ad update conflicts with an existing record.") from exc
    await db.refresh(ad)
    return ad


@router.delete("/{ad_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ad(ad_id: UUID, db: AsyncSession = Depends(get_db)) -> Response:
    ad = await _get_ad_or_404(db, ad_id)
    for model, column in (
        (AdObservation, AdObservation.ad_id),
        (AdCreativeAssignment, AdCreativeAssignment.ad_id),
    ):
        count = await db.scalar(select(func.count()).select_from(model).where(column == ad_id))
        if count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ad has associated observations or creatives. Archive it instead of deleting it.",
            )
    await db.delete(ad)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ad is referenced by other records and cannot be deleted.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
