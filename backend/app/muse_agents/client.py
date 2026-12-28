from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx


class NativeHunterAPI:
    """Synchronous client used by Muse agents to write to Native Hunter.

    Credentials are read from the runtime environment and are never included
    in exceptions or logs produced by this client.
    """

    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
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
        self.http = httpx.Client(
            base_url=self.base_url,
            headers={"X-Pipeline-Token": token},
            timeout=60,
            transport=transport,
            trust_env=False,
        )

    def close(self) -> None:
        self.http.close()

    @staticmethod
    def _check(response: httpx.Response) -> Any:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            # Do not propagate the request object: it contains the auth header.
            detail = response.text[:1000]
            raise RuntimeError(
                f"Native Hunter API returned HTTP {response.status_code}: {detail}"
            ) from None
        return response.json() if response.content else None

    def _get(self, path: str, **params: Any) -> Any:
        response = self.http.get(path, params={k: v for k, v in params.items() if v is not None})
        return self._check(response)

    def _post(self, path: str, payload: dict[str, Any] | None = None, **params: Any) -> Any:
        response = self.http.post(path, json=payload or {}, params=params)
        return self._check(response)

    def _patch(self, path: str, payload: dict[str, Any]) -> Any:
        response = self.http.patch(path, json=payload)
        return self._check(response)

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

    def upload_asset(
        self,
        asset_type: str,
        filename: str,
        content_type: str,
        content: bytes,
    ) -> dict[str, Any]:
        response = self.http.post(
            "/assets/upload",
            data={"asset_type": asset_type},
            files={"file": (filename, content, content_type)},
        )
        return self._check(response)

    def upload_asset_file(
        self,
        asset_type: str,
        path: str | Path,
        content_type: str,
    ) -> dict[str, Any]:
        file_path = Path(path)
        return self.upload_asset(asset_type, file_path.name, content_type, file_path.read_bytes())

    def ingest(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/ingestion", payload)

    def resolve_landing_page(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/landing-pages/resolve", payload)

    def create_capture_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/capture-runs", payload)

    def update_capture_run(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._patch(f"/capture-runs/{run_id}", payload)

    def agent_log(
        self,
        agent_name: str,
        event_type: str,
        message: str,
        context: dict[str, Any] | None = None,
        *,
        level: str = "info",
        capture_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._post("/agent-logs", {
            "capture_run_id": capture_run_id,
            "agent_name": agent_name,
            "level": level,
            "event_type": event_type,
            "message": message,
            "context": context or {},
        })
