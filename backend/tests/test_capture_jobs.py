import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.capture_jobs import (
    create_capture_job,
    delete_capture_job,
    get_capture_job,
    list_capture_jobs,
    update_capture_job,
    claim_capture_job,
)
from app.api.schemas.capture_jobs import CaptureJobCreate, CaptureJobUpdate
from app.models import CaptureJob, CaptureRun, PublisherPage


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows

    def scalar_one_or_none(self):
        return self.rows[0] if self.rows else None


class FakeDB:
    def __init__(self, job=None, page=None, rows=None, run_count=0):
        self.job = job
        self.page = page
        self.rows = rows or []
        self.run_count = run_count
        self.added, self.deleted = [], []
        self.commits = self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is CaptureJob and self.job and self.job.id == object_id:
            return self.job
        if model is PublisherPage and self.page and self.page.id == object_id:
            return self.page
        return None

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, obj):
        return None

    async def execute(self, statement):
        self.last_statement = statement
        return FakeResult(self.rows)

    async def scalar(self, statement):
        self.last_statement = statement
        return self.run_count

    async def delete(self, obj):
        self.deleted.append(obj)


class CaptureJobSchemaTests(unittest.TestCase):
    def test_create_normalizes_job_type(self):
        payload = CaptureJobCreate(
            publisher_page_id=uuid4(), job_type="  PAGE_SCAN ",
            scheduled_at=datetime.now(timezone.utc),
        )
        self.assertEqual(payload.job_type, "page_scan")
        self.assertEqual(payload.max_attempts, 3)

    def test_create_rejects_blank_job_type(self):
        with self.assertRaises(ValidationError):
            CaptureJobCreate(
                publisher_page_id=uuid4(), job_type=" ",
                scheduled_at=datetime.now(timezone.utc),
            )

    def test_create_rejects_invalid_priority_and_attempts(self):
        for field, value in (("priority", 0), ("max_attempts", 11)):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                CaptureJobCreate(
                    publisher_page_id=uuid4(), job_type="page_scan",
                    scheduled_at=datetime.now(timezone.utc), **{field: value},
                )

    def test_update_is_partial_and_rejects_nulls(self):
        self.assertEqual(CaptureJobUpdate(status="cancelled").model_dump(exclude_unset=True), {"status": "cancelled"})
        with self.assertRaises(ValidationError):
            CaptureJobUpdate(status=None)


class CaptureJobEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.page = SimpleNamespace(id=uuid4())
        self.job = SimpleNamespace(
            id=uuid4(), publisher_page_id=self.page.id, job_type="page_scan",
            priority=2, status="queued", scheduled_at=now, attempts=0,
            max_attempts=3, created_at=now, updated_at=now,
        )

    async def test_create_capture_job(self):
        db = FakeDB(page=self.page)
        result = await create_capture_job(
            CaptureJobCreate(
                publisher_page_id=self.page.id, job_type="page_scan",
                scheduled_at=datetime.now(timezone.utc),
            ),
            db,
        )
        self.assertEqual(len(db.added), 1)
        self.assertEqual(result.job_type, "page_scan")
        self.assertEqual(db.commits, 1)

    async def test_create_rejects_unknown_page(self):
        with self.assertRaises(HTTPException) as error:
            await create_capture_job(
                CaptureJobCreate(
                    publisher_page_id=uuid4(), job_type="page_scan",
                    scheduled_at=datetime.now(timezone.utc),
                ),
                FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 404)

    async def test_list_capture_jobs(self):
        db = FakeDB(rows=[self.job])
        result = await list_capture_jobs(
            job_status=None, publisher_page_id=None, job_type=None,
            scheduled_before=None, scheduled_after=None, limit=50, offset=0, db=db,
        )
        self.assertEqual(result, [self.job])
        self.assertIsNotNone(db.last_statement)

    async def test_list_rejects_invalid_schedule_range(self):
        with self.assertRaises(HTTPException) as error:
            await list_capture_jobs(
                job_status=None, publisher_page_id=None, job_type=None,
                scheduled_before=datetime(2026, 1, 1, tzinfo=timezone.utc),
                scheduled_after=datetime(2026, 1, 2, tzinfo=timezone.utc),
                limit=50, offset=0, db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)


    async def test_claim_capture_job_atomically_marks_running_and_increments_attempts(self):
        db = FakeDB(rows=[self.job])
        result = await claim_capture_job(db)
        self.assertIs(result, self.job)
        self.assertEqual(self.job.status, "running")
        self.assertEqual(self.job.attempts, 1)
        self.assertEqual(db.commits, 1)

    async def test_claim_returns_none_when_queue_is_empty(self):
        db = FakeDB()
        self.assertIsNone(await claim_capture_job(db))
        self.assertEqual(db.commits, 0)

    async def test_get_capture_job(self):
        self.assertIs(await get_capture_job(self.job.id, FakeDB(job=self.job)), self.job)

    async def test_get_unknown_job_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await get_capture_job(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_capture_job_and_valid_transition(self):
        db = FakeDB(job=self.job)
        result = await update_capture_job(
            self.job.id, CaptureJobUpdate(status="running", priority=4), db,
        )
        self.assertIs(result, self.job)
        self.assertEqual(self.job.status, "running")
        self.assertEqual(self.job.priority, 4)
        self.assertEqual(db.commits, 1)

    async def test_update_rejects_invalid_transition(self):
        self.job.status = "succeeded"
        with self.assertRaises(HTTPException) as error:
            await update_capture_job(self.job.id, CaptureJobUpdate(status="queued"), FakeDB(job=self.job))
        self.assertEqual(error.exception.status_code, 409)

    async def test_update_rejects_retry_after_max_attempts(self):
        self.job.status = "failed"
        self.job.attempts = 3
        with self.assertRaises(HTTPException) as error:
            await update_capture_job(self.job.id, CaptureJobUpdate(status="queued"), FakeDB(job=self.job))
        self.assertEqual(error.exception.status_code, 409)

    async def test_delete_capture_job_without_history(self):
        db = FakeDB(job=self.job)
        await delete_capture_job(self.job.id, db)
        self.assertEqual(db.deleted, [self.job])
        self.assertEqual(db.commits, 1)

    async def test_delete_rejects_job_with_history(self):
        db = FakeDB(job=self.job, run_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_capture_job(self.job.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])

    async def test_delete_rejects_running_job(self):
        self.job.status = "running"
        with self.assertRaises(HTTPException) as error:
            await delete_capture_job(self.job.id, FakeDB(job=self.job))
        self.assertEqual(error.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
