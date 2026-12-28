from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.offers import OfferCreate, OfferRead, OfferUpdate
from app.db.session import get_db
from app.models import Ad, Advertiser, LandingPage, Offer

router = APIRouter(prefix="/offers", tags=["offers"])


async def _get_offer_or_404(db: AsyncSession, offer_id: UUID) -> Offer:
    offer = await db.get(Offer, offer_id)
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    return offer


async def _validate_advertiser(db: AsyncSession, advertiser_id: UUID | None) -> None:
    if advertiser_id is not None and await db.get(Advertiser, advertiser_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Advertiser not found.")


def _offer_values(payload: OfferCreate | OfferUpdate) -> dict:
    values = payload.model_dump(exclude_unset=isinstance(payload, OfferUpdate))
    if "metadata" in values:
        values["extra_data"] = values.pop("metadata")
    return values


@router.post("", response_model=OfferRead, status_code=status.HTTP_201_CREATED)
async def create_offer(
    payload: OfferCreate,
    db: AsyncSession = Depends(get_db),
) -> Offer:
    await _validate_advertiser(db, payload.advertiser_id)
    offer = Offer(**_offer_values(payload))
    db.add(offer)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Offer conflicts with an existing record.") from exc
    await db.refresh(offer)
    return offer


@router.get("", response_model=list[OfferRead])
async def list_offers(
    offer_status: str | None = Query(default=None, alias="status", pattern="^(unverified|active|paused|rejected|archived)$"),
    country_code: str | None = Query(default=None, min_length=2, max_length=2),
    vertical: str | None = Query(default=None, min_length=1, max_length=120),
    search: str | None = Query(default=None, min_length=1, max_length=250),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[Offer]:
    statement = select(Offer)
    if offer_status:
        statement = statement.where(Offer.status == offer_status)
    if country_code:
        statement = statement.where(Offer.country_code == country_code.upper())
    if vertical:
        statement = statement.where(Offer.vertical.ilike(vertical.strip()))
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            Offer.name.ilike(term) | Offer.primary_domain.ilike(term) | Offer.angle.ilike(term)
        )
    statement = statement.order_by(Offer.updated_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{offer_id}", response_model=OfferRead)
async def get_offer(offer_id: UUID, db: AsyncSession = Depends(get_db)) -> Offer:
    return await _get_offer_or_404(db, offer_id)


@router.patch("/{offer_id}", response_model=OfferRead)
async def update_offer(
    offer_id: UUID,
    payload: OfferUpdate,
    db: AsyncSession = Depends(get_db),
) -> Offer:
    offer = await _get_offer_or_404(db, offer_id)
    changes = _offer_values(payload)
    if "advertiser_id" in changes:
        await _validate_advertiser(db, changes["advertiser_id"])
    for field, value in changes.items():
        setattr(offer, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Offer update conflicts with an existing record.") from exc
    await db.refresh(offer)
    return offer


@router.delete("/{offer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_offer(offer_id: UUID, db: AsyncSession = Depends(get_db)) -> Response:
    offer = await _get_offer_or_404(db, offer_id)
    for model, column in ((Ad, Ad.offer_id), (LandingPage, LandingPage.offer_id)):
        count = await db.scalar(select(func.count()).select_from(model).where(column == offer_id))
        if count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Offer has associated ads or landing pages. Archive it instead of deleting it.",
            )
    await db.delete(offer)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Offer is referenced by other records and cannot be deleted.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
