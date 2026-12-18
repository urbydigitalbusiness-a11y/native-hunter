from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

OfferStatus = Literal["unverified", "active", "paused", "rejected", "archived"]


def normalize_domain(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().lower().rstrip(".")
    if not value:
        return None
    candidate = value if "://" in value else f"https://{value}"
    try:
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError
        if parsed.username is not None or parsed.password is not None or parsed.port is not None:
            raise ValueError
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise ValueError
        host = parsed.hostname.encode("idna").decode("ascii")
        if len(host) > 255 or "." not in host:
            raise ValueError
        if not re.fullmatch(r"[a-z0-9.-]+", host) or any(
            not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
            for label in host.split(".")
        ):
            raise ValueError
        return host
    except (UnicodeError, ValueError) as exc:
        raise ValueError("must be a valid domain or absolute HTTP(S) URL without path or credentials") from exc


class OfferCreate(BaseModel):
    advertiser_id: UUID | None = None
    name: str = Field(min_length=1, max_length=250)
    vertical: str | None = Field(default=None, max_length=120)
    subvertical: str | None = Field(default=None, max_length=120)
    product_type: str | None = Field(default=None, max_length=120)
    country_code: str | None = Field(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    funnel_type: str | None = Field(default=None, max_length=100)
    angle: str | None = None
    promise: str | None = None
    primary_domain: str | None = Field(default=None, max_length=255)
    status: OfferStatus = "unverified"
    classification_confidence: Decimal | None = Field(default=None, ge=0, le=1)
    classification_source: str | None = Field(default=None, max_length=120)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: str | None) -> str | None:
        return value.upper() if value else value

    @field_validator("primary_domain")
    @classmethod
    def normalize_primary_domain(cls, value: str | None) -> str | None:
        return normalize_domain(value)


class OfferUpdate(BaseModel):
    advertiser_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=250)
    vertical: str | None = Field(default=None, max_length=120)
    subvertical: str | None = Field(default=None, max_length=120)
    product_type: str | None = Field(default=None, max_length=120)
    country_code: str | None = Field(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    funnel_type: str | None = Field(default=None, max_length=100)
    angle: str | None = None
    promise: str | None = None
    primary_domain: str | None = Field(default=None, max_length=255)
    status: OfferStatus | None = None
    classification_confidence: Decimal | None = Field(default=None, ge=0, le=1)
    classification_source: str | None = Field(default=None, max_length=120)
    metadata: dict[str, Any] | None = None

    @field_validator("metadata", mode="before")
    @classmethod
    def reject_null_metadata(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("name", "status", mode="before")
    @classmethod
    def reject_null_required_fields(cls, value):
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

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: str | None) -> str | None:
        return value.upper() if value else value

    @field_validator("primary_domain")
    @classmethod
    def normalize_primary_domain(cls, value: str | None) -> str | None:
        return normalize_domain(value)


class OfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    advertiser_id: UUID | None
    name: str | None
    vertical: str | None
    subvertical: str | None
    product_type: str | None
    country_code: str | None
    funnel_type: str | None
    angle: str | None
    promise: str | None
    primary_domain: str | None
    status: str
    classification_confidence: Decimal | None
    classification_source: str | None
    metadata: dict[str, Any] = Field(validation_alias="extra_data")
    created_at: datetime
    updated_at: datetime
