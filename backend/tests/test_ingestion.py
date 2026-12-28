import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.ingestion import _creative_fingerprint, ingest_agent_capture
from app.api.schemas.ingestion import IngestionCreate
from app.models import (
    Ad, AdCreative, AdCreativeAssignment, AdNetwork, AdObservation,
    Advertiser, Asset, CaptureRun, LandingPage, Offer, Publisher, PublisherPage,
)


class FakeScalars:
    def __init__(self, value=None):
        self.value = value

    def first(self):
        return self.value


class FakeResult:
    def __init__(self, value=None):
        self.value = value

    def scalars(self):
        return FakeScalars(self.value)


class FakeDB:
    def __init__(self, refs=None, existing=None):
        self.refs = refs or {}
        self.existing = existing
        self.added = []
        self.commits = self.rollbacks = self.flushes = 0

    async def get(self, model, object_id):
        if model is AdCreativeAssignment:
            return self.refs.get((model, object_id))
        return self.refs.get((model, object_id))

    async def scalar(self, statement):
        return self.refs.get(("scalar", statement))

    async def execute(self, statement, params=None):
        if params and "key" in params:
            return FakeResult()
        return FakeResult(self.existing)

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        self.flushes += 1
        for item in self.added:
            if getattr(item, "id", None) is None:
                item.id = uuid4()

    async def commit(self):
        # Simulate SQLAlchemy's commit-time flush and database-generated defaults.
        self.commits += 1
        await self.flush()

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, item):
        if isinstance(item, AdObservation):
            if item.id is None:
                item.id = uuid4()
            if item.created_at is None:
                item.created_at = datetime.now(timezone.utc)


class IngestionSchemaTests(unittest.TestCase):
    def test_requires_key_and_creative_and_normalizes(self):
        now = datetime.now(timezone.utc)
        payload = IngestionCreate(
            idempotency_key="  event-123 ",
            creative={"title": "Ad headline"},
            observation={
                "publisher_page_id": str(uuid4()),
                "network_id": str(uuid4()),
                "source_url": " https://publisher.example/story ",
                "observed_at": now,
            },
        )
        self.assertEqual(payload.idempotency_key, "event-123")
        self.assertEqual(payload.observation.source_url, "https://publisher.example/story")

    def test_rejects_blank_idempotency_key(self):
        with self.assertRaises(ValidationError):
            IngestionCreate(
                idempotency_key=" ",
                creative={"title": "Ad"},
                observation={
                    "publisher_page_id": str(uuid4()),
                    "network_id": str(uuid4()),
                    "source_url": "https://publisher.example",
                    "observed_at": datetime.now(timezone.utc),
                },
            )

    def test_fingerprint_is_deterministic(self):
        values = {"title": "Headline", "description": "Text"}
        self.assertEqual(_creative_fingerprint(values), _creative_fingerprint(dict(reversed(list(values.items())))))


class IngestionEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        self.publisher = SimpleNamespace(
            id=uuid4(), domain="publisher.example",
            monitoring_status="active", country_code="AR",
        )
        self.page = SimpleNamespace(id=uuid4(), publisher_id=self.publisher.id, status="active")
        self.network = SimpleNamespace(id=uuid4(), status="active")
        self.run = SimpleNamespace(id=uuid4(), publisher_page_id=self.page.id)

    def payload(self):
        return IngestionCreate(
            idempotency_key="capture-event-1",
            creative={"title": "Example ad", "description": "Description"},
            observation={
                "publisher_page_id": self.page.id,
                "network_id": self.network.id,
                "capture_run_id": self.run.id,
                "source_url": "https://publisher.example/article",
                "observed_at": self.now,
            },
        )

    async def test_ingestion_rejects_unknown_publisher_page(self):
        with self.assertRaises(HTTPException) as error:
            await ingest_agent_capture(self.payload(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_creates_ad_creative_assignment_and_observation(self):
        db = FakeDB(refs={
            (PublisherPage, self.page.id): self.page,
            (Publisher, self.publisher.id): self.publisher,
            (AdNetwork, self.network.id): self.network,
            (CaptureRun, self.run.id): self.run,
        })
        result = await ingest_agent_capture(self.payload(), db)
        self.assertFalse(result["duplicate"])
        self.assertEqual(db.commits, 1)
        self.assertEqual(len(db.added), 4)
        self.assertEqual(result["observation"]["publisher_id"], str(self.page.publisher_id))

    async def test_ingestion_rejects_capture_run_from_other_page(self):
        other_run = SimpleNamespace(id=self.run.id, publisher_page_id=uuid4())
        db = FakeDB(refs={
            (PublisherPage, self.page.id): self.page,
            (Publisher, self.publisher.id): self.publisher,
            (AdNetwork, self.network.id): self.network,
            (CaptureRun, self.run.id): other_run,
        })
        with self.assertRaises(HTTPException) as error:
            await ingest_agent_capture(self.payload(), db)
        self.assertEqual(error.exception.status_code, 422)

    async def test_duplicate_idempotency_key_returns_existing_observation(self):
        existing = SimpleNamespace(
            id=uuid4(), ad_id=uuid4(), creative_id=uuid4(),
            publisher_id=uuid4(), publisher_page_id=self.page.id,
            network_id=self.network.id, source_url="https://publisher.example/article",
            observed_at=self.now, device_type=None, viewport_width=None,
            viewport_height=None, placement_label=None, position_hint=None,
            landing_page_id=None, capture_run_id=self.run.id, evidence_asset_id=None,
            detection_method=None, detection_confidence=None,
            raw_metadata={"ingestion_idempotency_key": "capture-event-1"},
            created_at=self.now,
        )
        db = FakeDB(existing=existing)
        result = await ingest_agent_capture(self.payload(), db)
        self.assertTrue(result["duplicate"])
        self.assertEqual(result["ad_id"], str(existing.ad_id))
        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
