from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.capture_pipeline import require_pipeline_token
from app.api.schemas.landing_pages import LandingPageCreate, LandingPageRead, LandingPageUpdate
from app.db.session import get_db
from app.models import AdObservation, Asset, CaptureRun, LandingPage, Offer, RedirectEvent

router = APIRouter(prefix="/landing-pages", tags=["landing-pages"])


async def _get_landing_page_or_404(db: AsyncSession, landing_page_id: UUID) -> LandingPage:
    page = await db.get(LandingPage, landing_page_id)
    if page is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Landing page not found.")
    return page


async def _validate_references(db: AsyncSession, offer_id: UUID | None, asset_id: UUID | None) -> None:
    if offer_id is not None and await db.get(Offer, offer_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    if asset_id is not None and await db.get(Asset, asset_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found.")


def _values(payload: LandingPageCreate | LandingPageUpdate) -> dict:
    values = payload.model_dump(exclude_unset=isinstance(payload, LandingPageUpdate))
    if "metadata" in values:
        values["extra_data"] = values.pop("metadata")
    return values


@router.post("", response_model=LandingPageRead, status_code=status.HTTP_201_CREATED)
async def create_landing_page(
    payload: LandingPageCreate,
    db: AsyncSession = Depends(get_db),
) -> LandingPage:
    values = _values(payload)
    await _validate_references(db, values.get("offer_id"), values.get("latest_text_asset_id"))
    if values.get("domain") is None:
        from urllib.parse import urlsplit
        values["domain"] = urlsplit(values["final_url"] or values["original_url"]).hostname
    page = LandingPage(**values)
    db.add(page)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Landing page conflicts with an existing normalized URL or referenced record.",
        ) from exc
    await db.refresh(page)
    return page


@router.post("/resolve", response_model=LandingPageRead, dependencies=[Depends(require_pipeline_token)])
async def resolve_landing_page(
    payload: LandingPageCreate,
    db: AsyncSession = Depends(get_db),
) -> LandingPage:
    """Create or refresh a landing page record, serialized by normalized destination URL."""
    values = _values(payload)
    normalized = values.get("normalized_final_url") or values.get("final_url") or values["original_url"]
    values["normalized_final_url"] = normalized
    if values.get("domain") is None:
        from urllib.parse import urlsplit
        values["domain"] = urlsplit(values.get("final_url") or values["original_url"]).hostname
    await _validate_references(db, values.get("offer_id"), values.get("latest_text_asset_id"))
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:destination, 0))"),
        {"destination": normalized},
    )
    page = await db.scalar(select(LandingPage).where(LandingPage.normalized_final_url == normalized))
    if page is None:
        page = LandingPage(**values)
        db.add(page)
    else:
        page.original_url = values["original_url"]
        for field in (
            "final_url", "domain", "http_status", "content_type",
            "last_captured_at", "inspection_status",
        ):
            if values.get(field) is not None:
                setattr(page, field, values[field])
        incoming_metadata = values.get("extra_data") or {}
        page.extra_data = {**(page.extra_data or {}), **incoming_metadata}
        if page.first_captured_at is None and values.get("first_captured_at"):
            page.first_captured_at = values["first_captured_at"]
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Landing page resolution conflicts with an existing record.") from exc
    await db.refresh(page)
    return page


@router.get("", response_model=list[LandingPageRead])
async def list_landing_pages(
    offer_id: UUID | None = None,
    domain: str | None = Query(default=None, min_length=1, max_length=255),
    inspection_status: str | None = Query(default=None, min_length=1, max_length=30),
    search: str | None = Query(default=None, min_length=1, max_length=250),
    captured_after: datetime | None = None,
    captured_before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[LandingPage]:
    if captured_after and captured_before and captured_before < captured_after:
        raise HTTPException(status_code=422, detail="captured_before must be greater than or equal to captured_after.")
    statement = select(LandingPage)
    if offer_id is not None:
        statement = statement.where(LandingPage.offer_id == offer_id)
    if domain:
        statement = statement.where(LandingPage.domain == domain.strip().lower())
    if inspection_status:
        statement = statement.where(LandingPage.inspection_status == inspection_status.strip().lower())
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            LandingPage.original_url.ilike(term)
            | LandingPage.final_url.ilike(term)
            | LandingPage.domain.ilike(term)
        )
    if captured_after:
        statement = statement.where(LandingPage.last_captured_at >= captured_after)
    if captured_before:
        statement = statement.where(LandingPage.last_captured_at <= captured_before)
    statement = statement.order_by(LandingPage.updated_at.desc()).limit(limit).offset(offset)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{landing_page_id}", response_model=LandingPageRead)
async def get_landing_page(landing_page_id: UUID, db: AsyncSession = Depends(get_db)) -> LandingPage:
    return await _get_landing_page_or_404(db, landing_page_id)


@router.patch("/{landing_page_id}", response_model=LandingPageRead)
async def update_landing_page(
    landing_page_id: UUID,
    payload: LandingPageUpdate,
    db: AsyncSession = Depends(get_db),
) -> LandingPage:
    page = await _get_landing_page_or_404(db, landing_page_id)
    changes = _values(payload)
    await _validate_references(
        db,
        changes.get("offer_id", page.offer_id),
        changes.get("latest_text_asset_id", page.latest_text_asset_id),
    )
    first = changes.get("first_captured_at", page.first_captured_at)
    last = changes.get("last_captured_at", page.last_captured_at)
    if first is not None and last is not None and last < first:
        raise HTTPException(status_code=422, detail="last_captured_at cannot be earlier than first_captured_at.")
    if "final_url" in changes and "domain" not in changes and changes["final_url"]:
        from urllib.parse import urlsplit
        changes["domain"] = urlsplit(changes["final_url"]).hostname
    for field, value in changes.items():
        setattr(page, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Landing page update conflicts with an existing record.") from exc
    await db.refresh(page)
    return page


@router.delete("/{landing_page_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_landing_page(landing_page_id: UUID, db: AsyncSession = Depends(get_db)) -> Response:
    page = await _get_landing_page_or_404(db, landing_page_id)
    references = (
        (CaptureRun, CaptureRun.landing_page_id),
        (AdObservation, AdObservation.landing_page_id),
        (RedirectEvent, RedirectEvent.landing_page_id),
    )
    for model, column in references:
        count = await db.scalar(select(func.count()).select_from(model).where(column == landing_page_id))
        if count:
            raise HTTPException(
                status_code=409,
                detail="Landing page has capture or observation history and cannot be deleted.",
            )
    await db.delete(page)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Landing page is referenced and cannot be deleted.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
