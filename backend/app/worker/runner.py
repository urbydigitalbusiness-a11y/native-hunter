from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from app.worker.browser import BrowserCapture
from app.worker.client import NativeHunterClient
from app.worker.config import WorkerSettings
from app.worker.detector import stable_key
from app.worker.intelligence import classify_offer_signals
from app.worker.robots import assert_robots_allowed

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
                try:
                    await self.client.recover_expired()
                except Exception:
                    logger.warning("Could not recover expired capture leases", exc_info=True)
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
            if page_record.get("status") != "active":
                raise RuntimeError("Publisher page is not active; capture blocked.")
            await assert_robots_allowed(page_record["url"])
            networks = await self.client.get_networks()
            ingested = 0
            creative_images_uploaded = 0
            device_results = []
            async with BrowserCapture(
                self.settings.navigation_timeout_ms,
                self.settings.browser_ws_endpoint,
                self.settings.headless,
            ) as browser:
                for device_type in ("desktop", "mobile"):
                    capture = await browser.capture(page_record["url"], networks, device_type=device_type)
                    screenshot_asset = await self.client.upload_asset(
                        "page_screenshot",
                        f"{run_id}-{device_type}.png",
                        "image/png",
                        capture["screenshot"],
                    )
                    html_asset = await self.client.upload_asset(
                        "page_html",
                        f"{run_id}-{device_type}.html",
                        "text/html",
                        capture["html"],
                    )
                    device_ingested = 0
                    for candidate in capture["candidates"]:
                        destination = candidate.get("destination") or {}
                        intelligence = classify_offer_signals(
                            candidate.get("title"),
                            candidate.get("description"),
                            destination.get("metadata") or {},
                            destination.get("domain"),
                        )
                        landing_page_id = None
                        if destination.get("inspection_status") == "inspected":
                            try:
                                landing_page = await self.client.resolve_landing_page({
                                    "original_url": destination["original_url"],
                                    "final_url": destination["final_url"],
                                    "normalized_final_url": destination["normalized_final_url"],
                                    "domain": destination["domain"],
                                    "http_status": destination.get("http_status"),
                                    "content_type": destination.get("content_type"),
                                    "first_captured_at": capture["captured_at"],
                                    "last_captured_at": capture["captured_at"],
                                    "inspection_status": "inspected",
                                    "metadata": destination.get("metadata") or {},
                                })
                                landing_page_id = landing_page["id"]
                            except Exception:
                                logger.warning(
                                    "Could not persist landing page for %s",
                                    candidate["href"],
                                    exc_info=True,
                                )
                        image_asset_id = None
                        image_content = candidate.get("image_content")
                        if image_content:
                            try:
                                image_asset = await self.client.upload_asset(
                                    "creative_image",
                                    candidate.get("image_filename", "creative.bin"),
                                    candidate["image_content_type"],
                                    image_content,
                                )
                                image_asset_id = image_asset["id"]
                                creative_images_uploaded += 1
                            except Exception:
                                logger.warning(
                                    "Could not upload original creative image for %s",
                                    candidate["href"],
                                    exc_info=True,
                                )

                        payload = {
                            "idempotency_key": stable_key(
                                str(job["job_id"]), device_type, candidate["href"], candidate["title"]
                            ),
                            "ad": {
                                "external_id": "browser:" + stable_key(candidate["network_id"], candidate["href"]),
                                "metadata": {"detected_network": candidate["network_hint"]},
                            },
                            "creative": {
                                "title": candidate["title"],
                                "description": candidate.get("description"),
                                "image_asset_id": image_asset_id,
                                "raw_payload": {
                                    "image_url": candidate.get("image_url"),
                                    "network_hint": candidate["network_hint"],
                                    "image_download_error": candidate.get("image_download_error"),
                                },
                            },
                            "observation": {
                                "publisher_page_id": str(page_id),
                                "network_id": candidate["network_id"],
                                "capture_run_id": str(run_id),
                                "source_url": capture["final_url"],
                                "observed_at": capture["captured_at"],
                                "device_type": device_type,
                                "viewport_width": capture["viewport"]["width"],
                                "viewport_height": capture["viewport"]["height"],
                                "evidence_asset_id": screenshot_asset["id"],
                                "landing_page_id": landing_page_id,
                                "detection_method": "playwright_dom_selector",
                                "detection_confidence": 0.65,
                                "raw_metadata": {
                                    "candidate_url": candidate["href"],
                                    "network_hint": candidate["network_hint"],
                                    "destination": {
                                        key: value for key, value in destination.items()
                                        if key != "metadata"
                                    },
                                    "destination_metadata": destination.get("metadata") or {},
                                    "offer_intelligence": intelligence,
                                    "html_asset_id": html_asset["id"],
                                },
                            },
                        }
                        if not (candidate.get("network_id") and candidate.get("title")
                                and candidate.get("href") and screenshot_asset.get("id")):
                            logger.warning("QC gate rejected candidate without network/title/destination/evidence")
                            continue
                        await self.client.ingest(payload)
                        ingested += 1
                        device_ingested += 1

                    device_results.append({
                        "device_type": device_type,
                        "http_status": capture["http_status"],
                        "final_url": capture["final_url"],
                        "candidate_count": len(capture["candidates"]),
                        "ingested_count": device_ingested,
                        "viewport": capture["viewport"],
                        "screenshot_asset_id": screenshot_asset["id"],
                        "html_asset_id": html_asset["id"],
                    })

            try:
                await self.client.log(
                    run_id,
                    self.settings.worker_name,
                    "info",
                    "page_capture_completed",
                    "Publisher page captured on desktop and mobile.",
                    {
                        "devices": device_results,
                        "ingested_count": ingested,
                        "creative_images_uploaded": creative_images_uploaded,
                    },
                )
            except Exception:
                logger.warning("Could not write success log for run %s", run_id, exc_info=True)
            await self.client.finish(
                run_id,
                self.settings.worker_name,
                "succeeded",
                pages_checked=len(device_results),
                ads_detected=ingested,
                result_metadata={
                    "devices": device_results,
                    "ingested_count": ingested,
                    "creative_images_uploaded": creative_images_uploaded,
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
                await self.client.heartbeat(run_id, self.settings.worker_name, {"state": "capturing"})
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Capture heartbeat failed for run %s", run_id, exc_info=True)
