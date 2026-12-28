import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.landing_pages import (
    create_landing_page, delete_landing_page, get_landing_page,
    list_landing_pages, resolve_landing_page, update_landing_page,
)
from app.api.schemas.landing_pages import LandingPageCreate, LandingPageUpdate
from app.models import AdObservation, Asset, CaptureRun, LandingPage, Offer, RedirectEvent


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, page=None, offer=None, asset=None, rows=None, reference_count=0):
        self.page, self.offer, self.asset = page, offer, asset
        self.rows = rows or []
        self.reference_count = reference_count
        self.added, self.deleted = [], []
        self.commits = self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        mapping = {LandingPage: self.page, Offer: self.offer, Asset: self.asset}
        obj = mapping.get(model)
        return obj if obj is not None and obj.id == object_id else None

    def add(self, obj):
        self.added.append(obj)

    async def execute(self, statement, params=None):
        self.last_statement = statement
        return FakeResult(self.rows)

    async def scalar(self, statement):
        self.last_statement = statement
        return self.reference_count

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, obj):
        return None

    async def delete(self, obj):
        self.deleted.append(obj)


class ResolveFakeDB(FakeDB):
    async def scalar(self, statement):
        return None


class LandingPageSchemaTests(unittest.TestCase):
    def test_create_normalizes_urls_and_domain(self):
        page = LandingPageCreate(original_url=" HTTPS://Example.COM/path ")
        self.assertEqual(page.original_url, "https://example.com/path")
        self.assertIsNone(page.domain)

    def test_rejects_non_http_and_credential_urls(self):
        for url in ("javascript:alert(1)", "ftp://example.com", "https://user:pass@example.com"):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                LandingPageCreate(original_url=url)

    def test_rejects_invalid_hash_and_http_status(self):
        with self.assertRaises(ValidationError):
            LandingPageCreate(original_url="https://example.com", latest_content_hash="abc")
        with self.assertRaises(ValidationError):
            LandingPageCreate(original_url="https://example.com", http_status=700)

    def test_rejects_last_capture_before_first(self):
        with self.assertRaises(ValidationError):
            LandingPageCreate(
                original_url="https://example.com",
                first_captured_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
                last_captured_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
            )

    def test_update_allows_clearing_optional_fields(self):
        self.assertEqual(LandingPageUpdate(final_url=None).model_dump(exclude_unset=True), {"final_url": None})


class LandingPageEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        self.page = SimpleNamespace(
            id=uuid4(), offer_id=None, original_url="https://example.com",
            final_url=None, normalized_final_url=None, domain="example.com",
            http_status=None, content_type=None, first_captured_at=None,
            last_captured_at=None, latest_content_hash=None, latest_text_asset_id=None,
            inspection_status="pending", extra_data={}, created_at=now, updated_at=now,
        )

    async def test_create_landing_page(self):
        db = FakeDB()
        result = await create_landing_page(LandingPageCreate(original_url="https://example.com"), db)
        self.assertEqual(result.original_url, "https://example.com/")
        self.assertEqual(db.commits, 1)
        self.assertEqual(len(db.added), 1)

    async def test_resolve_creates_normalized_destination(self):
        db = ResolveFakeDB()
        now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        result = await resolve_landing_page(
            LandingPageCreate(
                original_url="https://tracker.example/click",
                final_url="https://offer.example/page",
                normalized_final_url="https://offer.example/page",
                domain="offer.example",
                first_captured_at=now,
                last_captured_at=now,
                inspection_status="inspected",
                metadata={"title": "Offer"},
            ),
            db,
        )
        self.assertEqual(result.normalized_final_url, "https://offer.example/page")
        self.assertEqual(db.commits, 1)
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.added[0].extra_data, {"title": "Offer"})

    async def test_create_validates_offer_reference(self):
        with self.assertRaises(HTTPException) as error:
            await create_landing_page(LandingPageCreate(original_url="https://example.com", offer_id=uuid4()), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_list_landing_pages(self):
        db = FakeDB(rows=[self.page])
        result = await list_landing_pages(
            offer_id=None, domain=None, inspection_status=None, search=None,
            captured_after=None, captured_before=None, limit=50, offset=0, db=db,
        )
        self.assertEqual(result, [self.page])

    async def test_list_rejects_invalid_capture_range(self):
        with self.assertRaises(HTTPException) as error:
            await list_landing_pages(
                offer_id=None, domain=None, inspection_status=None, search=None,
                captured_after=datetime(2026, 12, 2, tzinfo=timezone.utc),
                captured_before=datetime(2026, 12, 1, tzinfo=timezone.utc),
                limit=50, offset=0, db=FakeDB(),
            )
        self.assertEqual(error.exception.status_code, 422)

    async def test_get_landing_page(self):
        self.assertIs(await get_landing_page(self.page.id, FakeDB(page=self.page)), self.page)

    async def test_update_landing_page(self):
        db = FakeDB(page=self.page)
        result = await update_landing_page(self.page.id, LandingPageUpdate(inspection_status="inspected"), db)
        self.assertEqual(result.inspection_status, "inspected")
        self.assertEqual(db.commits, 1)

    async def test_update_rejects_invalid_capture_dates(self):
        with self.assertRaises(ValidationError):
            LandingPageUpdate(
                first_captured_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
                last_captured_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
            )

    async def test_delete_without_references(self):
        db = FakeDB(page=self.page)
        await delete_landing_page(self.page.id, db)
        self.assertEqual(db.deleted, [self.page])
        self.assertEqual(db.commits, 1)

    async def test_delete_with_references_is_blocked(self):
        db = FakeDB(page=self.page, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_landing_page(self.page.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])


if __name__ == "__main__":
    unittest.main()
