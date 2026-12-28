from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.ad_observations import (
    AdObservationCreate,
    AdObservationRead,
    AdObservationUpdate,
)
from app.db.session import get_db
from app.models import (
    Ad,
    AdCreative,
    AdNetwork,
    AdObservation,
    Asset,
    CaptureRun,
    LandingPage,
    Publisher,
    PublisherPage,
)

router = APIRouter(prefix="/ad-observations", tags=["ad-observations"])


async def _get_observation_or_404(db: AsyncSession, observation_id: UUID) -> AdObservation:
    observation = await db.get(AdObservation, observation_id)
    if observation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ad observation not found.")
    return observation


async def _validate_references(db: AsyncSession, values: dict) -> None:
    for field, model, label in (
        ("ad_id", Ad, "Ad"),
        ("creative_id", AdCreative, "Ad creative"),
        ("publisher_id", Publisher, "Publisher"),
        ("publisher_page_id", PublisherPage, "Publisher page"),
        ("network_id", AdNetwork, "Ad network"),
        ("landing_page_id", LandingPage, "Landing page"),
        ("capture_run_id", CaptureRun, "Capture run"),
        ("evidence_asset_id", Asset, "Evidence asset"),
    ):
        if field in values and values[field] is not None and await db.get(model, values[field]) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found.")


def _validate_observed_range(observed_from: datetime | None, observed_to: datetime | None) -> None:
    if observed_from is not None and observed_to is not None and observed_to < observed_from:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="observed_to must be greater than or equal to observed_from.",
        )


@router.post("", response_model=AdObservationRead, status_code=status.HTTP_201_CREATED)
async def create_ad_observation(
    payload: AdObservationCreate,
    db: AsyncSession = Depends(get_db),
) -> AdObservation:
    values = payload.model_dump()
    await _validate_references(db, values)
    observation = AdObservation(**values)
    db.add(observation)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ad observation conflicts with a referenced record.",
        ) from exc
    await db.refresh(observation)
    return observation


@router.get("", response_model=list[AdObservationRead])
async def list_ad_observations(
    ad_id: UUID | None = None,
    creative_id: UUID | None = None,
    publisher_id: UUID | None = None,
    publisher_page_id: UUID | None = None,
    network_id: UUID | None = None,
    landing_page_id: UUID | None = None,
    capture_run_id: UUID | None = None,
    device_type: str | None = Query(default=None, min_length=1, max_length=30),
    detection_method: str | None = Query(default=None, min_length=1, max_length=80),
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[AdObservation]:
    _validate_observed_range(observed_from, observed_to)
    statement = select(AdObservation)
    for field, value in (
        (AdObservation.ad_id, ad_id),
        (AdObservation.creative_id, creative_id),
        (AdObservation.publisher_id, publisher_id),
        (AdObservation.publisher_page_id, publisher_page_id),
        (AdObservation.network_id, network_id),
        (AdObservation.landing_page_id, landing_page_id),
        (AdObservation.capture_run_id, capture_run_id),
        (AdObservation.device_type, device_type.strip() if device_type else None),
        (AdObservation.detection_method, detection_method.strip() if detection_method else None),
    ):
        if value is not None:
            statement = statement.where(field == value)
    if observed_from is not None:
        statement = statement.where(AdObservation.observed_at >= observed_from)
    if observed_to is not None:
        statement = statement.where(AdObservation.observed_at <= observed_to)
    statement = statement.order_by(AdObservation.observed_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{observation_id}", response_model=AdObservationRead)
async def get_ad_observation(
    observation_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AdObservation:
    return await _get_observation_or_404(db, observation_id)


@router.patch("/{observation_id}", response_model=AdObservationRead)
async def update_ad_observation(
    observation_id: UUID,
    payload: AdObservationUpdate,
    db: AsyncSession = Depends(get_db),
) -> AdObservation:
    observation = await _get_observation_or_404(db, observation_id)
    changes = payload.model_dump(exclude_unset=True)
    await _validate_references(db, changes)
    for field, value in changes.items():
        setattr(observation, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ad observation update conflicts with a referenced record.",
        ) from exc
    await db.refresh(observation)
    return observation


@router.delete("/{observation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ad_observation(
    observation_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    observation = await _get_observation_or_404(db, observation_id)
    await db.delete(observation)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ad observation is referenced by another record and cannot be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
