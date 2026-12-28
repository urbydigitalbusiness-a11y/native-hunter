import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException

from app.api.dashboard import dashboard_ad_library, dashboard_summary


class MappingResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, scalars=None, rows=None):
        self.scalars = list(scalars or [])
        self.rows = rows or []
        self.statements = []

    async def scalar(self, statement):
        self.statements.append(statement)
        return self.scalars.pop(0) if self.scalars else 0

    async def execute(self, statement):
        self.statements.append(statement)
        return MappingResult(self.rows)


class DashboardTests(unittest.IsolatedAsyncioTestCase):
    async def test_summary_returns_live_totals_and_zero_defaults(self):
        db = FakeDB(scalars=[12, 8, 6, 4, 10, 7, 3])
        result = await dashboard_summary(db)
        self.assertEqual(result, {
            "observations": 12,
            "ads": 8,
            "creatives": 6,
            "offers": 4,
            "publishers": 10,
            "landing_pages": 7,
            "networks": 3,
        })
        self.assertEqual(len(db.statements), 7)

    async def test_summary_empty_database_returns_zeroes(self):
        result = await dashboard_summary(FakeDB())
        self.assertTrue(all(value == 0 for value in result.values()))

    async def test_library_serializes_rows_and_returns_pagination(self):
        observed_at = datetime(2026, 12, 18, tzinfo=timezone.utc)
        observation_id, creative_id, ad_id = uuid4(), uuid4(), uuid4()
        db = FakeDB(
            scalars=[1],
            rows=[{
                "observation_id": observation_id,
                "creative_id": creative_id,
                "ad_id": ad_id,
                "landing_page_id": None,
                "observed_at": observed_at,
                "title": "Example creative",
                "creative_image_url": "https://cdn.example/image.webp",
            }],
        )
        result = await dashboard_ad_library(
            search="Example", country_code="ar", network_id=None,
            device_type="mobile", domain=None, observed_from=None,
            observed_to=None, limit=20, offset=0, db=db,
        )
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["limit"], 20)
        self.assertEqual(result["items"][0]["observation_id"], str(observation_id))
        self.assertEqual(result["items"][0]["observed_at"], observed_at.isoformat())
        self.assertEqual(result["items"][0]["title"], "Example creative")
        self.assertEqual(len(db.statements), 2)

    async def test_library_rejects_invalid_date_range(self):
        with self.assertRaises(HTTPException) as error:
            await dashboard_ad_library(
                observed_from=datetime(2026, 12, 19, tzinfo=timezone.utc),
                observed_to=datetime(2026, 12, 18, tzinfo=timezone.utc),
                limit=30, offset=0, db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)
