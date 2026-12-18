from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

AdStatus = Literal["active", "paused", "archived", "rejected"]


class AdCreate(BaseModel):
    advertiser_id: UUID | None = None
    offer_id: UUID | None = None
    network_id: UUID | None = None
    external_id: str | None = Field(default=None, max_length=255)
    status: AdStatus = "active"
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("external_id")
    @classmethod
    def normalize_external_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("last_seen_at")
    @classmethod
    def validate_seen_order(cls, value, info):
        first_seen = info.data.get("first_seen_at")
        if value is not None and first_seen is not None and value < first_seen:
            raise ValueError("last_seen_at must be greater than or equal to first_seen_at")
        return value


class AdUpdate(BaseModel):
    advertiser_id: UUID | None = None
    offer_id: UUID | None = None
    network_id: UUID | None = None
    external_id: str | None = Field(default=None, max_length=255)
    status: AdStatus | None = None
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    metadata: dict[str, Any] | None = None

    @field_validator("status", "metadata", mode="before")
    @classmethod
    def reject_null_non_nullable_fields(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("external_id")
    @classmethod
    def normalize_external_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("last_seen_at")
    @classmethod
    def validate_seen_order(cls, value, info):
        first_seen = info.data.get("first_seen_at")
        if value is not None and first_seen is not None and value < first_seen:
            raise ValueError("last_seen_at must be greater than or equal to first_seen_at")
        return value


class AdRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    advertiser_id: UUID | None
    offer_id: UUID | None
    network_id: UUID | None
    external_id: str | None
    status: str
    first_seen_at: datetime | None
    last_seen_at: datetime | None
    metadata: dict[str, Any] = Field(validation_alias="extra_data")
    created_at: datetime
    updated_at: datetime
