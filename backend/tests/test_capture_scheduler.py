import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from app.api.capture_scheduler import schedule_due_pages


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class _Database:
    def __init__(self, pages, active_job_id=None):
        self.pages = pages
        self.active_job_id = active_job_id
        self.added = []
        self.execute = AsyncMock(return_value=_Rows(pages))
        self.scalar = AsyncMock(return_value=active_job_id)
        self.commit = AsyncMock()

    def add(self, value):
        self.added.append(value)


class CaptureSchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def test_schedules_due_page_and_advances_next_visit(self):
        page = SimpleNamespace(
            id=uuid4(),
            priority=4,
            crawl_frequency_minutes=60,
            next_visit_at=None,
        )
        db = _Database([page])

        result = await schedule_due_pages(limit=10, db=db)

        self.assertEqual(result, {"scheduled": 1, "skipped_active": 0, "checked": 1})
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.added[0].publisher_page_id, page.id)
        self.assertEqual(db.added[0].job_type, "publisher_page")
        self.assertEqual(db.added[0].priority, 4)
        self.assertEqual(db.added[0].status, "queued")
        self.assertEqual(db.added[0].max_attempts, 3)
        self.assertGreater(page.next_visit_at, datetime.now(timezone.utc))
        db.commit.assert_awaited_once()

    async def test_skips_page_with_existing_active_job(self):
        page = SimpleNamespace(
            id=uuid4(),
            priority=2,
            crawl_frequency_minutes=1440,
            next_visit_at=None,
        )
        db = _Database([page], active_job_id=uuid4())

        result = await schedule_due_pages(limit=10, db=db)

        self.assertEqual(result, {"scheduled": 0, "skipped_active": 1, "checked": 1})
        self.assertEqual(db.added, [])
        self.assertGreater(page.next_visit_at, datetime.now(timezone.utc))
        db.commit.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
