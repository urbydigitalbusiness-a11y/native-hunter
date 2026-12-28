from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pathlib import Path
import hashlib
import json
import uuid


class Role(str, Enum):
    ORCHESTRATOR = "orchestrator"
    SCOUT = "scout"
    HUNTER = "hunter"
    CAPTURE = "capture"
    LANDING_INSPECTOR = "landing_inspector"
    QUALITY_CONTROL = "quality_control"
    ANALYST = "analyst"


class TaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentState(str, Enum):
    ACTIVE = "ativo"
    WAITING = "aguardando"
    RUNNING = "executando"
    COMPLETED = "concluído"
    ERROR = "erro"


ALLOWED_TASK_TYPES: dict[Role, frozenset[str]] = {
    Role.ORCHESTRATOR: frozenset({"healthcheck", "plan_argentina", "preflight"}),
    Role.SCOUT: frozenset({"healthcheck", "discover", "discover_publisher_pages"}),
    Role.HUNTER: frozenset({"healthcheck", "detect", "detect_native_ads"}),
    Role.CAPTURE: frozenset({"healthcheck", "capture_publisher_page"}),
    Role.LANDING_INSPECTOR: frozenset({"healthcheck", "inspect_landing_page"}),
    Role.QUALITY_CONTROL: frozenset({"healthcheck", "quality_control"}),
    Role.ANALYST: frozenset({"healthcheck", "analyst_report", "analyze_observations"}),
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def stable_idempotency_key(*parts: Any) -> str:
    canonical = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class LocalArtifact:
    path: str
    asset_type: str
    content_type: str
    sha256: str
    size_bytes: int

    @classmethod
    def from_path(cls, path: str, asset_type: str, content_type: str) -> "LocalArtifact":
        file_path = Path(path).expanduser().resolve()
        if not file_path.is_file():
            raise ValueError("artifact path must point to an existing file")
        if not asset_type.strip() or not content_type.strip():
            raise ValueError("asset_type and content_type are required")
        digest = hashlib.sha256()
        size = 0
        with file_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        return cls(str(file_path), asset_type, content_type, digest.hexdigest(), size)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AgentTask:
    role: Role
    task_type: str
    payload: dict[str, Any]
    idempotency_key: str
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    priority: int = 2
    max_attempts: int = 3
    lease_seconds: int = 900
    created_at: str = field(default_factory=lambda: utcnow().isoformat())

    def __post_init__(self) -> None:
        if not self.task_type.strip():
            raise ValueError("task_type is required")
        if self.task_type not in ALLOWED_TASK_TYPES[self.role]:
            raise ValueError(f"task_type {self.task_type!r} is not allowed for role {self.role.value}")
        if not self.idempotency_key.strip():
            raise ValueError("idempotency_key is required")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if not 30 <= self.lease_seconds <= 86400:
            raise ValueError("lease_seconds must be between 30 and 86400")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["role"] = self.role.value
        return data


@dataclass(frozen=True)
class AgentResult:
    task_id: str
    role: Role
    status: str
    summary: str
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    native_hunter_refs: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    next_tasks: list[dict[str, Any]] = field(default_factory=list)
    started_at: str | None = None
    finished_at: str = field(default_factory=lambda: utcnow().isoformat())

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["role"] = self.role.value
        return data
