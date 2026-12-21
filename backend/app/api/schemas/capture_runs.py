from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CaptureRunStatus = Literal["running", "succeeded", "failed", "cancelled"]


class CaptureRunCreate(BaseModel):
    capture_job_id: UUID | None = None
    publisher_page_id: UUID | None = None
    landing_page_id: UUID | None = None
    started_at: datetime | None = None
    worker_name: str | None = Field(default=None, max_length=120)
    result_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("worker_name")
    @classmethod
    def normalize_worker_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("worker_name must not be blank")
        return value

    @model_validator(mode="after")
    def require_job_or_page(self):
        if self.capture_job_id is None and self.publisher_page_id is None:
            raise ValueError("capture_job_id or publisher_page_id is required")
        return self


class CaptureRunUpdate(BaseModel):
    status: CaptureRunStatus | None = None
    finished_at: datetime | None = None
    worker_name: str | None = Field(default=None, max_length=120)
    error_code: str | None = Field(default=None, max_length=80)
    error_message: str | None = None
    pages_checked: int | None = Field(default=None, ge=0)
    ads_detected: int | None = Field(default=None, ge=0)
    result_metadata: dict[str, Any] | None = None

    @field_validator(
        "status", "finished_at", "worker_name", "error_code",
        "error_message", "pages_checked", "ads_detected", "result_metadata",
        mode="before",
    )
    @classmethod
    def reject_nulls(cls, value):
        if value is None:
            raise ValueError("must not be null; omit the field to leave it unchanged")
        return value

    @field_validator("worker_name")
    @classmethod
    def normalize_worker_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("worker_name must not be blank")
        return value


class CaptureRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    capture_job_id: UUID | None
    publisher_page_id: UUID | None
    landing_page_id: UUID | None
    status: str
    started_at: datetime
    finished_at: datetime | None
    worker_name: str | None
    error_code: str | None
    error_message: str | None
    pages_checked: int
    ads_detected: int
    result_metadata: dict[str, Any]
    created_at: datetime
