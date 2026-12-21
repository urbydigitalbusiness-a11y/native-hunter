import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

from app.api.dashboard import dashboard_ad_detail, dashboard_overview
from app.models import Ad


class _Mappings:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class _Result:
    def __init__(self, rows=None, scalars=None):
        self.rows = rows or []
        self._scalars = scalars or []

    def mappings(self):
        return _Mappings(self.rows)

    def scalars(self):
        return SimpleNamespace(all=lambda: self._scalars)

    def all(self):
        return self.rows


class QueuedDB:
    def __init__(self, scalars=None, results=None, ad=None):
        self.scalars = list(scalars or [])
        self.results = list(results or [])
        self.ad = ad

    async def scalar(self, statement):
        return self.scalars.pop(0) if self.scalars else 0

    async def execute(self, statement):
        return self.results.pop(0) if self.results else _Result()

    async def get(self, model, object_id):
        return self.ad if model is Ad and self.ad and self.ad.id == object_id else None


def observation_row(**overrides):
    row = {
        "observation_id": uuid4(), "creative_id": uuid4(), "ad_id": uuid4(),
        "landing_page_id": uuid4(), "evidence_asset_id": uuid4(),
        "publisher_id": uuid4(), "network_id": uuid4(),
        "observed_at": datetime(2026, 12, 21, tzinfo=timezone.utc),
        "device_type": "mobile", "source_url": "https://diario.example.ar/nota",
        "title": "Oferta", "description": "Desc", "call_to_action": "Ver más",
        "creative_image_url": None, "creative_storage_provider": "s3",
        "creative_storage_key": "assets/aa/creative",
        "evidence_public_url": None, "evidence_storage_provider": "s3",
        "evidence_storage_key": "assets/bb/screenshot",
        "publisher_name": "Diario", "publisher_domain": "diario.example.ar",
        "country_code": "AR", "network_name": "Taboola",
        "landing_page_url": "https://oferta.example/landing",
        "advertiser_name": "Adv", "offer_name": "Offer",
    }
    row.update(overrides)
    return row


class DashboardDetailTests(unittest.IsolatedAsyncioTestCase):
    async def test_detail_returns_history_and_evidence_urls(self):
        ad = SimpleNamespace(
            id=uuid4(), status="active", external_id="ext-1",
            first_seen_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
            last_seen_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        )
        rows = [observation_row(ad_id=ad.id), observation_row(ad_id=ad.id, device_type="desktop")]
        db = QueuedDB(results=[_Result(rows=rows)], ad=ad)
        with patch("app.api.dashboard.create_download_url", side_effect=lambda key: f"https://s3.example/{key}"):
            result = await dashboard_ad_detail(ad.id, db)
        self.assertEqual(result["observation_count"], 2)
        self.assertEqual(result["publishers"], ["diario.example.ar"])
        self.assertEqual(sorted(result["devices"]), ["desktop", "mobile"])
        self.assertEqual(
            result["observations"][0]["evidence_screenshot_url"],
            "https://s3.example/assets/bb/screenshot",
        )
        self.assertEqual(result["landing_page_url"], "https://oferta.example/landing")

    async def test_detail_unknown_ad_404(self):
        with self.assertRaises(HTTPException) as error:
            await dashboard_ad_detail(uuid4(), QueuedDB())
        self.assertEqual(error.exception.status_code, 404)


class DashboardOverviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_overview_empty_database_is_zeroes_not_fixtures(self):
        # 7 summary scalars + last_observed + 24h + 7d
        db = QueuedDB(scalars=[0] * 7 + [None, 0, 0], results=[_Result()] * 7)
        result = await dashboard_overview(country_code="AR", db=db)
        self.assertEqual(result["observations_24h"], 0)
        self.assertIsNone(result["last_observed_at"])
        self.assertEqual(result["recent_observations"], [])
        self.assertEqual(result["by_network"], [])
        self.assertEqual(result["observations_by_day"], [])


if __name__ == "__main__":
    unittest.main()


class DashboardAgentsOperationsTests(unittest.IsolatedAsyncioTestCase):
    async def test_agents_roster_never_invents_status(self):
        from app.api.dashboard import dashboard_agents

        result = await dashboard_agents(QueuedDB(results=[_Result(scalars=[])]))
        self.assertEqual(len(result["agents"]), 7)
        self.assertTrue(all(not a["reported"] for a in result["agents"]))

    async def test_operations_empty_is_empty(self):
        from app.api.dashboard import dashboard_operations

        db = QueuedDB(results=[_Result(rows=[]), _Result(rows=[]), _Result(scalars=[]), _Result(scalars=[])])
        # by_status calls happen after list queries in the payload construction
        result = await dashboard_operations(db)
        self.assertEqual(result["queue"], [])
        self.assertEqual(result["recent_runs"], [])
        self.assertEqual(result["failures"], [])
