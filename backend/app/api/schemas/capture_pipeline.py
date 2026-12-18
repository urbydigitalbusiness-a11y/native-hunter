from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PipelineClaimRequest(BaseModel):
    worker_name: str = Field(min_length=1, max_length=120)

    @field_validator("worker_name")
    @classmethod
    def normalize_worker_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("worker_name must not be blank")
        return value


class PipelineHeartbeatRequest(BaseModel):
    worker_name: str = Field(min_length=1, max_length=120)
    progress: dict[str, Any] = Field(default_factory=dict)

    @field_validator("worker_name")
    @classmethod
    def normalize_worker_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("worker_name must not be blank")
        return value


class PipelineFinishRequest(BaseModel):
    worker_name: str = Field(min_length=1, max_length=120)
    status: Literal["succeeded", "failed", "cancelled"]
    pages_checked: int = Field(default=0, ge=0)
    ads_detected: int = Field(default=0, ge=0)
    error_code: str | None = Field(default=None, max_length=80)
    error_message: str | None = None
    result_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("worker_name")
    @classmethod
    def normalize_worker_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("worker_name must not be blank")
        return value

    @field_validator("error_code", "error_message")
    @classmethod
    def normalize_error_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class PipelineClaimRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: UUID
    run_id: UUID
    publisher_page_id: UUID
    attempt: int
    max_attempts: int
    worker_name: str
    lease_expires_at: datetime


class PipelineFinishRead(BaseModel):
    job_id: UUID | None
    run_id: UUID
    run_status: str
    job_status: str
    retry_scheduled_at: datetime | None = None


class PipelineRecoveryRead(BaseModel):
    recovered: int
    requeued: int
    failed: int
