from __future__ import annotations

from typing import Any
import os
from urllib.parse import urlparse

import httpx


class NativeHunterAPI:
    """Small client for the existing Native Hunter API.

    The pipeline token is read only from the runtime environment/secret store
    and is never logged or returned.
    """

    def __init__(self, base_url: str | None = None, token: str | None = None, transport: httpx.BaseTransport | None = None):
        self.base_url = (base_url or os.getenv("NATIVE_HUNTER_API_URL", "")).rstrip("/")
        if not self.base_url:
            raise ValueError("NATIVE_HUNTER_API_URL is required")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("NATIVE_HUNTER_API_URL must be an http(s) URL")
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("NATIVE_HUNTER_API_URL must use HTTPS outside localhost")
        token = token if token is not None else os.getenv("CAPTURE_PIPELINE_TOKEN", "")
        if not token:
            raise ValueError("CAPTURE_PIPELINE_TOKEN is required")
        headers = {"X-Pipeline-Token": token} if token else {}
        self.http = httpx.Client(base_url=self.base_url, headers=headers, timeout=60, transport=transport, trust_env=False)

    def close(self) -> None:
        self.http.close()

    def _get(self, path: str, **params: Any) -> Any:
        response = self.http.get(path, params={k: v for k, v in params.items() if v is not None})
        response.raise_for_status()
        return response.json()

    def _post(self, path: str, payload: dict[str, Any] | None = None, **params: Any) -> Any:
        response = self.http.post(path, json=payload or {}, params=params)
        response.raise_for_status()
        return response.json() if response.content else None

    def health(self) -> dict[str, Any]:
        return self._get("/health")

    def create_network(self, name: str, status: str = "paused") -> dict[str, Any]:
        return self._post("/ad-networks", {"name": name, "status": status})

    def all_networks(self) -> list[dict[str, Any]]:
        return self._get("/ad-networks", limit=100)

    def publishers(self, country_code: str = "AR") -> list[dict[str, Any]]:
        return self._get("/publishers", country_code=country_code, limit=100)

    def publisher_pages(self, publisher_id: str) -> list[dict[str, Any]]:
        return self._get(f"/publishers/{publisher_id}/pages", limit=100)

    def networks(self) -> list[dict[str, Any]]:
        return self._get("/ad-networks", status="active", limit=100)

    def schedule_due(self, limit: int = 100) -> dict[str, Any]:
        return self._post("/capture-pipeline/schedule-due", limit=limit)

    def recover_expired(self) -> dict[str, Any]:
        return self._post("/capture-pipeline/recover-expired")

    def dashboard_summary(self) -> dict[str, Any]:
        return self._get("/dashboard/summary")

    def dashboard_library(self, **filters: Any) -> dict[str, Any]:
        return self._get("/dashboard/library", country_code="AR", **filters)

    def agent_log(self, agent_name: str, event_type: str, message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._post("/agent-logs", {
            "agent_name": agent_name, "level": "info", "event_type": event_type,
            "message": message, "context": context or {},
        })
