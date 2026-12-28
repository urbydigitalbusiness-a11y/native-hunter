from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


CaptureJobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class CaptureJobCreate(BaseModel):
    publisher_page_id: UUID
    job_type: str = Field(min_length=1, max_length=40)
    priority: int = Field(default=2, ge=1, le=5)
    scheduled_at: datetime
    max_attempts: int = Field(default=3, ge=1, le=10)

    @field_validator("job_type")
    @classmethod
    def normalize_job_type(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value


class CaptureJobUpdate(BaseModel):
    job_type: str | None = Field(default=None, min_length=1, max_length=40)
    priority: int | None = Field(default=None, ge=1, le=5)
    status: CaptureJobStatus | None = None
    scheduled_at: datetime | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=10)

    @field_validator("job_type", "priority", "status", "scheduled_at", "max_attempts", mode="before")
    @classmethod
    def reject_null_for_mutable_fields(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("job_type")
    @classmethod
    def normalize_job_type(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip().lower()
        if not value:
            raise ValueError("must not be blank")
        return value


class CaptureJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    publisher_page_id: UUID
    job_type: str
    priority: int
    status: str
    scheduled_at: datetime
    attempts: int
    max_attempts: int
    created_at: datetime
    updated_at: datetime
