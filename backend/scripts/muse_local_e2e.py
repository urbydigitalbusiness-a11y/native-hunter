"""Official repeatable local integration test for the seven Muse agents.

Uses fixture data, a temporary queue and a mocked HTTP transport. It never
accesses the real API, production database, publishers or Coolify.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from app.muse_agents.client import NativeHunterAPI
from app.muse_agents.contracts import AgentResult, AgentTask, Role
from app.muse_agents.evidence import page_evidence
from app.muse_agents.queue import CentralQueue
from app.muse_agents.roles import (
    analyst_summarize,
    hunter_detect,
    landing_metadata,
    orchestrator_plan,
    quality_control,
    scout_discover,
)

PUBLISHER = "https://diario.fixture.example.ar/"
HTML = """
<html><body>
<a href="/economia/nota-1">Nota económica</a>
<div class="taboola"><a href="https://oferta.fixture.example/landing">
<img src="/img/creative.jpg">Oferta financiera observada</a></div>
</body></html>
"""
LANDING = "<html><head><title>Landing fixture</title></head></html>"
FIXTURE_TOKEN = "fixture-token"


def run() -> dict:
    requests: list[tuple[str, str, dict, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        requests.append((request.method, request.url.path, body,
                         request.headers.get("X-Pipeline-Token")))
        if request.url.path == "/capture-runs":
            return httpx.Response(201, json={"id": "run-fixture"})
        if request.url.path == "/ingestion":
            duplicate = sum(path == "/ingestion" for _, path, _, _ in requests) > 1
            return httpx.Response(201, json={
                "duplicate": duplicate,
                "observation": {"id": "observation-fixture"},
            })
        return httpx.Response(200, json={"ok": True})

    api = NativeHunterAPI(
        "https://api.fixture.invalid", FIXTURE_TOKEN,
        transport=httpx.MockTransport(handler),
    )
    try:
        publishers = [{
            "id": "publisher-fixture", "domain": "diario.fixture.example.ar",
            "country_code": "AR", "monitoring_status": "active", "priority": 3,
        }]
        pages = {"publisher-fixture": [{
            "id": "page-fixture", "status": "active", "priority": 4,
            "next_visit_at": "2026-12-29T00:00:00Z",
        }]}
        plan = orchestrator_plan(publishers, pages)
        discovered = scout_discover(HTML, PUBLISHER, ["fixture.example.ar"])
        candidate = hunter_detect(HTML, discovered[0]["url"])[0]
        evidence = page_evidence(
            unavailable_reason="Browser screenshot export unavailable in local validation"
        )
        assert evidence["evidence_asset_id"] is None
        assert evidence["raw_metadata"]["page_screenshot"] == {
            "status": "unavailable",
            "reason": "Browser screenshot export unavailable in local validation",
        }
        landing = landing_metadata(LANDING, candidate["destination_url"])
        qc = quality_control(candidate)
        assert qc["decision"] == "approve", qc
        dashboard_item = {
            "title": candidate["title"], "network_name": candidate["network"],
            "publisher_domain": "diario.fixture.example.ar",
            "device_type": "desktop", "source_url": candidate["source_url"],
            "landing_page": landing, "evidence": evidence,
        }
        analysis = analyst_summarize([dashboard_item])

        capture_run = api.create_capture_run({
            "publisher_page_id": "page-fixture", "worker_name": "stage4-fixture",
        })
        ingestion = {
            "idempotency_key": "stage4-fixture-observation",
            "creative": {"title": candidate["title"]},
            "observation": {
                "publisher_page_id": "page-fixture",
                "network_id": "network-fixture",
                "source_url": candidate["source_url"],
                "observed_at": "2026-12-29T18:50:00Z",
                **evidence,
            },
        }
        first = api.ingest(ingestion)
        second = api.ingest(ingestion)
        assert first["duplicate"] is False
        assert second["duplicate"] is True
        api.update_capture_run(capture_run["id"], {
            "status": "succeeded", "pages_checked": 1, "ads_detected": 1,
        })

        outputs = {
            Role.ORCHESTRATOR: {"planned_roles": [task.role.value for task in plan]},
            Role.SCOUT: {"pages": discovered},
            Role.HUNTER: {"candidate": candidate},
            Role.CAPTURE: {"evidence": evidence},
            Role.LANDING_INSPECTOR: landing,
            Role.QUALITY_CONTROL: qc,
            Role.ANALYST: analysis,
        }
        with tempfile.TemporaryDirectory() as tmp:
            queue = CentralQueue(Path(tmp) / "queue.sqlite3")
            stages = []
            for role, output in outputs.items():
                task = AgentTask(role, "healthcheck", output, f"stage4-{role.value}")
                queue.enqueue(task)
                claimed = queue.claim(role, f"chat-{role.value}")
                assert claimed and claimed["task_id"] == task.task_id
                queue.complete(
                    AgentResult(task.task_id, role, "succeeded",
                                "fixture integrated validation",
                                native_hunter_refs=[output]),
                    f"chat-{role.value}",
                )
                api.agent_log(
                    role.value, "stage4_validated",
                    "Local simulated flow completed", {"fixture": True},
                    capture_run_id=capture_run["id"],
                )
                stages.append(role.value)
            queue_status = queue.status()

        assert stages == [role.value for role in Role]
        assert sum(path == "/agent-logs" for _, path, _, _ in requests) == 7
        assert all(token == FIXTURE_TOKEN for *_, token in requests)
        ingestion_bodies = [body for _, path, body, _ in requests if path == "/ingestion"]
        assert len(ingestion_bodies) == 2
        assert ingestion_bodies[0]["idempotency_key"] == ingestion_bodies[1]["idempotency_key"]
        assert ingestion_bodies[0]["observation"]["evidence_asset_id"] is None
        return {
            "status": "passed", "stages": stages,
            "dashboard_item": dashboard_item, "queue": queue_status,
            "api_calls": [[method, path] for method, path, _, _ in requests],
            "agent_logs": 7, "duplicate_retry": second["duplicate"],
            "real_api_accessed": False, "production_touched": False,
            "migrations_run": False,
        }
    finally:
        api.close()


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
