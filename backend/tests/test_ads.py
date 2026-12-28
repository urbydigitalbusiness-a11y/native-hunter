import unittest
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.ads import create_ad, delete_ad, get_ad, list_ads, update_ad
from app.api.schemas.ads import AdCreate, AdUpdate
from app.models import Ad, AdNetwork, Advertiser, Offer


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, ad=None, rows=None, reference_count=0, references=None):
        self.ad = ad
        self.rows = rows or []
        self.reference_count = reference_count
        self.references = references or {}
        self.added, self.deleted = [], []
        self.commits = self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is Ad and self.ad and self.ad.id == object_id:
            return self.ad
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


class AdSchemaTests(unittest.TestCase):
    def test_create_defaults_and_normalizes_external_id(self):
        item = AdCreate(external_id=" ext-1 ")
        self.assertEqual(item.external_id, "ext-1")
        self.assertEqual(item.status, "active")

    def test_create_rejects_invalid_status(self):
        with self.assertRaises(ValidationError):
            AdCreate(status="unknown")

    def test_create_rejects_last_seen_before_first_seen(self):
        with self.assertRaises(ValidationError):
            AdCreate(first_seen_at="2026-01-02T00:00:00Z", last_seen_at="2026-01-01T00:00:00Z")

    def test_update_allows_clearing_optional_relationships(self):
        self.assertEqual(
            AdUpdate(offer_id=None).model_dump(exclude_unset=True),
            {"offer_id": None},
        )

    def test_update_rejects_null_status(self):
        with self.assertRaises(ValidationError):
            AdUpdate(status=None)


class AdEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ad = SimpleNamespace(
            id=uuid4(), advertiser_id=None, offer_id=None, network_id=None,
            external_id="external-1", status="active", first_seen_at=None,
            last_seen_at=None, extra_data={},
        )

    async def test_create_ad(self):
        db = FakeDB()
        result = await create_ad(AdCreate(external_id="x"), db)
        self.assertEqual(result.external_id, "x")
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.commits, 1)

    async def test_create_validates_referenced_advertiser(self):
        with self.assertRaises(HTTPException) as error:
            await create_ad(AdCreate(advertiser_id=uuid4()), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_list_ads(self):
        db = FakeDB(rows=[self.ad])
        self.assertEqual(await list_ads(None, None, None, None, None, 50, 0, db), [self.ad])
        self.assertIsNotNone(db.last_statement)

    async def test_get_ad_and_unknown_ad(self):
        self.assertIs(await get_ad(self.ad.id, FakeDB(ad=self.ad)), self.ad)
        with self.assertRaises(HTTPException) as error:
            await get_ad(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_ad(self):
        db = FakeDB(ad=self.ad)
        result = await update_ad(self.ad.id, AdUpdate(status="paused"), db)
        self.assertIs(result, self.ad)
        self.assertEqual(self.ad.status, "paused")
        self.assertEqual(db.commits, 1)

    async def test_update_validates_referenced_network(self):
        with self.assertRaises(HTTPException) as error:
            await update_ad(self.ad.id, AdUpdate(network_id=uuid4()), FakeDB(ad=self.ad))
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_rejects_last_seen_before_existing_first_seen(self):
        self.ad.first_seen_at = __import__("datetime").datetime(2026, 1, 2)
        db = FakeDB(ad=self.ad)
        with self.assertRaises(HTTPException) as error:
            await update_ad(
                self.ad.id,
                AdUpdate(last_seen_at=__import__("datetime").datetime(2026, 1, 1)),
                db,
            )
        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(db.commits, 0)

    async def test_update_rejects_first_seen_after_existing_last_seen(self):
        self.ad.last_seen_at = __import__("datetime").datetime(2026, 1, 2)
        db = FakeDB(ad=self.ad)
        with self.assertRaises(HTTPException) as error:
            await update_ad(
                self.ad.id,
                AdUpdate(first_seen_at=__import__("datetime").datetime(2026, 1, 3)),
                db,
            )
        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(db.commits, 0)

    async def test_delete_ad_without_references(self):
        db = FakeDB(ad=self.ad)
        await delete_ad(self.ad.id, db)
        self.assertEqual(db.deleted, [self.ad])
        self.assertEqual(db.commits, 1)

    async def test_delete_ad_with_references_is_blocked(self):
        db = FakeDB(ad=self.ad, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_ad(self.ad.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])
        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
