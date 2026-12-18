from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentLogCreate(BaseModel):
    capture_run_id: UUID | None = None
    agent_name: str = Field(min_length=1, max_length=120)
    level: str = Field(min_length=1, max_length=20)
    event_type: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1)
    context: dict[str, Any] = Field(default_factory=dict)

    @field_validator("agent_name", "level", "event_type", "message")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("level")
    @classmethod
    def normalize_level(cls, value: str) -> str:
        value = value.lower()
        if value not in {"debug", "info", "warning", "error", "critical"}:
            raise ValueError("level must be debug, info, warning, error, or critical")
        return value


class AgentLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    capture_run_id: UUID | None
    agent_name: str
    level: str
    event_type: str
    message: str
    context: dict[str, Any]
    created_at: datetime
