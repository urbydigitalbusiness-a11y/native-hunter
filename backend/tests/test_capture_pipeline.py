import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.capture_pipeline import (
    MAX_RETRY_DELAY_SECONDS,
    _assert_worker,
    _heartbeat_at,
    _retry_delay,
)
from app.api.schemas.capture_pipeline import (
    PipelineClaimRequest,
    PipelineFinishRequest,
    PipelineHeartbeatRequest,
)


class CapturePipelineSchemaTests(unittest.TestCase):
    def test_worker_names_are_trimmed(self):
        self.assertEqual(PipelineClaimRequest(worker_name=" muse-01 ").worker_name, "muse-01")
        self.assertEqual(PipelineHeartbeatRequest(worker_name=" muse-01 ").worker_name, "muse-01")

    def test_blank_worker_is_rejected(self):
        with self.assertRaises(ValidationError):
            PipelineClaimRequest(worker_name="   ")

    def test_failed_finish_requires_error_at_service_boundary(self):
        payload = PipelineFinishRequest(worker_name="muse-01", status="failed")
        self.assertIsNone(payload.error_code)
        self.assertIsNone(payload.error_message)


class CapturePipelineLogicTests(unittest.TestCase):
    def test_retry_delay_uses_exponential_backoff_and_cap(self):
        self.assertEqual(_retry_delay(1), 60)
        self.assertEqual(_retry_delay(2), 120)
        self.assertEqual(_retry_delay(3), 240)
        self.assertEqual(_retry_delay(20), MAX_RETRY_DELAY_SECONDS)

    def test_heartbeat_falls_back_to_run_start(self):
        started = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        run = SimpleNamespace(started_at=started, result_metadata={})
        self.assertEqual(_heartbeat_at(run), started)

    def test_heartbeat_parses_iso_timestamp(self):
        started = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        heartbeat = started + timedelta(minutes=2)
        run = SimpleNamespace(
            started_at=started,
            result_metadata={"heartbeat_at": heartbeat.isoformat()},
        )
        self.assertEqual(_heartbeat_at(run), heartbeat)

    def test_worker_ownership_is_enforced(self):
        run = SimpleNamespace(status="running", worker_name="muse-01")
        with self.assertRaises(HTTPException) as error:
            _assert_worker(run, "muse-02")
        self.assertEqual(error.exception.status_code, 409)

    def test_terminal_runs_cannot_be_heartbeat(self):
        run = SimpleNamespace(status="succeeded", worker_name="muse-01")
        with self.assertRaises(HTTPException) as error:
            _assert_worker(run, "muse-01")
        self.assertEqual(error.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
