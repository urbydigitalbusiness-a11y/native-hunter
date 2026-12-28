import unittest
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.advertisers import (
    create_advertiser, delete_advertiser, get_advertiser,
    list_advertisers, update_advertiser,
)
from app.api.schemas.advertisers import AdvertiserCreate, AdvertiserUpdate
from app.models import Advertiser


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, advertiser=None, rows=None, reference_count=0):
        self.advertiser = advertiser
        self.rows = rows or []
        self.reference_count = reference_count
        self.added = []
        self.deleted = []
        self.commits = 0
        self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is Advertiser and self.advertiser and self.advertiser.id == object_id:
            return self.advertiser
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
        return self.reference_count

    async def delete(self, obj):
        self.deleted.append(obj)


class AdvertiserSchemaTests(unittest.TestCase):
    def test_create_normalizes_name_and_country(self):
        item = AdvertiserCreate(name="  Acme  ", country_code="ar")
        self.assertEqual(item.name, "Acme")
        self.assertEqual(item.country_code, "AR")

    def test_create_rejects_blank_name(self):
        with self.assertRaises(ValidationError):
            AdvertiserCreate(name="   ")

    def test_create_rejects_invalid_country_code(self):
        with self.assertRaises(ValidationError):
            AdvertiserCreate(name="Acme", country_code="1!")

    def test_create_validates_website(self):
        with self.assertRaises(ValidationError):
            AdvertiserCreate(name="Acme", website="javascript:alert(1)")

    def test_create_rejects_website_credentials(self):
        with self.assertRaises(ValidationError):
            AdvertiserCreate(name="Acme", website="https://user:pass@example.com")

    def test_create_rejects_confidence_outside_range(self):
        with self.assertRaises(ValidationError):
            AdvertiserCreate(name="Acme", identification_confidence="1.1")

    def test_update_is_partial_and_allows_clearing_optional_fields(self):
        self.assertEqual(
            AdvertiserUpdate(website=None, country_code=None).model_dump(exclude_unset=True),
            {"website": None, "country_code": None},
        )

    def test_update_rejects_null_name(self):
        with self.assertRaises(ValidationError):
            AdvertiserUpdate(name=None)


class AdvertiserEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.advertiser = SimpleNamespace(
            id=uuid4(), name="Acme", website="https://acme.example",
            country_code="AR", identification_confidence=None,
            identification_source=None,
        )

    async def test_create_advertiser(self):
        db = FakeDB()
        result = await create_advertiser(AdvertiserCreate(name="Acme"), db)
        self.assertEqual(result.name, "Acme")
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.commits, 1)

    async def test_list_advertisers(self):
        db = FakeDB(rows=[self.advertiser])
        result = await list_advertisers(None, None, 50, 0, db)
        self.assertEqual(result, [self.advertiser])
        self.assertIsNotNone(db.last_statement)

    async def test_get_advertiser(self):
        self.assertIs(
            await get_advertiser(self.advertiser.id, FakeDB(advertiser=self.advertiser)),
            self.advertiser,
        )

    async def test_get_unknown_advertiser_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await get_advertiser(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_advertiser(self):
        db = FakeDB(advertiser=self.advertiser)
        result = await update_advertiser(
            self.advertiser.id, AdvertiserUpdate(name="New name", country_code="br"), db
        )
        self.assertIs(result, self.advertiser)
        self.assertEqual(self.advertiser.name, "New name")
        self.assertEqual(self.advertiser.country_code, "BR")
        self.assertEqual(db.commits, 1)

    async def test_update_unknown_advertiser_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await update_advertiser(uuid4(), AdvertiserUpdate(name="New"), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_delete_advertiser_without_references(self):
        db = FakeDB(advertiser=self.advertiser)
        await delete_advertiser(self.advertiser.id, db)
        self.assertEqual(db.deleted, [self.advertiser])
        self.assertEqual(db.commits, 1)

    async def test_delete_advertiser_with_references_is_blocked(self):
        db = FakeDB(advertiser=self.advertiser, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_advertiser(self.advertiser.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])
        self.assertEqual(db.commits, 0)

    async def test_delete_unknown_advertiser_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await delete_advertiser(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
