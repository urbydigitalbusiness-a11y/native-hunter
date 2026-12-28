from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def normalize_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError
        if parsed.username is not None or parsed.password is not None:
            raise ValueError
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        if not re.fullmatch(r"[a-z0-9.-]+", host) or any(
            not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
            for label in host.split(".")
        ):
            raise ValueError
        netloc = host
        if parsed.port is not None:
            netloc = f"{host}:{parsed.port}"
        return urlunsplit((parsed.scheme.lower(), netloc, parsed.path or "/", parsed.query, ""))
    except (UnicodeError, ValueError) as exc:
        raise ValueError("must be a valid absolute HTTP(S) URL without credentials") from exc


def extract_domain(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = normalize_http_url(value)
    return urlsplit(normalized).hostname if normalized else None


class LandingPageCreate(BaseModel):
    offer_id: UUID | None = None
    original_url: str = Field(min_length=1, max_length=4096)
    final_url: str | None = Field(default=None, max_length=4096)
    normalized_final_url: str | None = Field(default=None, max_length=4096)
    domain: str | None = Field(default=None, max_length=255)
    http_status: int | None = Field(default=None, ge=100, le=599)
    content_type: str | None = Field(default=None, max_length=120)
    first_captured_at: datetime | None = None
    last_captured_at: datetime | None = None
    latest_content_hash: str | None = Field(default=None, min_length=64, max_length=64)
    latest_text_asset_id: UUID | None = None
    inspection_status: str = Field(default="pending", min_length=1, max_length=30)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("original_url", "final_url", "normalized_final_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        return normalize_http_url(value)

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip().lower().rstrip(".")
        if not value or not re.fullmatch(r"[a-z0-9.-]+", value):
            raise ValueError("must be a valid hostname")
        return value

    @field_validator("latest_content_hash")
    @classmethod
    def normalize_hash(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[a-fA-F0-9]{64}", value):
            raise ValueError("must be a 64-character SHA-256 hex digest")
        return value.lower() if value else value

    @field_validator("inspection_status")
    @classmethod
    def normalize_status(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value

    @model_validator(mode="after")
    def validate_capture_dates(self):
        if self.first_captured_at and self.last_captured_at and self.last_captured_at < self.first_captured_at:
            raise ValueError("last_captured_at cannot be earlier than first_captured_at")
        return self


class LandingPageUpdate(BaseModel):
    offer_id: UUID | None = None
    original_url: str | None = Field(default=None, min_length=1, max_length=4096)
    final_url: str | None = Field(default=None, max_length=4096)
    normalized_final_url: str | None = Field(default=None, max_length=4096)
    domain: str | None = Field(default=None, max_length=255)
    http_status: int | None = Field(default=None, ge=100, le=599)
    content_type: str | None = Field(default=None, max_length=120)
    first_captured_at: datetime | None = None
    last_captured_at: datetime | None = None
    latest_content_hash: str | None = Field(default=None, min_length=64, max_length=64)
    latest_text_asset_id: UUID | None = None
    inspection_status: str | None = Field(default=None, min_length=1, max_length=30)
    metadata: dict[str, Any] | None = None

    @field_validator("original_url", "final_url", "normalized_final_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        return normalize_http_url(value)

    @field_validator("original_url", mode="before")
    @classmethod
    def reject_null_original_url(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip().lower().rstrip(".")
        if not value or not re.fullmatch(r"[a-z0-9.-]+", value):
            raise ValueError("must be a valid hostname")
        return value

    @field_validator("latest_content_hash")
    @classmethod
    def normalize_hash(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[a-fA-F0-9]{64}", value):
            raise ValueError("must be a 64-character SHA-256 hex digest")
        return value.lower() if value else value

    @field_validator("inspection_status")
    @classmethod
    def normalize_status(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("metadata", mode="before")
    @classmethod
    def reject_null_metadata(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @model_validator(mode="after")
    def validate_capture_dates(self):
        first = self.first_captured_at
        last = self.last_captured_at
        if first and last and last < first:
            raise ValueError("last_captured_at cannot be earlier than first_captured_at")
        return self


class LandingPageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    offer_id: UUID | None
    original_url: str
    final_url: str | None
    normalized_final_url: str | None
    domain: str | None
    http_status: int | None
    content_type: str | None
    first_captured_at: datetime | None
    last_captured_at: datetime | None
    latest_content_hash: str | None
    latest_text_asset_id: UUID | None
    inspection_status: str
    metadata: dict[str, Any] = Field(validation_alias="extra_data")
    created_at: datetime
    updated_at: datetime
