import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

from app.muse_agents.client import NativeHunterAPI
from app.muse_agents.contracts import AgentResult, AgentState, AgentTask, Role
from app.muse_agents.queue import CentralQueue
from app.muse_agents.roles import (
    analyst_summarize,
    hunter_detect,
    landing_metadata,
    orchestrator_plan,
    quality_control,
    scout_discover,
)
from app.worker.config import WorkerSettings
from app.worker.runner import CaptureWorker

PUBLISHER_HTML = """
<html><head><title>Diario</title></head><body>
<a href="/politica">Política</a><a href="/economia/nota-1?utm_source=x">Nota</a>
<a href="https://other.example/nota">Externa</a>
<div class="taboola"><a href="https://advertiser.example/oferta">
<img src="/creative.jpg">Título del anuncio</a></div>
<div class="OUTBRAIN"><a href="https://advertiser.example/otra">Otro anuncio</a></div>
</body></html>
"""


class MuseQueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.queue = CentralQueue(Path(self.tmp.name) / "queue.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_idempotent_enqueue_claim_heartbeat_complete(self):
        task = AgentTask(Role.SCOUT, "discover", {"domain": "example.ar"}, "same-key")
        first = self.queue.enqueue(task)
        second = self.queue.enqueue(AgentTask(Role.SCOUT, "discover", {}, "same-key"))
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["task_id"], second["task_id"])
        claimed = self.queue.claim(Role.SCOUT, "chat-01")
        self.assertEqual(claimed["status"], "running")
        self.assertIsNone(self.queue.claim(Role.SCOUT, "chat-01b", max_running=1))
        self.queue.heartbeat(task.task_id, "chat-01")
        done = self.queue.complete(AgentResult(task.task_id, Role.SCOUT, "succeeded", "ok"), "chat-01")
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(self.queue.complete(AgentResult(task.task_id, Role.SCOUT, "succeeded", "ok"), "chat-01")["status"], "succeeded")

    def test_fail_retries_and_agent_status(self):
        task = AgentTask(Role.HUNTER, "detect", {}, "retry-key", max_attempts=2)
        self.queue.enqueue(task)
        self.queue.claim(Role.HUNTER, "chat-02")
        failed = self.queue.fail(task.task_id, "chat-02", "temporary")
        self.assertEqual(failed["status"], "queued")
        self.queue.set_agent_status(Role.HUNTER, AgentState.WAITING, chat_id="chat-02")
        self.assertEqual(self.queue.status()["agents"][0]["state"], "aguardando")

    def test_domain_rate_limit(self):
        self.assertTrue(self.queue.reserve_domain_access("example.ar", 60))
        self.assertFalse(self.queue.reserve_domain_access("example.ar", 60))


class MuseRoleTests(unittest.TestCase):
    def test_scout_only_approved_domain(self):
        pages = scout_discover(PUBLISHER_HTML, "https://diario.example.ar/", ["example.ar"])
        urls = [p["url"] for p in pages]
        self.assertIn("https://diario.example.ar/economia/nota-1", urls)
        self.assertNotIn("https://other.example/nota", urls)
        with self.assertRaises(ValueError):
            scout_discover(PUBLISHER_HTML, "https://other.example/", ["example.ar"])

    def test_hunter_qc_and_landing(self):
        candidates = hunter_detect(PUBLISHER_HTML, "https://diario.example.ar/economia/nota-1")
        self.assertEqual({c["network"] for c in candidates}, {"Taboola", "Outbrain"})
        self.assertEqual(candidates[0]["image_url"], "https://diario.example.ar/creative.jpg")
        qc = quality_control(candidates[0])
        self.assertEqual(qc["decision"], "approve")
        self.assertEqual(quality_control(candidates[0], {qc["candidate_key"]})["decision"], "reject")
        meta = landing_metadata("<title>Oferta</title><meta name='description' content='Detalle'>", "https://advertiser.example/oferta")
        self.assertEqual(meta["title"], "Oferta")
        self.assertEqual(meta["description"], "Detalle")

    def test_orchestrator_and_analyst(self):
        publishers = [{"id": "p1", "domain": "example.ar", "country_code": "AR", "monitoring_status": "active", "priority": 3}]
        pages = {"p1": [{"id": "page1", "status": "active", "priority": 4, "next_visit_at": "2026-12-21T00:00:00Z"}]}
        tasks = orchestrator_plan(publishers, pages)
        self.assertEqual([t.role for t in tasks], [Role.SCOUT, Role.CAPTURE])
        report = analyst_summarize([
            {"network_name": "Taboola", "publisher_domain": "example.ar", "device_type": "desktop", "title": "A"},
            {"network_name": "Taboola", "publisher_domain": "example.ar", "device_type": "mobile", "title": "A"},
        ])
        self.assertEqual(report["observations"], 2)
        self.assertEqual(report["recurring_titles"][0]["count"], 2)


class MuseAPIClientTests(unittest.TestCase):
    def setUp(self):
        self.token = "test-secret-token"
        self.requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            if request.url.path == "/fail-401":
                return httpx.Response(401, json={"detail": "unauthorized"})
            if request.url.path == "/fail-422":
                return httpx.Response(422, json={"detail": "invalid payload"})
            if request.url.path == "/assets/upload":
                return httpx.Response(201, json={"id": "asset-1"})
            if request.url.path == "/ingestion":
                return httpx.Response(201, json={"duplicate": True, "observation": {"id": "obs-1"}})
            return httpx.Response(200, json={"ok": True})

        self.client = NativeHunterAPI(
            "https://api.example.test",
            self.token,
            transport=httpx.MockTransport(handler),
        )

    def tearDown(self):
        self.client.close()

    def test_post_patch_and_auth_header(self):
        self.client.ingest({"idempotency_key": "same-key", "creative": {}, "observation": {}})
        self.client.update_capture_run("run-1", {"status": "succeeded", "ads_detected": 0})
        self.assertEqual(self.requests[0].method, "POST")
        self.assertEqual(self.requests[0].headers["X-Pipeline-Token"], self.token)
        self.assertEqual(self.requests[1].method, "PATCH")
        self.assertEqual(self.requests[1].url.path, "/capture-runs/run-1")

    def test_multipart_upload(self):
        result = self.client.upload_asset("creative_image", "creative.png", "image/png", b"png-bytes")
        request = self.requests[-1]
        body = request.read()
        self.assertEqual(result["id"], "asset-1")
        self.assertIn(b'name="asset_type"', body)
        self.assertIn(b'creative_image', body)
        self.assertIn(b'filename="creative.png"', body)
        self.assertIn(b"png-bytes", body)
        self.assertTrue(request.headers["content-type"].startswith("multipart/form-data;"))

    def test_landing_run_and_agent_log_payloads(self):
        self.client.resolve_landing_page({"original_url": "https://example.test"})
        self.client.create_capture_run({"publisher_page_id": "page-1"})
        self.client.agent_log(
            "02 · Hunter", "ad_detected", "Candidate found",
            {"publisher": "A24"}, level="warning", capture_run_id="run-1",
        )
        log_payload = json.loads(self.requests[-1].content)
        self.assertEqual(log_payload["level"], "warning")
        self.assertEqual(log_payload["capture_run_id"], "run-1")

    def test_http_errors_never_include_auth_token(self):
        for path in ("/fail-401", "/fail-422"):
            with self.assertRaises(RuntimeError) as raised:
                self.client._get(path)
            self.assertNotIn(self.token, str(raised.exception))
            self.assertIn(path.split("-")[1], str(raised.exception))

    def test_retry_keeps_same_idempotency_key(self):
        payload = {"idempotency_key": "retry-stable-key", "creative": {}, "observation": {}}
        first = self.client.ingest(payload)
        second = self.client.ingest(payload)
        self.assertTrue(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(json.loads(self.requests[-2].content)["idempotency_key"], "retry-stable-key")
        self.assertEqual(json.loads(self.requests[-1].content)["idempotency_key"], "retry-stable-key")


class WorkerHeartbeatTests(unittest.IsolatedAsyncioTestCase):
    async def test_heartbeat_loop_exists_and_calls_client(self):
        settings = WorkerSettings("https://api.example.com", "token", "worker", 10, 0.01, 60000, None, True)
        worker = CaptureWorker(settings)
        worker.client.heartbeat = AsyncMock()
        import asyncio
        from uuid import uuid4
        task = asyncio.create_task(worker._heartbeat_loop(uuid4()))
        await asyncio.sleep(0.03)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(worker.client.heartbeat.await_count >= 1)
        await worker.close()


if __name__ == "__main__":
    unittest.main()
