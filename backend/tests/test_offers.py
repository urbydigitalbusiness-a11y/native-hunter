import unittest
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.offers import create_offer, delete_offer, get_offer, list_offers, update_offer
from app.api.schemas.offers import OfferCreate, OfferUpdate
from app.models import Ad, Advertiser, LandingPage, Offer


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, offer=None, advertiser=None, rows=None, reference_count=0):
        self.offer = offer
        self.advertiser = advertiser
        self.rows = rows or []
        self.reference_count = reference_count
        self.added = []
        self.deleted = []
        self.commits = 0
        self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is Offer and self.offer and self.offer.id == object_id:
            return self.offer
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


class OfferSchemaTests(unittest.TestCase):
    def test_create_normalizes_name_country_and_domain(self):
        item = OfferCreate(name="  CFD Argentina ", country_code="ar", primary_domain="HTTPS://Example.COM/")
        self.assertEqual(item.name, "CFD Argentina")
        self.assertEqual(item.country_code, "AR")
        self.assertEqual(item.primary_domain, "example.com")

    def test_create_rejects_blank_name(self):
        with self.assertRaises(ValidationError):
            OfferCreate(name="  ")

    def test_create_rejects_invalid_domain(self):
        for domain in ("javascript:alert(1)", "example.com/path", "https://user:pass@example.com", "example.com:abc", "example.com:8443"):
            with self.subTest(domain=domain):
                with self.assertRaises(ValidationError):
                    OfferCreate(name="Offer", primary_domain=domain)

    def test_create_rejects_invalid_country_code(self):
        with self.assertRaises(ValidationError):
            OfferCreate(name="Offer", country_code="1!")

    def test_update_rejects_invalid_country_code(self):
        with self.assertRaises(ValidationError):
            OfferUpdate(country_code="1!")

    def test_create_rejects_confidence_outside_range(self):
        with self.assertRaises(ValidationError):
            OfferCreate(name="Offer", classification_confidence="1.2")

    def test_update_allows_partial_payload_and_null_optional_fields(self):
        self.assertEqual(
            OfferUpdate(angle=None, status="paused").model_dump(exclude_unset=True),
            {"angle": None, "status": "paused"},
        )

    def test_update_rejects_null_name_and_status(self):
        for field in ("name", "status"):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    OfferUpdate(**{field: None})


class OfferEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.offer = SimpleNamespace(
            id=uuid4(), advertiser_id=None, name="Test Offer", vertical="finance",
            primary_domain="example.com", status="unverified",
        )

    async def test_create_offer(self):
        db = FakeDB()
        result = await create_offer(OfferCreate(name="Test Offer"), db)
        self.assertEqual(result.name, "Test Offer")
        self.assertEqual(db.commits, 1)
        self.assertEqual(len(db.added), 1)

    async def test_create_rejects_unknown_advertiser(self):
        advertiser_id = uuid4()
        with self.assertRaises(HTTPException) as error:
            await create_offer(OfferCreate(name="Test Offer", advertiser_id=advertiser_id), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_list_offers(self):
        db = FakeDB(rows=[self.offer])
        result = await list_offers(None, None, None, None, 50, 0, db)
        self.assertEqual(result, [self.offer])
        self.assertIsNotNone(db.last_statement)

    async def test_get_offer(self):
        self.assertIs(await get_offer(self.offer.id, FakeDB(offer=self.offer)), self.offer)

    async def test_get_unknown_offer_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await get_offer(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_offer(self):
        db = FakeDB(offer=self.offer)
        result = await update_offer(self.offer.id, OfferUpdate(status="paused", angle="new angle"), db)
        self.assertIs(result, self.offer)
        self.assertEqual(self.offer.status, "paused")
        self.assertEqual(self.offer.angle, "new angle")
        self.assertEqual(db.commits, 1)

    async def test_update_validates_advertiser(self):
        advertiser_id = uuid4()
        with self.assertRaises(HTTPException) as error:
            await update_offer(self.offer.id, OfferUpdate(advertiser_id=advertiser_id), FakeDB(offer=self.offer))
        self.assertEqual(error.exception.status_code, 404)

    async def test_delete_offer_without_references(self):
        db = FakeDB(offer=self.offer)
        await delete_offer(self.offer.id, db)
        self.assertEqual(db.deleted, [self.offer])
        self.assertEqual(db.commits, 1)

    async def test_delete_offer_with_references_is_blocked(self):
        db = FakeDB(offer=self.offer, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_offer(self.offer.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])
        self.assertEqual(db.commits, 0)

    async def test_delete_unknown_offer_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await delete_offer(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
