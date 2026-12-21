from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.object_storage import ObjectStorageError, ObjectStorageNotConfigured, create_download_url
from app.models import (
    Ad, AdCreative, AdNetwork, AdObservation,
    Advertiser, AgentLog, Asset, CaptureRun, LandingPage, Offer, Publisher,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _asset_url(public_url, storage_provider, storage_key):
    if public_url:
        return public_url
    if storage_provider == "s3" and storage_key:
        try:
            return create_download_url(storage_key)
        except (ObjectStorageError, ObjectStorageNotConfigured):
            return None
    return None


def _serialize_observation_row(row) -> dict[str, Any]:
    item = dict(row)
    if item.get("observed_at") is not None:
        item["observed_at"] = item["observed_at"].isoformat()
    for key in ("observation_id", "creative_id", "landing_page_id", "ad_id",
                "evidence_asset_id", "publisher_id", "network_id"):
        if item.get(key) is not None:
            item[key] = str(item[key])
    item["creative_image_url"] = _asset_url(
        item.get("creative_image_url"),
        item.pop("creative_storage_provider", None),
        item.pop("creative_storage_key", None),
    )
    item["evidence_screenshot_url"] = _asset_url(
        item.pop("evidence_public_url", None),
        item.pop("evidence_storage_provider", None),
        item.pop("evidence_storage_key", None),
    )
    return item


def _observation_statement():
    evidence = aliased(Asset)
    return (
        select(
            AdObservation.id.label("observation_id"),
            AdObservation.observed_at,
            AdObservation.device_type,
            AdObservation.viewport_width,
            AdObservation.viewport_height,
            AdObservation.source_url,
            AdObservation.raw_metadata,
            AdObservation.detection_method,
            AdObservation.detection_confidence,
            AdCreative.id.label("creative_id"),
            AdCreative.title,
            AdCreative.description,
            AdCreative.call_to_action,
            AdCreative.format,
            AdCreative.language,
            AdCreative.device_hint,
            Asset.public_url.label("creative_image_url"),
            Asset.storage_provider.label("creative_storage_provider"),
            Asset.storage_key.label("creative_storage_key"),
            AdObservation.evidence_asset_id.label("evidence_asset_id"),
            evidence.public_url.label("evidence_public_url"),
            evidence.storage_provider.label("evidence_storage_provider"),
            evidence.storage_key.label("evidence_storage_key"),
            Publisher.id.label("publisher_id"),
            Publisher.name.label("publisher_name"),
            Publisher.domain.label("publisher_domain"),
            Publisher.country_code,
            AdNetwork.id.label("network_id"),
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
        .outerjoin(evidence, evidence.id == AdObservation.evidence_asset_id)
        .outerjoin(AdNetwork, AdNetwork.id == AdObservation.network_id)
        .outerjoin(LandingPage, LandingPage.id == AdObservation.landing_page_id)
        .outerjoin(Advertiser, Advertiser.id == Ad.advertiser_id)
        .outerjoin(Offer, Offer.id == Ad.offer_id)
    )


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
    publisher_id: UUID | None = None,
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

    statement = _observation_statement()
    if country_code:
        statement = statement.where(Publisher.country_code == country_code.upper())
    if network_id:
        statement = statement.where(AdObservation.network_id == network_id)
    if publisher_id:
        statement = statement.where(AdObservation.publisher_id == publisher_id)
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
    items = [_serialize_observation_row(row) for row in result.mappings().all()]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/overview")
async def dashboard_overview(
    country_code: str | None = Query(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Indicators and recent activity from real stored data; zeroes when empty."""
    now = datetime.now(timezone.utc)
    base = select(AdObservation).join(Publisher, Publisher.id == AdObservation.publisher_id)
    if country_code:
        base = base.where(Publisher.country_code == country_code.upper())

    async def count_since(delta: timedelta) -> int:
        stmt = select(func.count()).select_from(
            base.where(AdObservation.observed_at >= now - delta).subquery()
        )
        return int((await db.scalar(stmt)) or 0)

    totals = await dashboard_summary(db)
    last_observed = await db.scalar(
        select(func.max(AdObservation.observed_at)).select_from(base.subquery())
    )

    async def grouped(label_column, join_model=None, join_on=None):
        stmt = (
            select(label_column.label("label"), func.count().label("observations"))
            .select_from(AdObservation)
            .join(Publisher, Publisher.id == AdObservation.publisher_id)
        )
        if join_model is not None:
            stmt = stmt.outerjoin(join_model, join_on)
        stmt = (stmt
            .group_by(label_column)
            .order_by(func.count().desc())
            .limit(10)
        )
        if country_code:
            stmt = stmt.where(Publisher.country_code == country_code.upper())
        result = await db.execute(stmt)
        return [
            {"label": row["label"], "observations": int(row["observations"])}
            for row in result.mappings().all()
        ]

    by_network = await grouped(AdNetwork.name, AdNetwork, AdNetwork.id == AdObservation.network_id)
    by_publisher = await grouped(Publisher.name)
    device_stmt = (
        select(AdObservation.device_type.label("label"), func.count().label("observations"))
        .join(Publisher, Publisher.id == AdObservation.publisher_id)
        .group_by(AdObservation.device_type)
        .order_by(func.count().desc())
    )
    if country_code:
        device_stmt = device_stmt.where(Publisher.country_code == country_code.upper())
    by_device = [
        {"label": row["label"], "observations": int(row["observations"])}
        for row in (await db.execute(device_stmt)).mappings().all()
    ]

    day_column = func.date_trunc("day", AdObservation.observed_at)
    daily_stmt = (
        select(day_column.label("day"), func.count().label("observations"))
        .join(Publisher, Publisher.id == AdObservation.publisher_id)
        .where(AdObservation.observed_at >= now - timedelta(days=14))
        .group_by(day_column)
        .order_by(day_column)
    )
    if country_code:
        daily_stmt = daily_stmt.where(Publisher.country_code == country_code.upper())
    by_day = [
        {
            "day": row["day"].date().isoformat() if hasattr(row["day"], "date") else str(row["day"]),
            "observations": int(row["observations"]),
        }
        for row in (await db.execute(daily_stmt)).mappings().all()
    ]

    recent_stmt = _observation_statement().order_by(AdObservation.observed_at.desc()).limit(10)
    if country_code:
        recent_stmt = recent_stmt.where(Publisher.country_code == country_code.upper())
    recent_observations = [
        _serialize_observation_row(row)
        for row in (await db.execute(recent_stmt)).mappings().all()
    ]

    runs_result = await db.execute(
        select(CaptureRun).order_by(CaptureRun.started_at.desc()).limit(10)
    )
    recent_runs = [
        {
            "run_id": str(run.id),
            "status": run.status,
            "worker_name": run.worker_name,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "pages_checked": run.pages_checked,
            "ads_detected": run.ads_detected,
            "error_code": run.error_code,
        }
        for run in runs_result.scalars().all()
    ]
    logs_result = await db.execute(
        select(AgentLog).order_by(AgentLog.created_at.desc()).limit(10)
    )
    recent_agent_logs = [
        {
            "agent_name": log.agent_name,
            "level": log.level,
            "event_type": log.event_type,
            "message": log.message,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in logs_result.scalars().all()
    ]
    return {
        "totals": totals,
        "observations_24h": await count_since(timedelta(hours=24)),
        "observations_7d": await count_since(timedelta(days=7)),
        "last_observed_at": last_observed.isoformat() if last_observed else None,
        "by_network": by_network,
        "by_publisher": by_publisher,
        "by_device": by_device,
        "observations_by_day": by_day,
        "recent_observations": recent_observations,
        "recent_runs": recent_runs,
        "recent_agent_logs": recent_agent_logs,
    }


@router.get("/ads/{ad_id}")
async def dashboard_ad_detail(ad_id: UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One ad with its full observation history and evidence links."""
    ad = await db.get(Ad, ad_id)
    if ad is None:
        raise HTTPException(status_code=404, detail="Ad not found.")
    statement = (
        _observation_statement()
        .where(AdObservation.ad_id == ad_id)
        .order_by(AdObservation.observed_at.desc())
        .limit(200)
    )
    observations = [
        _serialize_observation_row(row)
        for row in (await db.execute(statement)).mappings().all()
    ]
    latest = observations[0] if observations else {}
    return {
        "ad_id": str(ad.id),
        "status": ad.status,
        "external_id": ad.external_id,
        "first_seen_at": ad.first_seen_at.isoformat() if ad.first_seen_at else None,
        "last_seen_at": ad.last_seen_at.isoformat() if ad.last_seen_at else None,
        "title": latest.get("title"),
        "description": latest.get("description"),
        "call_to_action": latest.get("call_to_action"),
        "creative_image_url": latest.get("creative_image_url"),
        "network_name": latest.get("network_name"),
        "advertiser_name": latest.get("advertiser_name"),
        "offer_name": latest.get("offer_name"),
        "landing_page_url": latest.get("landing_page_url"),
        "observation_count": len(observations),
        "publishers": sorted({o["publisher_domain"] for o in observations if o.get("publisher_domain")}),
        "devices": sorted({o["device_type"] for o in observations if o.get("device_type")}),
        "observations": observations,
    }


AGENT_ROSTER = [
    ("orchestrator", "00 · Orquestrador", ("orchestrator", "orquestrador")),
    ("scout", "01 · Scout", ("scout",)),
    ("hunter", "02 · Hunter", ("hunter",)),
    ("capture", "03 · Capture", ("capture", "worker")),
    ("landing_inspector", "04 · Landing Inspector", ("landing",)),
    ("quality_control", "05 · Quality Control", ("quality", "qc")),
    ("analyst", "06 · Analyst", ("analyst",)),
]


@router.get("/agents")
async def dashboard_agents(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Seven-agent roster with last reported activity from real agent logs.

    The Muse coordination queue lives in the orchestrator runtime, not this
    database, so agents without logs are reported as never reported instead
    of inventing a status.
    """
    logs_result = await db.execute(
        select(AgentLog).order_by(AgentLog.created_at.desc()).limit(500)
    )
    logs = list(logs_result.scalars().all())
    agents = []
    for role, name, aliases in AGENT_ROSTER:
        matched = [
            log for log in logs
            if any(alias in log.agent_name.lower() for alias in aliases)
        ]
        last = matched[0] if matched else None
        agents.append({
            "role": role,
            "name": name,
            "reported": last is not None,
            "last_event_type": last.event_type if last else None,
            "last_message": last.message if last else None,
            "last_level": last.level if last else None,
            "last_seen_at": last.created_at.isoformat() if last and last.created_at else None,
            "log_count": len(matched),
        })
    return {"agents": agents, "source": "agent_logs"}


@router.get("/operations")
async def dashboard_operations(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Capture queue, runs and failures from real stored data."""
    from app.models import CaptureJob, PublisherPage

    async def by_status(model):
        result = await db.execute(
            select(model.status.label("label"), func.count().label("count"))
            .group_by(model.status)
        )
        return {row["label"]: int(row["count"]) for row in result.mappings().all()}

    jobs_result = await db.execute(
        select(CaptureJob, PublisherPage.url.label("page_url"))
        .outerjoin(PublisherPage, PublisherPage.id == CaptureJob.publisher_page_id)
        .order_by(CaptureJob.scheduled_at.desc())
        .limit(50)
    )
    jobs = [
        {
            "job_id": str(job.id),
            "status": job.status,
            "priority": job.priority,
            "attempts": job.attempts,
            "max_attempts": job.max_attempts,
            "scheduled_at": job.scheduled_at.isoformat() if job.scheduled_at else None,
            "page_url": page_url,
        }
        for job, page_url in jobs_result.all()
    ]
    runs_result = await db.execute(
        select(CaptureRun).order_by(CaptureRun.started_at.desc()).limit(50)
    )
    runs = [
        {
            "run_id": str(run.id),
            "status": run.status,
            "worker_name": run.worker_name,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "pages_checked": run.pages_checked,
            "ads_detected": run.ads_detected,
            "error_code": run.error_code,
            "error_message": run.error_message,
        }
        for run in runs_result.scalars().all()
    ]
    failures_result = await db.execute(
        select(AgentLog)
        .where(AgentLog.level.in_(("error", "warning")))
        .order_by(AgentLog.created_at.desc())
        .limit(50)
    )
    failures = [
        {
            "agent_name": log.agent_name,
            "level": log.level,
            "event_type": log.event_type,
            "message": log.message,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in failures_result.scalars().all()
    ]
    return {
        "jobs_by_status": await by_status(CaptureJob),
        "runs_by_status": await by_status(CaptureRun),
        "queue": [job for job in jobs if job["status"] in ("queued", "running")],
        "recent_jobs": jobs,
        "recent_runs": runs,
        "failures": failures,
    }
