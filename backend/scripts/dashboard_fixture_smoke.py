"""FIXTURE smoke check for the dashboard API. Not real data.

Exercises overview/agents/operations/detail serialization and auth behaviour
with in-memory fakes, so it runs without a database, S3 or network.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.api.dashboard import (  # noqa: E402
    dashboard_ad_detail,
    dashboard_agents,
    dashboard_operations,
    dashboard_overview,
)
from app.main import app  # noqa: E402
from tests.test_dashboard_api import QueuedDB, _Result, observation_row  # noqa: E402
from app.models import Ad  # noqa: E402


async def main() -> dict:
    overview = await dashboard_overview(
        country_code="AR",
        db=QueuedDB(scalars=[0] * 7 + [None, 0, 0], results=[_Result()] * 6),
    )
    agents = await dashboard_agents(QueuedDB(results=[_Result(scalars=[])]))
    operations = await dashboard_operations(
        QueuedDB(results=[_Result(rows=[]), _Result(rows=[]), _Result(scalars=[]), _Result(scalars=[])])
    )
    ad = SimpleNamespace(id=uuid4(), status="active", external_id="fixture",
                         first_seen_at=None, last_seen_at=None)
    with patch("app.api.dashboard.create_download_url", side_effect=lambda key: f"https://fixture.invalid/{key}"):
        detail = await dashboard_ad_detail(
            ad.id, QueuedDB(results=[_Result(rows=[observation_row(ad_id=ad.id)])], ad=ad)
        )
    settings = SimpleNamespace(capture_pipeline_token="fixture-token")
    with patch("app.api.capture_pipeline.get_settings", return_value=settings):
        client = TestClient(app, raise_server_exceptions=False)
        health = client.get("/health").status_code
        unauthenticated = client.get("/dashboard/overview").status_code
    assert overview["observations_24h"] == 0
    assert len(agents["agents"]) == 7 and not any(a["reported"] for a in agents["agents"])
    assert operations["queue"] == [] and operations["failures"] == []
    assert detail["observations"][0]["evidence_screenshot_url"].startswith("https://fixture.invalid/")
    assert health == 200 and unauthenticated == 401
    return {
        "fixture": True,
        "status": "passed",
        "checks": ["overview-empty", "agents-roster", "operations-empty",
                   "detail-evidence-url", "health-public", "dashboard-auth-required"],
        "real_data_validated": False,
        "production_touched": False,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main()), indent=2))
