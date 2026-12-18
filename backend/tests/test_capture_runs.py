import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.capture_runs import (
    create_capture_run,
    delete_capture_run,
    get_capture_run,
    list_capture_runs,
    update_capture_run,
)
from app.api.schemas.capture_runs import CaptureRunCreate, CaptureRunUpdate
from app.models import CaptureJob, CaptureRun, LandingPage, PublisherPage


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
    def __init__(self, run=None, job=None, page=None, landing=None, rows=None):
        self.run, self.job, self.page, self.landing = run, job, page, landing
        self.rows = rows or []
        self.added, self.commits, self.rollbacks = [], 0, 0
        self.last_statement = None

    async def get(self, model, object_id):
        mapping = {
            CaptureRun: self.run,
            CaptureJob: self.job,
            PublisherPage: self.page,
            LandingPage: self.landing,
        }
        obj = mapping.get(model)
        return obj if obj is not None and obj.id == object_id else None

    def add(self, obj):
        self.added.append(obj)

    async def execute(self, statement):
        self.last_statement = statement
        return FakeResult(self.rows)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, obj):
        return None


class CaptureRunSchemaTests(unittest.TestCase):
    def test_create_requires_job_or_page(self):
        with self.assertRaises(ValidationError):
            CaptureRunCreate()

    def test_create_normalizes_worker_name(self):
        payload = CaptureRunCreate(publisher_page_id=uuid4(), worker_name="  muse-01 ")
        self.assertEqual(payload.worker_name, "muse-01")

    def test_update_rejects_null_and_negative_counters(self):
        with self.assertRaises(ValidationError):
            CaptureRunUpdate(status=None)
        with self.assertRaises(ValidationError):
            CaptureRunUpdate(pages_checked=-1)


class CaptureRunEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        self.page = SimpleNamespace(id=uuid4())
        self.job = SimpleNamespace(id=uuid4(), publisher_page_id=self.page.id, status="running")
        self.run = SimpleNamespace(
            id=uuid4(), capture_job_id=self.job.id, publisher_page_id=self.page.id,
            landing_page_id=None, status="running", started_at=self.now,
            finished_at=None, worker_name="muse-01", error_code=None,
            error_message=None, pages_checked=0, ads_detected=0,
            result_metadata={}, created_at=self.now,
        )

    async def test_create_run_for_running_job(self):
        db = FakeDB(job=self.job, page=self.page)
        result = await create_capture_run(CaptureRunCreate(capture_job_id=self.job.id), db)
        self.assertEqual(result.status, "running")
        self.assertEqual(result.publisher_page_id, self.page.id)
        self.assertEqual(db.commits, 1)

    async def test_create_run_rejects_non_running_job(self):
        self.job.status = "queued"
        with self.assertRaises(HTTPException) as error:
            await create_capture_run(CaptureRunCreate(capture_job_id=self.job.id), FakeDB(job=self.job))
        self.assertEqual(error.exception.status_code, 409)

    async def test_create_run_rejects_unknown_page(self):
        with self.assertRaises(HTTPException) as error:
            await create_capture_run(CaptureRunCreate(publisher_page_id=uuid4()), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_list_runs(self):
        db = FakeDB(rows=[self.run])
        result = await list_capture_runs(
            run_status=None, capture_job_id=None, publisher_page_id=None,
            started_before=None, started_after=None, limit=50, offset=0, db=db,
        )
        self.assertEqual(result, [self.run])

    async def test_list_rejects_invalid_date_range(self):
        with self.assertRaises(HTTPException) as error:
            await list_capture_runs(
                run_status=None, capture_job_id=None, publisher_page_id=None,
                started_before=self.now, started_after=datetime(2026, 12, 19, tzinfo=timezone.utc),
                limit=50, offset=0, db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)

    async def test_get_run(self):
        self.assertIs(await get_capture_run(self.run.id, FakeDB(run=self.run)), self.run)

    async def test_update_success_sets_finished_at(self):
        db = FakeDB(run=self.run)
        result = await update_capture_run(self.run.id, CaptureRunUpdate(status="succeeded", pages_checked=12, ads_detected=3), db)
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(result.pages_checked, 12)
        self.assertIsNotNone(result.finished_at)

    async def test_update_failed_requires_error(self):
        with self.assertRaises(HTTPException) as error:
            await update_capture_run(self.run.id, CaptureRunUpdate(status="failed"), FakeDB(run=self.run))
        self.assertEqual(error.exception.status_code, 422)

    async def test_update_rejects_finish_before_start(self):
        with self.assertRaises(HTTPException) as error:
            await update_capture_run(
                self.run.id,
                CaptureRunUpdate(status="succeeded", finished_at=datetime(2026, 12, 18, 11, 0, tzinfo=timezone.utc)),
                FakeDB(run=self.run),
            )
        self.assertEqual(error.exception.status_code, 422)

    async def test_terminal_run_is_immutable(self):
        self.run.status = "succeeded"
        with self.assertRaises(HTTPException) as error:
            await update_capture_run(self.run.id, CaptureRunUpdate(pages_checked=9), FakeDB(run=self.run))
        self.assertEqual(error.exception.status_code, 409)

    async def test_delete_is_forbidden(self):
        with self.assertRaises(HTTPException) as error:
            await delete_capture_run(self.run.id, FakeDB(run=self.run))
        self.assertEqual(error.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
