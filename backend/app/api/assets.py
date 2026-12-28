from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.assets import AssetCreate, AssetRead, AssetUpdate
from app.db.session import get_db
from app.models import AdCreative, AdObservation, Asset, LandingPage

router = APIRouter(prefix="/assets", tags=["assets"])


async def _get_asset_or_404(db: AsyncSession, asset_id: UUID) -> Asset:
    asset = await db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found.")
    return asset


def _values(payload: AssetCreate | AssetUpdate) -> dict:
    values = payload.model_dump(exclude_unset=isinstance(payload, AssetUpdate))
    if "metadata" in values:
        values["extra_data"] = values.pop("metadata")
    return values


@router.post("", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
async def create_asset(payload: AssetCreate, db: AsyncSession = Depends(get_db)) -> Asset:
    asset = Asset(**_values(payload))
    db.add(asset)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An asset with this SHA-256 already exists or the asset conflicts with another record.",
        ) from exc
    await db.refresh(asset)
    return asset


@router.get("", response_model=list[AssetRead])
async def list_assets(
    asset_type: str | None = Query(default=None, min_length=1, max_length=40),
    mime_type: str | None = Query(default=None, min_length=1, max_length=120),
    storage_provider: str | None = Query(default=None, min_length=1, max_length=40),
    sha256: str | None = Query(default=None, min_length=64, max_length=64),
    search: str | None = Query(default=None, min_length=1, max_length=255),
    captured_after: datetime | None = None,
    captured_before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[Asset]:
    if captured_after and captured_before and captured_before < captured_after:
        raise HTTPException(status_code=422, detail="captured_before must be greater than or equal to captured_after.")
    statement = select(Asset)
    if asset_type:
        statement = statement.where(Asset.asset_type == asset_type.strip().lower())
    if mime_type:
        statement = statement.where(Asset.mime_type == mime_type.strip().lower())
    if storage_provider:
        statement = statement.where(Asset.storage_provider == storage_provider.strip().lower())
    if sha256:
        normalized_hash = sha256.strip().lower()
        if len(normalized_hash) != 64 or any(char not in "0123456789abcdef" for char in normalized_hash):
            raise HTTPException(status_code=422, detail="sha256 must be a 64-character hexadecimal digest.")
        statement = statement.where(Asset.sha256 == normalized_hash)
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            Asset.storage_key.ilike(term)
            | Asset.public_url.ilike(term)
            | Asset.mime_type.ilike(term)
        )
    if captured_after:
        statement = statement.where(Asset.captured_at >= captured_after)
    if captured_before:
        statement = statement.where(Asset.captured_at <= captured_before)
    statement = statement.order_by(Asset.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{asset_id}", response_model=AssetRead)
async def get_asset(asset_id: UUID, db: AsyncSession = Depends(get_db)) -> Asset:
    return await _get_asset_or_404(db, asset_id)


@router.patch("/{asset_id}", response_model=AssetRead)
async def update_asset(
    asset_id: UUID,
    payload: AssetUpdate,
    db: AsyncSession = Depends(get_db),
) -> Asset:
    asset = await _get_asset_or_404(db, asset_id)
    for field, value in _values(payload).items():
        setattr(asset, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Asset update conflicts with an existing SHA-256 or another record.",
        ) from exc
    await db.refresh(asset)
    return asset


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(asset_id: UUID, db: AsyncSession = Depends(get_db)) -> Response:
    asset = await _get_asset_or_404(db, asset_id)
    references = (
        (AdCreative, AdCreative.image_asset_id),
        (LandingPage, LandingPage.latest_text_asset_id),
        (AdObservation, AdObservation.evidence_asset_id),
    )
    for model, column in references:
        count = await db.scalar(select(func.count()).select_from(model).where(column == asset_id))
        if count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Asset is referenced by a creative, landing page, or observation and cannot be deleted.",
            )
    await db.delete(asset)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Asset is referenced and cannot be deleted.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
