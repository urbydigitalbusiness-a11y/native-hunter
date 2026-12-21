from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.object_storage import ObjectStorageError, ObjectStorageNotConfigured, create_download_url
from app.models import (
    Ad, AdCreative, AdNetwork, AdObservation,
    Advertiser, Asset, LandingPage, Offer, Publisher,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
async def dashboard_summary(db: AsyncSession = Depends(get_db)) -> dict[str, int]:
    """Return live database totals; empty databases correctly return zeroes."""
    queries = {
        "observations": select(func.count()).select_from(AdObservation),
        "ads": select(func.count(func.distinct(AdObservation.ad_id))).select_from(AdObservation),
        "creatives": select(func.count()).select_from(AdCreative),
        "offers": select(func.count()).select_from(Offer),
        "publishers": select(func.count()).select_from(Publisher),
        "landing_pages": select(func.count()).select_from(LandingPage),
        "networks": select(func.count()).select_from(AdNetwork),
    }
    totals: dict[str, int] = {}
    for key, statement in queries.items():
        totals[key] = int((await db.scalar(statement)) or 0)
    return totals


@router.get("/library")
async def dashboard_ad_library(
    search: str | None = Query(default=None, min_length=1, max_length=255),
    country_code: str | None = Query(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
    network_id: UUID | None = None,
    device_type: str | None = Query(default=None, min_length=1, max_length=30),
    domain: str | None = Query(default=None, min_length=1, max_length=255),
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Search observed ads with their creative, publisher, network and destination evidence."""
    if observed_from and observed_to and observed_to < observed_from:
        raise HTTPException(status_code=422, detail="observed_to must be greater than or equal to observed_from.")

    statement = (
        select(
            AdObservation.id.label("observation_id"),
            AdObservation.observed_at,
            AdObservation.device_type,
            AdObservation.viewport_width,
            AdObservation.viewport_height,
            AdObservation.source_url,
            AdObservation.raw_metadata,
            AdCreative.id.label("creative_id"),
            AdCreative.title,
            AdCreative.description,
            AdCreative.format,
            AdCreative.language,
            AdCreative.device_hint,
            Asset.public_url.label("creative_image_url"),
            Asset.storage_provider.label("creative_storage_provider"),
            Asset.storage_key.label("creative_storage_key"),
            AdObservation.evidence_asset_id.label("evidence_asset_id"),
            Publisher.name.label("publisher_name"),
            Publisher.domain.label("publisher_domain"),
            Publisher.country_code,
            AdNetwork.name.label("network_name"),
            LandingPage.id.label("landing_page_id"),
            LandingPage.final_url.label("landing_page_url"),
            LandingPage.domain.label("landing_page_domain"),
            LandingPage.inspection_status,
            LandingPage.extra_data.label("landing_page_metadata"),
            Ad.id.label("ad_id"),
            Advertiser.name.label("advertiser_name"),
            Offer.name.label("offer_name"),
        )
        .join(AdCreative, AdCreative.id == AdObservation.creative_id)
        .join(Publisher, Publisher.id == AdObservation.publisher_id)
        .join(Ad, Ad.id == AdObservation.ad_id)
        .outerjoin(Asset, Asset.id == AdCreative.image_asset_id)
        .outerjoin(AdNetwork, AdNetwork.id == AdObservation.network_id)
        .outerjoin(LandingPage, LandingPage.id == AdObservation.landing_page_id)
        .outerjoin(Advertiser, Advertiser.id == Ad.advertiser_id)
        .outerjoin(Offer, Offer.id == Ad.offer_id)
    )
    if country_code:
        statement = statement.where(Publisher.country_code == country_code.upper())
    if network_id:
        statement = statement.where(AdObservation.network_id == network_id)
    if device_type:
        statement = statement.where(AdObservation.device_type == device_type.strip().lower())
    if domain:
        term = domain.strip().lower()
        statement = statement.where(
            or_(Publisher.domain == term, LandingPage.domain == term)
        )
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                AdCreative.title.ilike(term),
                AdCreative.description.ilike(term),
                Publisher.name.ilike(term),
                Publisher.domain.ilike(term),
                LandingPage.domain.ilike(term),
                LandingPage.final_url.ilike(term),
                Offer.name.ilike(term),
                Advertiser.name.ilike(term),
            )
        )
    if observed_from:
        statement = statement.where(AdObservation.observed_at >= observed_from)
    if observed_to:
        statement = statement.where(AdObservation.observed_at <= observed_to)

    count_statement = select(func.count()).select_from(statement.order_by(None).subquery())
    total = int((await db.scalar(count_statement)) or 0)
    statement = statement.order_by(AdObservation.observed_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    items = []
    for row in result.mappings().all():
        item = dict(row)
        for key in ("observed_at",):
            if item.get(key) is not None:
                item[key] = item[key].isoformat()
        for key in ("observation_id", "creative_id", "landing_page_id", "ad_id", "evidence_asset_id"):
            if item.get(key) is not None:
                item[key] = str(item[key])
        storage_key = item.pop("creative_storage_key", None)
        storage_provider = item.pop("creative_storage_provider", None)
        if not item.get("creative_image_url") and storage_provider == "s3" and storage_key:
            try:
                item["creative_image_url"] = create_download_url(storage_key)
            except (ObjectStorageError, ObjectStorageNotConfigured):
                item["creative_image_url"] = None
        items.append(item)
    return {"items": items, "total": total, "limit": limit, "offset": offset}
