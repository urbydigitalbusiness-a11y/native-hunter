from __future__ import annotations

from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


PageStatus = Literal["pending", "active", "paused", "blocked"]


def normalize_page_url(value: str) -> str:
    value = value.strip()
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError("must be an absolute HTTP or HTTPS URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("URL must not contain credentials")
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        port = parsed.port
    except (UnicodeError, ValueError) as exc:
        raise ValueError("must be a valid absolute HTTP or HTTPS URL") from exc

    if port and not ((parsed.scheme.lower() == "http" and port == 80) or
                     (parsed.scheme.lower() == "https" and port == 443)):
        host = f"{host}:{port}"
    path = parsed.path or "/"
    return urlunsplit((parsed.scheme.lower(), host, path, parsed.query, ""))


class PublisherPageCreate(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    page_type: str | None = Field(default=None, max_length=60)
    category: str | None = Field(default=None, max_length=120)
    status: PageStatus = "pending"
    crawl_frequency_minutes: int = Field(default=1440, ge=15, le=10080)
    priority: int = Field(default=2, ge=1, le=5)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        normalize_page_url(value)
        return value.strip()


class PublisherPageUpdate(BaseModel):
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    page_type: str | None = Field(default=None, max_length=60)
    category: str | None = Field(default=None, max_length=120)
    status: PageStatus | None = None
    crawl_frequency_minutes: int | None = Field(default=None, ge=15, le=10080)
    priority: int | None = Field(default=None, ge=1, le=5)

    @field_validator("url", "status", "crawl_frequency_minutes", "priority", mode="before")
    @classmethod
    def reject_null_for_required_columns(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalize_page_url(value)
        return value.strip()


class PublisherPageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    publisher_id: UUID
    url: str
    normalized_url: str
    page_type: str | None
    category: str | None
    status: str
    crawl_frequency_minutes: int
    priority: int
    last_visited_at: datetime | None
    next_visit_at: datetime | None
    created_at: datetime
    updated_at: datetime
