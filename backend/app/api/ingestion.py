from __future__ import annotations

import hashlib
import json
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.ad_observations import AdObservationRead
from app.api.capture_pipeline import require_pipeline_token
from app.api.schemas.ingestion import IngestionCreate
from app.db.session import get_db
from app.core.config import get_settings
from app.models import (
    Ad, AdCreative, AdCreativeAssignment, AdNetwork, AdObservation, Advertiser,
    Asset, CaptureRun, LandingPage, Offer, Publisher, PublisherPage,
)
from app.muse_agents.safety import domain_allowed

router = APIRouter(prefix="/ingestion", tags=["agent-ingestion"])


def _creative_fingerprint(values: dict) -> str:
    fingerprint_fields = {
        "title": values.get("title"),
        "description": values.get("description"),
        "call_to_action": values.get("call_to_action"),
        "image_asset_id": str(values["image_asset_id"]) if values.get("image_asset_id") else None,
        "format": values.get("format"),
        "language": values.get("language"),
        "device_hint": values.get("device_hint"),
    }
    canonical = json.dumps(fingerprint_fields, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def _require(db: AsyncSession, model, object_id: UUID | None, label: str):
    if object_id is None:
        return None
    record = await db.get(model, object_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"{label} not found.")
    return record


async def _existing_ingestion(db: AsyncSession, key: str):
    statement = select(AdObservation).where(
        AdObservation.raw_metadata["ingestion_idempotency_key"].as_string() == key
    )
    result = await db.execute(statement)
    return result.scalars().first()


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_pipeline_token)])
async def ingest_agent_capture(
    payload: IngestionCreate,
    db: AsyncSession = Depends(get_db),
):
    key = payload.idempotency_key
    try:
        # Serialize concurrent retries for the same key within PostgreSQL.
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})
        existing = await _existing_ingestion(db, key)
        if existing is not None:
            return {
                "observation": AdObservationRead.model_validate(existing).model_dump(mode="json"),
                "ad_id": str(existing.ad_id),
                "creative_id": str(existing.creative_id),
                "duplicate": True,
            }

        observation_values = payload.observation.model_dump()
        page = await _require(db, PublisherPage, observation_values["publisher_page_id"], "Publisher page")
        network = await _require(db, AdNetwork, observation_values["network_id"], "Ad network")
        publisher = await _require(db, Publisher, page.publisher_id, "Publisher")
        if page.status != "active" or publisher.monitoring_status != "active":
            raise HTTPException(status_code=422, detail="Publisher and page must be active for ingestion.")
        if publisher.country_code != get_settings().capture_country_code:
            raise HTTPException(status_code=422, detail="Publisher is outside the configured capture country.")
        if network.status != "active":
            raise HTTPException(status_code=422, detail="Ad network must be active for ingestion.")
        if not domain_allowed(observation_values["source_url"], [publisher.domain]):
            raise HTTPException(status_code=422, detail="Source URL must belong to the publisher domain.")
        run = await _require(db, CaptureRun, observation_values.get("capture_run_id"), "Capture run")
        if run is not None and run.publisher_page_id is not None and run.publisher_page_id != page.id:
            raise HTTPException(status_code=422, detail="Capture run does not belong to the supplied publisher page.")

        ad_values = payload.ad.model_dump()
        advertiser = await _require(db, Advertiser, ad_values.get("advertiser_id"), "Advertiser")
        offer = await _require(db, Offer, ad_values.get("offer_id"), "Offer")
        creative_values = payload.creative.model_dump()
        image_asset = await _require(db, Asset, creative_values.get("image_asset_id"), "Creative image asset")
        evidence_asset = await _require(db, Asset, observation_values.get("evidence_asset_id"), "Evidence asset")
        landing_page = await _require(db, LandingPage, observation_values.get("landing_page_id"), "Landing page")
        if offer is not None and advertiser is not None and offer.advertiser_id not in (None, advertiser.id):
            raise HTTPException(status_code=422, detail="Offer does not belong to the supplied advertiser.")

        fingerprint = creative_values.get("fingerprint") or _creative_fingerprint(creative_values)
        creative = await db.scalar(select(AdCreative).where(AdCreative.fingerprint == fingerprint))
        now = observation_values["observed_at"]
        if creative is None:
            creative = AdCreative(
                fingerprint=fingerprint,
                title=creative_values.get("title"),
                description=creative_values.get("description"),
                call_to_action=creative_values.get("call_to_action"),
                image_asset_id=image_asset.id if image_asset else None,
                format=creative_values.get("format"),
                language=creative_values.get("language"),
                device_hint=creative_values.get("device_hint"),
                first_seen_at=now,
                last_seen_at=now,
                raw_payload=creative_values.get("raw_payload") or {},
            )
            db.add(creative)
            await db.flush()
        else:
            if creative.first_seen_at is None or now < creative.first_seen_at:
                creative.first_seen_at = now
            if creative.last_seen_at is None or now > creative.last_seen_at:
                creative.last_seen_at = now
            if creative.image_asset_id is None and image_asset is not None:
                creative.image_asset_id = image_asset.id

        external_id = ad_values.get("external_id")
        if not external_id:
            identity = "|".join([
                str(network.id),
                str(advertiser.id) if advertiser else "",
                str(offer.id) if offer else "",
                fingerprint,
            ])
            external_id = "agent:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
        ad = await db.scalar(select(Ad).where(
            Ad.network_id == network.id,
            Ad.external_id == external_id,
        ))
        if ad is None:
            ad = Ad(
                advertiser_id=advertiser.id if advertiser else None,
                offer_id=offer.id if offer else None,
                network_id=network.id,
                external_id=external_id,
                status="active",
                first_seen_at=now,
                last_seen_at=now,
                extra_data=ad_values.get("metadata") or {},
            )
            db.add(ad)
            await db.flush()
        else:
            if ad.first_seen_at is None or now < ad.first_seen_at:
                ad.first_seen_at = now
            if ad.last_seen_at is None or now > ad.last_seen_at:
                ad.last_seen_at = now
            if ad.advertiser_id is None and advertiser is not None:
                ad.advertiser_id = advertiser.id
            if ad.offer_id is None and offer is not None:
                ad.offer_id = offer.id

        assignment = await db.get(AdCreativeAssignment, (ad.id, creative.id))
        if assignment is None:
            db.add(AdCreativeAssignment(ad_id=ad.id, creative_id=creative.id, first_seen_at=now, last_seen_at=now))
        else:
            if assignment.first_seen_at is None or now < assignment.first_seen_at:
                assignment.first_seen_at = now
            if assignment.last_seen_at is None or now > assignment.last_seen_at:
                assignment.last_seen_at = now

        raw_metadata = dict(observation_values.get("raw_metadata") or {})
        raw_metadata["ingestion_idempotency_key"] = key
        observation = AdObservation(
            ad_id=ad.id,
            creative_id=creative.id,
            publisher_id=page.publisher_id,
            publisher_page_id=page.id,
            network_id=network.id,
            source_url=observation_values["source_url"],
            observed_at=now,
            device_type=observation_values.get("device_type"),
            viewport_width=observation_values.get("viewport_width"),
            viewport_height=observation_values.get("viewport_height"),
            placement_label=observation_values.get("placement_label"),
            position_hint=observation_values.get("position_hint"),
            landing_page_id=landing_page.id if landing_page else None,
            capture_run_id=run.id if run else None,
            evidence_asset_id=evidence_asset.id if evidence_asset else None,
            detection_method=observation_values.get("detection_method"),
            detection_confidence=observation_values.get("detection_confidence"),
            raw_metadata=raw_metadata,
        )
        db.add(observation)
        await db.commit()
        await db.refresh(observation)
        return {
            "observation": AdObservationRead.model_validate(observation).model_dump(mode="json"),
            "ad_id": str(ad.id),
            "creative_id": str(creative.id),
            "duplicate": False,
        }
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Ingestion conflicts with an existing record.") from exc
    except Exception:
        await db.rollback()
        raise
