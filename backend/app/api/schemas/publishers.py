from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


MonitoringStatus = Literal["active", "paused", "disabled"]


class PublisherCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    domain: str = Field(min_length=3, max_length=255)
    country_code: str = Field(default="AR", min_length=2, max_length=2)
    category: str | None = Field(default=None, max_length=120)
    monitoring_status: MonitoringStatus = "paused"
    priority: int = Field(default=2, ge=1, le=5)
    notes: str | None = None

    @field_validator("name", "domain")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value: str) -> str:
        value = value.lower().removeprefix("https://").removeprefix("http://")
        value = value.split("/", 1)[0].rstrip(".")
        if not value or " " in value or "." not in value:
            raise ValueError("must be a valid hostname")
        return value

    @field_validator("country_code", mode="before")
    @classmethod
    def normalize_country_code(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("must be a two-letter country code")
        value = value.strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise ValueError("must be a two-letter country code")
        return value


class PublisherUpdate(BaseModel):
    # None defaults allow omitted fields; explicit nulls for non-null DB
    # columns are rejected by the validators below.
    name: str | None = Field(default=None, min_length=1, max_length=200)
    domain: str | None = Field(default=None, min_length=3, max_length=255)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    category: str | None = Field(default=None, max_length=120)
    monitoring_status: MonitoringStatus | None = None
    priority: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = None

    @field_validator("name", "domain", "country_code", "monitoring_status", "priority", mode="before")
    @classmethod
    def reject_null_for_required_columns(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("name", "domain")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("domain")
    @classmethod
    def normalize_optional_domain(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.lower().removeprefix("https://").removeprefix("http://")
        value = value.split("/", 1)[0].rstrip(".")
        if not value or " " in value or "." not in value:
            raise ValueError("must be a valid hostname")
        return value

    @field_validator("country_code", mode="before")
    @classmethod
    def normalize_optional_country_code(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not isinstance(value, str):
            raise ValueError("must be a two-letter country code")
        value = value.strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise ValueError("must be a two-letter country code")
        return value


class PublisherRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    domain: str
    country_code: str
    category: str | None
    monitoring_status: str
    priority: int
    notes: str | None
    created_at: datetime
    updated_at: datetime
