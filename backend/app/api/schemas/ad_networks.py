from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

NetworkStatus = Literal["active", "paused", "disabled"]


def validate_website(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError("must be an absolute HTTP or HTTPS URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("URL must not contain credentials")
        parsed.port  # Force validation of malformed ports.
    except ValueError as exc:
        raise ValueError("must be a valid absolute HTTP or HTTPS URL without credentials") from exc
    return value


class AdNetworkCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    website: str | None = None
    status: NetworkStatus = "active"

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("website")
    @classmethod
    def normalize_website(cls, value: str | None) -> str | None:
        return validate_website(value)


class AdNetworkUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    website: str | None = None
    status: NetworkStatus | None = None

    @field_validator("name", "status", mode="before")
    @classmethod
    def reject_null_for_required_fields(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("website")
    @classmethod
    def normalize_website(cls, value: str | None) -> str | None:
        return validate_website(value)


class AdNetworkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    website: str | None
    status: str
    created_at: datetime
