import unittest
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.ad_creatives import (
    create_ad_creative,
    delete_ad_creative,
    get_ad_creative,
    list_ad_creatives,
    update_ad_creative,
)
from app.api.schemas.ad_creatives import AdCreativeCreate, AdCreativeUpdate
from app.models import AdCreative, AdCreativeAssignment, AdObservation, Asset


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, creative=None, rows=None, reference_count=0, references=None):
        self.creative = creative
        self.rows = rows or []
        self.reference_count = reference_count
        self.references = references or {}
        self.added, self.deleted = [], []
        self.commits = self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is AdCreative and self.creative and self.creative.id == object_id:
            return self.creative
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

    async def scalar(self, statement):
        self.last_statement = statement
        return self.reference_count

    async def delete(self, obj):
        self.deleted.append(obj)


class AdCreativeSchemaTests(unittest.TestCase):
    def test_create_normalizes_fingerprint(self):
        item = AdCreativeCreate(fingerprint=" ABC123 ")
        self.assertEqual(item.fingerprint, "abc123")
        self.assertEqual(item.raw_payload, {})

    def test_create_rejects_blank_fingerprint(self):
        with self.assertRaises(ValidationError):
            AdCreativeCreate(fingerprint="   ")

    def test_create_rejects_invalid_seen_order(self):
        with self.assertRaises(ValidationError):
            AdCreativeCreate(
                fingerprint="abc",
                first_seen_at="2026-01-02T00:00:00Z",
                last_seen_at="2026-01-01T00:00:00Z",
            )

    def test_update_rejects_null_fingerprint_and_payload(self):
        with self.assertRaises(ValidationError):
            AdCreativeUpdate(fingerprint=None)
        with self.assertRaises(ValidationError):
            AdCreativeUpdate(raw_payload=None)

    def test_update_can_clear_optional_image_asset(self):
        self.assertEqual(
            AdCreativeUpdate(image_asset_id=None).model_dump(exclude_unset=True),
            {"image_asset_id": None},
        )


class AdCreativeEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.creative = SimpleNamespace(
            id=uuid4(), fingerprint="abc", title="Title", description="Description",
            call_to_action=None, image_asset_id=None, format="image", language="es",
            device_hint="mobile", first_seen_at=None, last_seen_at=None,
            raw_payload={}, created_at=datetime(2026, 1, 1),
        )

    async def test_create_ad_creative(self):
        db = FakeDB()
        result = await create_ad_creative(AdCreativeCreate(fingerprint="abc"), db)
        self.assertEqual(result.fingerprint, "abc")
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.commits, 1)

    async def test_create_validates_image_asset(self):
        with self.assertRaises(HTTPException) as error:
            await create_ad_creative(
                AdCreativeCreate(fingerprint="abc", image_asset_id=uuid4()),
                FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 404)

    async def test_list_ad_creatives(self):
        db = FakeDB(rows=[self.creative])
        result = await list_ad_creatives(None, None, None, None, None, 50, 0, db)
        self.assertEqual(result, [self.creative])
        self.assertIsNotNone(db.last_statement)

    async def test_get_and_unknown_ad_creative(self):
        self.assertIs(
            await get_ad_creative(self.creative.id, FakeDB(creative=self.creative)),
            self.creative,
        )
        with self.assertRaises(HTTPException) as error:
            await get_ad_creative(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_ad_creative(self):
        db = FakeDB(creative=self.creative)
        result = await update_ad_creative(
            self.creative.id,
            AdCreativeUpdate(title="Updated"),
            db,
        )
        self.assertIs(result, self.creative)
        self.assertEqual(self.creative.title, "Updated")
        self.assertEqual(db.commits, 1)

    async def test_update_rejects_invalid_existing_date_order(self):
        self.creative.first_seen_at = datetime(2026, 1, 2)
        db = FakeDB(creative=self.creative)
        with self.assertRaises(HTTPException) as error:
            await update_ad_creative(
                self.creative.id,
                AdCreativeUpdate(last_seen_at=datetime(2026, 1, 1)),
                db,
            )
        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(db.commits, 0)

    async def test_delete_without_references(self):
        db = FakeDB(creative=self.creative)
        await delete_ad_creative(self.creative.id, db)
        self.assertEqual(db.deleted, [self.creative])
        self.assertEqual(db.commits, 1)

    async def test_delete_with_references_is_blocked(self):
        db = FakeDB(creative=self.creative, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_ad_creative(self.creative.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])
        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
