from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from app.worker.browser import BrowserCapture
from app.worker.client import NativeHunterClient
from app.worker.config import WorkerSettings
from app.worker.detector import stable_key

logger = logging.getLogger("native_hunter.worker")


class CaptureWorker:
    def __init__(self, settings: WorkerSettings) -> None:
        self.settings = settings
        self.client = NativeHunterClient(settings.api_base_url, settings.pipeline_token)

    async def close(self) -> None:
        await self.client.close()

    async def run_forever(self) -> None:
        while True:
            try:
                try:
                    scheduling = await self.client.schedule_due()
                    if scheduling.get("scheduled", 0):
                        logger.info("Scheduled due publisher pages: %s", scheduling)
                except Exception:
                    logger.warning("Could not schedule due publisher pages; will still claim queued jobs", exc_info=True)
                job = await self.client.claim(self.settings.worker_name)
                if job is None:
                    await asyncio.sleep(self.settings.poll_interval_seconds)
                    continue
                await self.process_job(job)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Worker loop failed")
                await asyncio.sleep(self.settings.poll_interval_seconds)

    async def process_job(self, job: dict) -> None:
        run_id = UUID(job["run_id"])
        page_id = UUID(job["publisher_page_id"])
        heartbeat_task = asyncio.create_task(self._heartbeat_loop(run_id))
        try:
            page_record = await self.client.get_page(page_id)
            networks = await self.client.get_networks()
            async with BrowserCapture(
                self.settings.navigation_timeout_ms,
                self.settings.browser_ws_endpoint,
                self.settings.headless,
            ) as browser:
                capture = await browser.capture(page_record["url"], networks)

            screenshot_asset = await self.client.upload_asset(
                "page_screenshot", f"{run_id}.png", "image/png", capture["screenshot"]
            )
            html_asset = await self.client.upload_asset(
                "page_html", f"{run_id}.html", "text/html", capture["html"]
            )

            ingested = 0
            for candidate in capture["candidates"]:
                payload = {
                    "idempotency_key": stable_key(str(job["job_id"]), candidate["href"], candidate["title"]),
                    "ad": {
                        "external_id": "browser:" + stable_key(candidate["network_id"], candidate["href"]),
                        "metadata": {"detected_network": candidate["network_hint"]},
                    },
                    "creative": {
                        "title": candidate["title"],
                        "description": candidate.get("description"),
                        "raw_payload": {
                            "image_url": candidate.get("image_url"),
                            "network_hint": candidate["network_hint"],
                        },
                    },
                    "observation": {
                        "publisher_page_id": str(page_id),
                        "network_id": candidate["network_id"],
                        "capture_run_id": str(run_id),
                        "source_url": capture["final_url"],
                        "observed_at": capture["captured_at"],
                        "device_type": "desktop",
                        "viewport_width": capture["viewport"]["width"],
                        "viewport_height": capture["viewport"]["height"],
                        "evidence_asset_id": screenshot_asset["id"],
                        "detection_method": "playwright_dom_selector",
                        "detection_confidence": 0.65,
                        "raw_metadata": {
                            "candidate_url": candidate["href"],
                            "network_hint": candidate["network_hint"],
                            "html_asset_id": html_asset["id"],
                        },
                    },
                }
                await self.client.ingest(payload)
                ingested += 1

            try:
                await self.client.log(
                    run_id,
                    self.settings.worker_name,
                    "info",
                    "page_capture_completed",
                    "Publisher page captured and candidate native ads processed.",
                    {
                        "final_url": capture["final_url"],
                        "http_status": capture["http_status"],
                        "candidate_count": len(capture["candidates"]),
                        "ingested_count": ingested,
                        "screenshot_asset_id": screenshot_asset["id"],
                        "html_asset_id": html_asset["id"],
                    },
                )
            except Exception:
                logger.warning("Could not write success log for run %s", run_id, exc_info=True)
            await self.client.finish(
                run_id,
                self.settings.worker_name,
                "succeeded",
                pages_checked=1,
                ads_detected=ingested,
                result_metadata={
                    "final_url": capture["final_url"],
                    "http_status": capture["http_status"],
                    "screenshot_asset_id": screenshot_asset["id"],
                    "html_asset_id": html_asset["id"],
                    "candidate_count": len(capture["candidates"]),
                    "ingested_count": ingested,
                },
            )
        except Exception as exc:
            logger.exception("Capture job failed: %s", run_id)
            try:
                try:
                    await self.client.log(
                        run_id,
                        self.settings.worker_name,
                        "error",
                        "page_capture_failed",
                        str(exc)[:4000],
                        {"error_type": type(exc).__name__},
                    )
                except Exception:
                    logger.warning("Could not write failure log for run %s", run_id, exc_info=True)
                await self.client.finish(
                    run_id,
                    self.settings.worker_name,
                    "failed",
                    error_code=type(exc).__name__[:80],
                    error_message=str(exc)[:4000] or "Capture failed",
                )
            except Exception:
                logger.exception("Could not report capture failure for run %s", run_id)
        finally:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass
            except Exception:
                logger.warning("Heartbeat task ended with an error for run %s", run_id, exc_info=True)

    async def _heartbeat_loop(self, run_id: UUID) -> None:
        while True:
            await asyncio.sleep(self.settings.heartbeat_interval_seconds)
            try:
                await self.client.heartbeat(
                    run_id,
                    self.settings.worker_name,
                    {"worker": self.settings.worker_name, "heartbeat_at": datetime.now(timezone.utc).isoformat()},
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Heartbeat request failed for run %s; will retry", run_id, exc_info=True)
