from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _normalize_sha256(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().lower()
    if not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("must be a 64-character SHA-256 hex digest")
    return value


def _normalize_public_url(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError
        if parsed.username is not None or parsed.password is not None:
            raise ValueError
        parsed.port
    except ValueError as exc:
        raise ValueError("must be a valid absolute HTTP(S) URL without credentials") from exc
    return value


class AssetCreate(BaseModel):
    asset_type: str = Field(min_length=1, max_length=40)
    storage_provider: str | None = Field(default=None, max_length=40)
    storage_key: str | None = None
    public_url: str | None = Field(default=None, max_length=4096)
    mime_type: str | None = Field(default=None, max_length=120)
    file_size_bytes: int | None = Field(default=None, ge=0)
    sha256: str = Field(min_length=64, max_length=64)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    captured_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("asset_type", "storage_provider", "mime_type")
    @classmethod
    def normalize_labels(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("sha256")
    @classmethod
    def normalize_hash(cls, value: str) -> str:
        return _normalize_sha256(value)  # type: ignore[return-value]

    @field_validator("public_url")
    @classmethod
    def validate_public_url(cls, value: str | None) -> str | None:
        return _normalize_public_url(value)


class AssetUpdate(BaseModel):
    asset_type: str | None = Field(default=None, min_length=1, max_length=40)
    storage_provider: str | None = Field(default=None, max_length=40)
    storage_key: str | None = None
    public_url: str | None = Field(default=None, max_length=4096)
    mime_type: str | None = Field(default=None, max_length=120)
    file_size_bytes: int | None = Field(default=None, ge=0)
    sha256: str | None = Field(default=None, min_length=64, max_length=64)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    captured_at: datetime | None = None
    metadata: dict[str, Any] | None = None

    @field_validator("asset_type", mode="before")
    @classmethod
    def reject_null_asset_type(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("asset_type", "storage_provider", "mime_type")
    @classmethod
    def normalize_labels(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("sha256", mode="before")
    @classmethod
    def reject_null_hash(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("sha256")
    @classmethod
    def normalize_hash(cls, value: str | None) -> str | None:
        return _normalize_sha256(value)

    @field_validator("public_url")
    @classmethod
    def validate_public_url(cls, value: str | None) -> str | None:
        return _normalize_public_url(value)

    @field_validator("metadata", mode="before")
    @classmethod
    def reject_null_metadata(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_type: str
    storage_provider: str | None
    storage_key: str | None
    public_url: str | None
    mime_type: str | None
    file_size_bytes: int | None
    sha256: str
    width: int | None
    height: int | None
    captured_at: datetime | None
    metadata: dict[str, Any] = Field(validation_alias="extra_data")
    created_at: datetime
