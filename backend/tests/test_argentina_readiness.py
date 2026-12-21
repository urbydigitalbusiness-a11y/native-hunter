import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.api.dashboard import dashboard_ad_library
from app.api.schemas.ad_networks import AdNetworkCreate
from app.api.schemas.publishers import PublisherCreate
from app.main import app
from app.muse_agents.client import NativeHunterAPI
from app.muse_agents.contracts import AgentTask, Role
from app.worker.detector import detect_network_id
from app.worker.robots import RobotsDisallowed, assert_robots_allowed


class ReadinessDefaultsTests(unittest.TestCase):
    def test_publisher_and_network_are_born_paused(self):
        publisher = PublisherCreate(name="Example", domain="example.com.ar")
        self.assertEqual(publisher.monitoring_status, "paused")
        self.assertEqual(publisher.country_code, "AR")
        self.assertEqual(AdNetworkCreate(name="Taboola").status, "paused")

    def test_queue_task_types_are_allowlisted_per_role(self):
        AgentTask(Role.CAPTURE, "capture_publisher_page", {}, "k1")
        with self.assertRaises(ValueError):
            AgentTask(Role.SCOUT, "capture_publisher_page", {}, "k2")

    def test_detector_requires_canonical_network_name(self):
        markup = '<div class="trc_rbox"></div>'
        self.assertIsNone(detect_network_id(markup, "https://x.example", [{"id": "1", "name": "Taboola BR"}]))
        self.assertEqual(
            detect_network_id(markup, "https://x.example", [{"id": "2", "name": "taboola"}]), "2"
        )

    def test_client_requires_token_and_https_outside_localhost(self):
        with self.assertRaises(ValueError):
            NativeHunterAPI(base_url="https://api.example.com", token="")
        with self.assertRaises(ValueError):
            NativeHunterAPI(base_url="http://api.example.com", token="secret")
        client = NativeHunterAPI(base_url="http://localhost:8000", token="secret")
        client.close()


class ApiAuthTests(unittest.TestCase):
    def test_health_is_public_and_dashboard_requires_token(self):
        settings = SimpleNamespace(capture_pipeline_token="secret")
        with patch("app.api.capture_pipeline.get_settings", return_value=settings):
            client = TestClient(app, raise_server_exceptions=False)
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/dashboard/summary").status_code, 401)
            self.assertEqual(client.get("/publishers").status_code, 401)
            self.assertEqual(
                client.get(f"/assets/{uuid4()}/download-url").status_code, 401
            )


class _MappingResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class _FakeDB:
    def __init__(self, rows):
        self.rows = rows

    async def scalar(self, statement):
        return len(self.rows)

    async def execute(self, statement):
        return _MappingResult(self.rows)


class DashboardImageUrlTests(unittest.IsolatedAsyncioTestCase):
    async def test_library_presigns_creative_image_from_storage_key(self):
        row = {
            "observation_id": uuid4(),
            "creative_id": uuid4(),
            "ad_id": uuid4(),
            "landing_page_id": None,
            "evidence_asset_id": uuid4(),
            "observed_at": datetime(2026, 12, 21, tzinfo=timezone.utc),
            "title": "Creative",
            "creative_image_url": None,
            "creative_storage_provider": "s3",
            "creative_storage_key": "assets/ab/abcdef",
        }
        with patch(
            "app.api.dashboard.create_download_url",
            return_value="https://storage.example/assets/ab/abcdef?sig=1",
        ):
            result = await dashboard_ad_library(
                search=None, country_code="AR", network_id=None, device_type=None,
                domain=None, observed_from=None, observed_to=None,
                limit=30, offset=0, db=_FakeDB([row]),
            )
        item = result["items"][0]
        self.assertEqual(item["creative_image_url"], "https://storage.example/assets/ab/abcdef?sig=1")
        self.assertNotIn("creative_storage_key", item)
        self.assertIsInstance(item["evidence_asset_id"], str)


class RobotsTests(unittest.IsolatedAsyncioTestCase):
    async def _check(self, status, body=""):
        def handler(request):
            return httpx.Response(status, text=body)

        await assert_robots_allowed(
            "https://diario.example.ar/nota",
            transport=httpx.MockTransport(handler),
        )

    async def test_missing_robots_allows_capture(self):
        await self._check(404)

    async def test_disallow_blocks_capture(self):
        with self.assertRaises(RobotsDisallowed):
            await self._check(200, "User-agent: *\nDisallow: /\n")

    async def test_forbidden_robots_blocks_capture(self):
        with self.assertRaises(RobotsDisallowed):
            await self._check(403)


if __name__ == "__main__":
    unittest.main()
