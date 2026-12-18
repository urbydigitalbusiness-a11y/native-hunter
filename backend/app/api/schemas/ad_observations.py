from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdObservationCreate(BaseModel):
    ad_id: UUID
    creative_id: UUID
    publisher_id: UUID
    publisher_page_id: UUID | None = None
    network_id: UUID | None = None
    source_url: str = Field(min_length=1)
    observed_at: datetime
    device_type: str | None = Field(default=None, max_length=30)
    viewport_width: int | None = Field(default=None, ge=1)
    viewport_height: int | None = Field(default=None, ge=1)
    placement_label: str | None = Field(default=None, max_length=200)
    position_hint: str | None = Field(default=None, max_length=120)
    landing_page_id: UUID | None = None
    capture_run_id: UUID | None = None
    evidence_asset_id: UUID | None = None
    detection_method: str | None = Field(default=None, max_length=80)
    detection_confidence: Decimal | None = Field(default=None, ge=0, le=1, max_digits=4, decimal_places=3)
    raw_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source_url")
    @classmethod
    def normalize_source_url(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class AdObservationUpdate(BaseModel):
    ad_id: UUID | None = None
    creative_id: UUID | None = None
    publisher_id: UUID | None = None
    publisher_page_id: UUID | None = None
    network_id: UUID | None = None
    source_url: str | None = Field(default=None, min_length=1)
    observed_at: datetime | None = None
    device_type: str | None = Field(default=None, max_length=30)
    viewport_width: int | None = Field(default=None, ge=1)
    viewport_height: int | None = Field(default=None, ge=1)
    placement_label: str | None = Field(default=None, max_length=200)
    position_hint: str | None = Field(default=None, max_length=120)
    landing_page_id: UUID | None = None
    capture_run_id: UUID | None = None
    evidence_asset_id: UUID | None = None
    detection_method: str | None = Field(default=None, max_length=80)
    detection_confidence: Decimal | None = Field(default=None, ge=0, le=1, max_digits=4, decimal_places=3)
    raw_metadata: dict[str, Any] | None = None

    @field_validator("ad_id", "creative_id", "publisher_id", "source_url", "observed_at", "raw_metadata", mode="before")
    @classmethod
    def reject_null_required_fields(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("source_url")
    @classmethod
    def normalize_source_url(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class AdObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ad_id: UUID
    creative_id: UUID
    publisher_id: UUID
    publisher_page_id: UUID | None
    network_id: UUID | None
    source_url: str
    observed_at: datetime
    device_type: str | None
    viewport_width: int | None
    viewport_height: int | None
    placement_label: str | None
    position_hint: str | None
    landing_page_id: UUID | None
    capture_run_id: UUID | None
    evidence_asset_id: UUID | None
    detection_method: str | None
    detection_confidence: Decimal | None
    raw_metadata: dict[str, Any]
    created_at: datetime
