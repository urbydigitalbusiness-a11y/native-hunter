from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx


class NativeHunterClient:
    def __init__(self, base_url: str, token: str) -> None:
        self.http = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(60.0, connect=15.0),
            headers={"X-Pipeline-Token": token}, trust_env=False,
        )

    async def close(self) -> None:
        await self.http.aclose()

    async def schedule_due(self, limit: int = 100) -> dict[str, int]:
        response = await self.http.post("/capture-pipeline/schedule-due", params={"limit": limit})
        response.raise_for_status()
        return response.json()

    async def claim(self, worker_name: str) -> dict[str, Any] | None:
        response = await self.http.post("/capture-pipeline/claim", json={"worker_name": worker_name})
        response.raise_for_status()
        return response.json()

    async def get_page(self, page_id: UUID) -> dict[str, Any]:
        response = await self.http.get(f"/publisher-pages/{page_id}")
        response.raise_for_status()
        return response.json()

    async def get_networks(self) -> list[dict[str, Any]]:
        response = await self.http.get("/ad-networks", params={"status": "active", "limit": 100})
        response.raise_for_status()
        return response.json()

    async def recover_expired(self) -> dict[str, Any]:
        response = await self.http.post("/capture-pipeline/recover-expired")
        response.raise_for_status()
        return response.json()

    async def heartbeat(self, run_id: UUID, worker_name: str, progress: dict[str, Any]) -> None:
        response = await self.http.post(
            f"/capture-pipeline/{run_id}/heartbeat",
            json={"worker_name": worker_name, "progress": progress},
        )
        response.raise_for_status()

    async def finish(
        self,
        run_id: UUID,
        worker_name: str,
        status: str,
        *,
        pages_checked: int = 0,
        ads_detected: int = 0,
        error_code: str | None = None,
        error_message: str | None = None,
        result_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "worker_name": worker_name,
            "status": status,
            "pages_checked": pages_checked,
            "ads_detected": ads_detected,
            "error_code": error_code,
            "error_message": error_message,
            "result_metadata": result_metadata or {},
        }
        response = await self.http.post(f"/capture-pipeline/{run_id}/finish", json=payload)
        response.raise_for_status()
        return response.json()

    async def upload_asset(self, asset_type: str, filename: str, content_type: str, content: bytes) -> dict[str, Any]:
        response = await self.http.post(
            "/assets/upload",
            data={"asset_type": asset_type},
            files={"file": (filename, content, content_type)},
        )
        response.raise_for_status()
        return response.json()

    async def resolve_landing_page(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = await self.http.post("/landing-pages/resolve", json=payload)
        response.raise_for_status()
        return response.json()

    async def ingest(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = await self.http.post("/ingestion", json=payload)
        response.raise_for_status()
        return response.json()

    async def log(
        self,
        run_id: UUID,
        agent_name: str,
        level: str,
        event_type: str,
        message: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        response = await self.http.post(
            "/agent-logs",
            json={
                "capture_run_id": str(run_id),
                "agent_name": agent_name,
                "level": level,
                "event_type": event_type,
                "message": message,
                "context": context or {},
            },
        )
        response.raise_for_status()
