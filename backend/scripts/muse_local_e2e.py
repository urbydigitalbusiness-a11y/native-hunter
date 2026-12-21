"""Local, non-production E2E for the Muse agent layer.

It exercises: configured Argentina publisher fixture -> Scout -> Hunter ->
Capture evidence payload -> Landing Inspector -> Quality Control -> Analyst,
with the central queue and a fake Native Hunter dashboard response. It does
not touch production, run migrations, or click an ad.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.muse_agents.contracts import AgentResult, AgentTask, Role
from app.muse_agents.queue import CentralQueue
from app.muse_agents.roles import analyst_summarize, hunter_detect, landing_metadata, quality_control, scout_discover

PUBLISHER = "https://diario.fixture.example.ar/"
HTML = """
<html><body>
<a href="/economia/nota-1">Nota económica</a>
<div id="taboola-below"><a href="https://oferta.fixture.example/landing">
<img src="/img/creative.jpg">Oferta financiera observada</a></div>
</body></html>
"""
LANDING = "<html><head><title>Landing fixture</title><meta name='description' content='Página de destino'></head></html>"


def run() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        queue = CentralQueue(Path(tmp) / "queue.sqlite3")
        stages = []
        pages = scout_discover(HTML, PUBLISHER, ["fixture.example.ar"])
        candidates = hunter_detect(HTML, pages[0]["url"])
        candidate = candidates[0]
        evidence = {
            "desktop": {"viewport": [1440, 1000], "screenshot_sha256": hashlib.sha256(b"desktop-fixture").hexdigest(), "html_sha256": hashlib.sha256(HTML.encode()).hexdigest()},
            "mobile": {"viewport": [390, 844], "screenshot_sha256": hashlib.sha256(b"mobile-fixture").hexdigest(), "html_sha256": hashlib.sha256(HTML.encode()).hexdigest()},
        }
        landing = landing_metadata(LANDING, candidate["destination_url"])
        qc = quality_control(candidate)
        assert qc["decision"] == "approve", qc
        dashboard_item = {
            "title": candidate["title"], "network_name": candidate["network"],
            "publisher_domain": "diario.fixture.example.ar", "device_type": "desktop",
            "source_url": candidate["source_url"], "landing_page": landing,
            "evidence": evidence,
        }
        for role, payload in [
            (Role.SCOUT, {"pages": pages}), (Role.HUNTER, {"candidates": candidates}),
            (Role.CAPTURE, {"evidence": evidence}), (Role.LANDING_INSPECTOR, landing),
            (Role.QUALITY_CONTROL, qc), (Role.ANALYST, analyst_summarize([dashboard_item])),
        ]:
            task = AgentTask(role, "healthcheck", payload, f"e2e-{role.value}")
            queue.enqueue(task)
            claimed = queue.claim(role, f"chat-{role.value}")
            assert claimed and claimed["task_id"] == task.task_id
            queue.complete(AgentResult(task.task_id, role, "succeeded", "fixture stage completed",
                                       native_hunter_refs=[{"dashboard_item": dashboard_item}]), f"chat-{role.value}")
            stages.append(role.value)
        return {"status": "passed", "stages": stages, "dashboard_item": dashboard_item,
                "queue": queue.status(), "production_touched": False, "migrations_run": False}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
