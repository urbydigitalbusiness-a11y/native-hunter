import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.agent_logs import create_agent_log, list_agent_logs
from app.api.schemas.agent_logs import AgentLogCreate
from app.models import AgentLog, CaptureRun


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, run=None, rows=None):
        self.run = run
        self.rows = rows or []
        self.added = []
        self.commits = self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is CaptureRun and self.run is not None and self.run.id == object_id:
            return self.run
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


class AgentLogSchemaTests(unittest.TestCase):
    def test_normalizes_text_and_level(self):
        payload = AgentLogCreate(
            agent_name=" muse-01 ", level=" WARNING ",
            event_type=" ad_detected ", message=" detected ",
        )
        self.assertEqual(payload.agent_name, "muse-01")
        self.assertEqual(payload.level, "warning")
        self.assertEqual(payload.event_type, "ad_detected")
        self.assertEqual(payload.message, "detected")
        self.assertEqual(payload.context, {})

    def test_rejects_unknown_level_and_blank_message(self):
        with self.assertRaises(ValidationError):
            AgentLogCreate(agent_name="muse", level="trace", event_type="scan", message="ok")
        with self.assertRaises(ValidationError):
            AgentLogCreate(agent_name="muse", level="info", event_type="scan", message="  ")


class AgentLogEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        self.run = SimpleNamespace(id=uuid4())

    async def test_create_agent_log(self):
        db = FakeDB(run=self.run)
        result = await create_agent_log(
            AgentLogCreate(
                capture_run_id=self.run.id, agent_name="muse-01",
                level="info", event_type="scan_started", message="Started scan",
            ),
            db,
        )
        self.assertEqual(result.agent_name, "muse-01")
        self.assertEqual(result.capture_run_id, self.run.id)
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.commits, 1)

    async def test_create_rejects_unknown_capture_run(self):
        with self.assertRaises(HTTPException) as error:
            await create_agent_log(
                AgentLogCreate(
                    capture_run_id=uuid4(), agent_name="muse-01",
                    level="error", event_type="scan_failed", message="Failed",
                ),
                FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 404)

    async def test_create_log_without_run(self):
        db = FakeDB()
        result = await create_agent_log(
            AgentLogCreate(
                agent_name="muse-01", level="debug",
                event_type="heartbeat", message="Alive",
            ),
            db,
        )
        self.assertIsNone(result.capture_run_id)
        self.assertEqual(db.commits, 1)

    async def test_list_logs(self):
        row = SimpleNamespace(
            id=uuid4(), capture_run_id=self.run.id, agent_name="muse-01",
            level="warning", event_type="retry", message="Retrying",
            context={}, created_at=self.now,
        )
        db = FakeDB(rows=[row])
        result = await list_agent_logs(
            capture_run_id=self.run.id, agent_name="muse-01", level="WARNING",
            event_type=None, created_after=None, created_before=None,
            limit=50, offset=0, db=db,
        )
        self.assertEqual(result, [row])
        self.assertIsNotNone(db.last_statement)

    async def test_list_rejects_invalid_level_and_date_range(self):
        with self.assertRaises(HTTPException) as error:
            await list_agent_logs(
                capture_run_id=None, agent_name=None, level="trace",
                event_type=None, created_after=None, created_before=None,
                limit=50, offset=0, db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)

        with self.assertRaises(HTTPException) as error:
            await list_agent_logs(
                capture_run_id=None, agent_name=None, level=None,
                event_type=None, created_after=self.now,
                created_before=datetime(2026, 12, 17, tzinfo=timezone.utc),
                limit=50, offset=0, db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
