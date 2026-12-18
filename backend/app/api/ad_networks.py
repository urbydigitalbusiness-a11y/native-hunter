from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.ad_networks import AdNetworkCreate, AdNetworkRead, AdNetworkUpdate
from app.db.session import get_db
from app.models import Ad, AdNetwork, AdObservation

router = APIRouter(prefix="/ad-networks", tags=["ad-networks"])


@router.post("", response_model=AdNetworkRead, status_code=status.HTTP_201_CREATED)
async def create_ad_network(
    payload: AdNetworkCreate,
    db: AsyncSession = Depends(get_db),
) -> AdNetwork:
    network = AdNetwork(**payload.model_dump())
    db.add(network)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An ad network with this name already exists.",
        ) from exc
    await db.refresh(network)
    return network


@router.get("", response_model=list[AdNetworkRead])
async def list_ad_networks(
    network_status: str | None = Query(default=None, alias="status", pattern="^(active|paused|disabled)$"),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[AdNetwork]:
    statement = select(AdNetwork)
    if network_status:
        statement = statement.where(AdNetwork.status == network_status)
    if search:
        statement = statement.where(AdNetwork.name.ilike(f"%{search.strip()}%"))
    statement = statement.order_by(AdNetwork.name.asc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{network_id}", response_model=AdNetworkRead)
async def get_ad_network(
    network_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AdNetwork:
    network = await db.get(AdNetwork, network_id)
    if network is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ad network not found.")
    return network


@router.patch("/{network_id}", response_model=AdNetworkRead)
async def update_ad_network(
    network_id: UUID,
    payload: AdNetworkUpdate,
    db: AsyncSession = Depends(get_db),
) -> AdNetwork:
    network = await db.get(AdNetwork, network_id)
    if network is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ad network not found.")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(network, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The requested update conflicts with an existing ad network.",
        ) from exc
    await db.refresh(network)
    return network


@router.delete("/{network_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ad_network(
    network_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    network = await db.get(AdNetwork, network_id)
    if network is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ad network not found.")

    for model, column in (
        (Ad, Ad.network_id),
        (AdObservation, AdObservation.network_id),
    ):
        count = await db.scalar(select(func.count()).select_from(model).where(column == network_id))
        if count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ad network has associated ads or observations. Disable it instead of deleting it.",
            )

    await db.delete(network)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ad network is referenced by other records and cannot be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
