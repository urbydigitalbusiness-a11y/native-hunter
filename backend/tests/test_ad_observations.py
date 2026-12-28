import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.ad_observations import (
    create_ad_observation,
    delete_ad_observation,
    get_ad_observation,
    list_ad_observations,
    update_ad_observation,
)
from app.api.schemas.ad_observations import AdObservationCreate, AdObservationUpdate
from app.models import (
    Ad, AdCreative, AdNetwork, AdObservation, Asset, CaptureRun,
    LandingPage, Publisher, PublisherPage,
)


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, observation=None, rows=None, references=None):
        self.observation = observation
        self.rows = rows or []
        self.references = references or {}
        self.added, self.deleted = [], []
        self.commits = self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is AdObservation and self.observation and self.observation.id == object_id:
            return self.observation
        return self.references.get((model, object_id))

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

    async def delete(self, obj):
        self.deleted.append(obj)


class AdObservationSchemaTests(unittest.TestCase):
    def test_create_requires_and_normalizes_source_url(self):
        item = AdObservationCreate(
            ad_id=uuid4(), creative_id=uuid4(), publisher_id=uuid4(),
            source_url="  https://example.com/article  ",
            observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        self.assertEqual(item.source_url, "https://example.com/article")
        self.assertEqual(item.raw_metadata, {})

    def test_create_rejects_blank_source_url(self):
        with self.assertRaises(ValidationError):
            AdObservationCreate(
                ad_id=uuid4(), creative_id=uuid4(), publisher_id=uuid4(),
                source_url="  ", observed_at=datetime.now(timezone.utc),
            )

    def test_confidence_must_be_between_zero_and_one(self):
        with self.assertRaises(ValidationError):
            AdObservationCreate(
                ad_id=uuid4(), creative_id=uuid4(), publisher_id=uuid4(),
                source_url="https://example.com", observed_at=datetime.now(timezone.utc),
                detection_confidence=Decimal("1.2"),
            )

    def test_update_rejects_null_required_fields_but_allows_clearing_optional_fk(self):
        with self.assertRaises(ValidationError):
            AdObservationUpdate(ad_id=None)
        self.assertEqual(
            AdObservationUpdate(publisher_page_id=None).model_dump(exclude_unset=True),
            {"publisher_page_id": None},
        )


class AdObservationEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.observation = SimpleNamespace(
            id=uuid4(), ad_id=uuid4(), creative_id=uuid4(), publisher_id=uuid4(),
            publisher_page_id=None, network_id=None, source_url="https://example.com",
            observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc), device_type="mobile",
            viewport_width=390, viewport_height=844, placement_label=None, position_hint=None,
            landing_page_id=None, capture_run_id=None, evidence_asset_id=None,
            detection_method="dom", detection_confidence=Decimal("0.900"),
            raw_metadata={}, created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )

    def create_payload(self):
        return AdObservationCreate(
            ad_id=uuid4(), creative_id=uuid4(), publisher_id=uuid4(),
            source_url="https://example.com", observed_at=datetime.now(timezone.utc),
        )

    async def test_create_validates_all_required_references(self):
        payload = self.create_payload()
        with self.assertRaises(HTTPException) as error:
            await create_ad_observation(payload, FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_create_observation(self):
        payload = self.create_payload()
        refs = {
            (Ad, payload.ad_id): object(),
            (AdCreative, payload.creative_id): object(),
            (Publisher, payload.publisher_id): object(),
        }
        db = FakeDB(references=refs)
        result = await create_ad_observation(payload, db)
        self.assertEqual(result.source_url, "https://example.com")
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.commits, 1)

    async def test_get_and_unknown_observation(self):
        db = FakeDB(observation=self.observation)
        self.assertIs(await get_ad_observation(self.observation.id, db), self.observation)
        with self.assertRaises(HTTPException) as error:
            await get_ad_observation(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_list_observations(self):
        db = FakeDB(rows=[self.observation])
        result = await list_ad_observations(
            device_type=None, detection_method=None, limit=50, offset=0, db=db,
        )
        self.assertEqual(result, [self.observation])
        self.assertIsNotNone(db.last_statement)

    async def test_list_rejects_invalid_observed_range(self):
        with self.assertRaises(HTTPException) as error:
            await list_ad_observations(
                observed_from=datetime(2026, 1, 2, tzinfo=timezone.utc),
                observed_to=datetime(2026, 1, 1, tzinfo=timezone.utc),
                device_type=None, detection_method=None, limit=50, offset=0,
                db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)

    async def test_update_observation(self):
        db = FakeDB(observation=self.observation)
        result = await update_ad_observation(
            self.observation.id, AdObservationUpdate(device_type="desktop"), db,
        )
        self.assertIs(result, self.observation)
        self.assertEqual(self.observation.device_type, "desktop")
        self.assertEqual(db.commits, 1)

    async def test_delete_observation(self):
        db = FakeDB(observation=self.observation)
        await delete_ad_observation(self.observation.id, db)
        self.assertEqual(db.deleted, [self.observation])
        self.assertEqual(db.commits, 1)


if __name__ == "__main__":
    unittest.main()
