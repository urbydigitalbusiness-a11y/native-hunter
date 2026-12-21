from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

class IngestionAd(BaseModel):
    advertiser_id: UUID | None = None
    offer_id: UUID | None = None
    external_id: str | None = Field(default=None, max_length=255)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("external_id")
    @classmethod
    def normalize_external_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

class IngestionCreative(BaseModel):
    fingerprint: str | None = Field(default=None, min_length=1, max_length=64)
    title: str | None = None
    description: str | None = None
    call_to_action: str | None = Field(default=None, max_length=200)
    image_asset_id: UUID | None = None
    format: str | None = Field(default=None, max_length=40)
    language: str | None = Field(default=None, max_length=12)
    device_hint: str | None = Field(default=None, max_length=30)
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("fingerprint")
    @classmethod
    def normalize_fingerprint(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower()
        if not value:
            raise ValueError("fingerprint must not be blank")
        return value

class IngestionObservation(BaseModel):
    publisher_page_id: UUID
    network_id: UUID
    capture_run_id: UUID | None = None
    source_url: str = Field(min_length=1)
    observed_at: datetime
    device_type: str | None = Field(default=None, max_length=30)
    viewport_width: int | None = Field(default=None, ge=1)
    viewport_height: int | None = Field(default=None, ge=1)
    placement_label: str | None = Field(default=None, max_length=200)
    position_hint: str | None = Field(default=None, max_length=120)
    landing_page_id: UUID | None = None
    evidence_asset_id: UUID | None = None
    detection_method: str | None = Field(default=None, max_length=80)
    detection_confidence: float | None = Field(default=None, ge=0, le=1)
    raw_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source_url")
    @classmethod
    def normalize_source_url(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("source_url must not be blank")
        return value

class IngestionCreate(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=200)
    ad: IngestionAd = Field(default_factory=IngestionAd)
    creative: IngestionCreative
    observation: IngestionObservation

    @field_validator("idempotency_key")
    @classmethod
    def normalize_idempotency_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("idempotency_key must not be blank")
        return value

class IngestionRead(BaseModel):
    observation: Any
    ad_id: UUID
    creative_id: UUID
    duplicate: bool = False
