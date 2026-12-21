from __future__ import annotations

import asyncio
import hashlib
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.assets import AssetRead
from app.api.capture_pipeline import require_pipeline_token
from app.core.config import get_settings
from app.db.session import get_db
from app.models import Asset
from app.services.object_storage import (
    ObjectStorageError,
    ObjectStorageNotConfigured,
    create_download_url,
    object_key_for_sha256,
    storage_is_configured,
    upload_object,
)

router = APIRouter(prefix="/assets", tags=["assets"])

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/avif",
    "text/html",
    "text/plain",
    "application/pdf",
}


@router.post("/upload", response_model=AssetRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_pipeline_token)])
async def upload_asset(
    asset_type: str = Form(min_length=1, max_length=40),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> Asset:
    settings = get_settings()
    if not storage_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Object storage is not configured.",
        )

    content_type = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported asset content type.")

    chunks: list[bytes] = []
    total_size = 0
    digest = hashlib.sha256()
    while chunk := await file.read(1024 * 1024):
        total_size += len(chunk)
        if total_size > settings.asset_max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Uploaded asset exceeds the configured size limit.",
            )
        digest.update(chunk)
        chunks.append(chunk)

    if total_size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    sha256 = digest.hexdigest()
    existing = await db.scalar(select(Asset).where(Asset.sha256 == sha256))
    if existing is not None and existing.storage_provider == "s3" and existing.storage_key:
        return existing

    key = object_key_for_sha256(sha256)
    try:
        await asyncio.to_thread(
            upload_object,
            key=key,
            content=b"".join(chunks),
            content_type=content_type,
        )
    except (ObjectStorageNotConfigured, ObjectStorageError) as exc:
        raise HTTPException(status_code=502, detail="Asset storage operation failed.") from exc

    public_url = (
        f"{settings.s3_public_base_url.rstrip('/')}/{key}" if settings.s3_public_base_url else None
    )
    if existing is not None:
        asset = existing
        asset.storage_provider = "s3"
        asset.storage_key = key
        asset.public_url = public_url
        asset.mime_type = content_type
        asset.file_size_bytes = total_size
        asset.extra_data = {
            **(asset.extra_data or {}),
            "original_filename": file.filename or "upload",
        }
    else:
        asset = Asset(
            asset_type=asset_type.strip().lower(),
            storage_provider="s3",
            storage_key=key,
            public_url=public_url,
            mime_type=content_type,
            file_size_bytes=total_size,
            sha256=sha256,
            extra_data={"original_filename": file.filename or "upload"},
        )
        db.add(asset)
    try:
        await db.commit()
    except IntegrityError:
        # Concurrent upload of identical content: return the winner (idempotent).
        await db.rollback()
        winner = await db.scalar(select(Asset).where(Asset.sha256 == sha256))
        if winner is not None:
            return winner
        raise HTTPException(status_code=409, detail="An asset with this SHA-256 already exists.")
    await db.refresh(asset)
    return asset


@router.get("/{asset_id}/download-url")
async def get_asset_download_url(asset_id: UUID, db: AsyncSession = Depends(get_db)) -> dict[str, str | int]:
    asset = await db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if asset.storage_provider != "s3" or not asset.storage_key:
        raise HTTPException(status_code=404, detail="Asset has no object storage file.")
    try:
        url = await asyncio.to_thread(create_download_url, asset.storage_key)
    except (ObjectStorageNotConfigured, ObjectStorageError) as exc:
        raise HTTPException(status_code=502, detail="Could not create asset download URL.") from exc
    expires_in = None if get_settings().s3_public_base_url else get_settings().s3_presigned_url_ttl
    return {"url": url, "expires_in": expires_in}
