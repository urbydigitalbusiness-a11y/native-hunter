from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_seen_order(first_seen_at: datetime | None, last_seen_at: datetime | None):
    if first_seen_at is not None and last_seen_at is not None and last_seen_at < first_seen_at:
        raise ValueError("last_seen_at must be greater than or equal to first_seen_at")


class AdCreativeCreate(BaseModel):
    fingerprint: str = Field(min_length=1, max_length=64)
    title: str | None = None
    description: str | None = None
    call_to_action: str | None = Field(default=None, max_length=200)
    image_asset_id: UUID | None = None
    format: str | None = Field(default=None, max_length=40)
    language: str | None = Field(default=None, max_length=12)
    device_hint: str | None = Field(default=None, max_length=30)
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("fingerprint")
    @classmethod
    def normalize_fingerprint(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("last_seen_at")
    @classmethod
    def validate_seen_order(cls, value, info):
        _validate_seen_order(info.data.get("first_seen_at"), value)
        return value


class AdCreativeUpdate(BaseModel):
    fingerprint: str | None = Field(default=None, min_length=1, max_length=64)
    title: str | None = None
    description: str | None = None
    call_to_action: str | None = Field(default=None, max_length=200)
    image_asset_id: UUID | None = None
    format: str | None = Field(default=None, max_length=40)
    language: str | None = Field(default=None, max_length=12)
    device_hint: str | None = Field(default=None, max_length=30)
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    raw_payload: dict[str, Any] | None = None

    @field_validator("fingerprint", mode="before")
    @classmethod
    def reject_null_fingerprint(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("fingerprint")
    @classmethod
    def normalize_fingerprint(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("raw_payload", mode="before")
    @classmethod
    def reject_null_payload(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("last_seen_at")
    @classmethod
    def validate_seen_order(cls, value, info):
        _validate_seen_order(info.data.get("first_seen_at"), value)
        return value


class AdCreativeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    fingerprint: str
    title: str | None
    description: str | None
    call_to_action: str | None
    image_asset_id: UUID | None
    format: str | None
    language: str | None
    device_hint: str | None
    first_seen_at: datetime | None
    last_seen_at: datetime | None
    raw_payload: dict[str, Any]
    created_at: datetime
