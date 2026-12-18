from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.ad_creatives import AdCreativeCreate, AdCreativeRead, AdCreativeUpdate
from app.db.session import get_db
from app.models import AdCreative, AdCreativeAssignment, AdObservation, Asset

router = APIRouter(prefix="/ad-creatives", tags=["ad-creatives"])


async def _get_creative_or_404(db: AsyncSession, creative_id: UUID) -> AdCreative:
    creative = await db.get(AdCreative, creative_id)
    if creative is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ad creative not found.")
    return creative


async def _validate_asset(db: AsyncSession, values: dict) -> None:
    asset_id = values.get("image_asset_id")
    if asset_id is not None and await db.get(Asset, asset_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image asset not found.")


def _validate_seen_order(first_seen_at, last_seen_at) -> None:
    if first_seen_at is not None and last_seen_at is not None and last_seen_at < first_seen_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="last_seen_at must be greater than or equal to first_seen_at.",
        )


@router.post("", response_model=AdCreativeRead, status_code=status.HTTP_201_CREATED)
async def create_ad_creative(
    payload: AdCreativeCreate,
    db: AsyncSession = Depends(get_db),
) -> AdCreative:
    values = payload.model_dump()
    await _validate_asset(db, values)
    _validate_seen_order(values["first_seen_at"], values["last_seen_at"])
    creative = AdCreative(**values)
    db.add(creative)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An ad creative with this fingerprint already exists or conflicts with another record.",
        ) from exc
    await db.refresh(creative)
    return creative


@router.get("", response_model=list[AdCreativeRead])
async def list_ad_creatives(
    search: str | None = Query(default=None, min_length=1, max_length=255),
    fingerprint: str | None = Query(default=None, min_length=1, max_length=64),
    format: str | None = Query(default=None, min_length=1, max_length=40),
    language: str | None = Query(default=None, min_length=1, max_length=12),
    device_hint: str | None = Query(default=None, min_length=1, max_length=30),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[AdCreative]:
    statement = select(AdCreative)
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            AdCreative.title.ilike(term) | AdCreative.description.ilike(term)
        )
    if fingerprint:
        statement = statement.where(AdCreative.fingerprint == fingerprint.strip().lower())
    if format:
        statement = statement.where(AdCreative.format == format.strip())
    if language:
        statement = statement.where(AdCreative.language == language.strip())
    if device_hint:
        statement = statement.where(AdCreative.device_hint == device_hint.strip())
    statement = statement.order_by(AdCreative.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{creative_id}", response_model=AdCreativeRead)
async def get_ad_creative(
    creative_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AdCreative:
    return await _get_creative_or_404(db, creative_id)


@router.patch("/{creative_id}", response_model=AdCreativeRead)
async def update_ad_creative(
    creative_id: UUID,
    payload: AdCreativeUpdate,
    db: AsyncSession = Depends(get_db),
) -> AdCreative:
    creative = await _get_creative_or_404(db, creative_id)
    changes = payload.model_dump(exclude_unset=True)
    await _validate_asset(db, changes)
    _validate_seen_order(
        changes.get("first_seen_at", creative.first_seen_at),
        changes.get("last_seen_at", creative.last_seen_at),
    )
    for field, value in changes.items():
        setattr(creative, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ad creative update conflicts with an existing fingerprint or record.",
        ) from exc
    await db.refresh(creative)
    return creative


@router.delete("/{creative_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ad_creative(
    creative_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    creative = await _get_creative_or_404(db, creative_id)
    for model, column in (
        (AdCreativeAssignment, AdCreativeAssignment.creative_id),
        (AdObservation, AdObservation.creative_id),
    ):
        count = await db.scalar(select(func.count()).select_from(model).where(column == creative_id))
        if count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ad creative has associated ads or observations and cannot be deleted.",
            )
    await db.delete(creative)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ad creative is referenced by other records and cannot be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
