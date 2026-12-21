import unittest
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.publisher_pages import (
    create_publisher_page,
    delete_publisher_page,
    get_publisher_page,
    list_publisher_pages,
    update_publisher_page,
)
from app.api.schemas.publisher_pages import (
    PublisherPageCreate,
    PublisherPageUpdate,
    normalize_page_url,
)
from app.models import Publisher, PublisherPage


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, publisher=None, page=None, rows=None, reference_count=0):
        self.publisher = publisher
        self.page = page
        self.rows = rows or []
        self.reference_count = reference_count
        self.added = []
        self.deleted = []
        self.commits = 0
        self.rollbacks = 0
        self.last_statement = None

    async def get(self, model, object_id):
        if model is Publisher:
            return self.publisher if self.publisher and self.publisher.id == object_id else None
        if model is PublisherPage:
            return self.page if self.page and self.page.id == object_id else None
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


class PublisherPageSchemaTests(unittest.TestCase):
    def test_create_normalizes_url_for_storage(self):
        payload = PublisherPageCreate(url=" HTTPS://WWW.Example.com:443/news#latest ")
        self.assertEqual(normalize_page_url(payload.url), "https://www.example.com/news")

    def test_create_accepts_query_string_and_preserves_it(self):
        payload = PublisherPageCreate(url="https://example.com/news?page=2")
        self.assertEqual(normalize_page_url(payload.url), "https://example.com/news?page=2")

    def test_create_rejects_non_http_url(self):
        with self.assertRaises(ValidationError):
            PublisherPageCreate(url="javascript:alert(1)")

    def test_create_rejects_url_with_credentials(self):
        with self.assertRaises(ValidationError):
            PublisherPageCreate(url="https://user:pass@example.com/news")

    def test_create_rejects_too_frequent_crawl_interval(self):
        with self.assertRaises(ValidationError):
            PublisherPageCreate(url="https://example.com/news", crawl_frequency_minutes=1)

    def test_update_allows_partial_payload(self):
        update = PublisherPageUpdate(status="paused")
        self.assertEqual(update.model_dump(exclude_unset=True), {"status": "paused"})

    def test_update_rejects_null_for_required_fields(self):
        for field in ("url", "status", "crawl_frequency_minutes", "priority"):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    PublisherPageUpdate(**{field: None})


class PublisherPageEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.publisher = SimpleNamespace(id=uuid4(), domain="example.com")
        self.page = SimpleNamespace(
            id=uuid4(),
            publisher_id=self.publisher.id,
            url="https://example.com/news",
            normalized_url="https://example.com/news",
            status="pending",
            priority=2,
            crawl_frequency_minutes=1440,
        )

    async def test_create_page_persists_normalized_url(self):
        db = FakeDB(publisher=self.publisher)
        result = await create_publisher_page(
            self.publisher.id,
            PublisherPageCreate(url=" HTTPS://Example.com:443/news#top "),
            db,
        )
        self.assertEqual(len(db.added), 1)
        self.assertEqual(result.normalized_url, "https://example.com/news")
        self.assertEqual(result.url, "HTTPS://Example.com:443/news#top")
        self.assertEqual(db.commits, 1)

    async def test_create_under_unknown_publisher_returns_404(self):
        db = FakeDB()
        with self.assertRaises(HTTPException) as error:
            await create_publisher_page(
                uuid4(), PublisherPageCreate(url="https://example.com/news"), db
            )
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(db.commits, 0)

    async def test_list_returns_pages_for_publisher(self):
        db = FakeDB(publisher=self.publisher, rows=[self.page])
        result = await list_publisher_pages(self.publisher.id, None, None, 50, 0, db)
        self.assertEqual(result, [self.page])
        self.assertIsNotNone(db.last_statement)

    async def test_list_unknown_publisher_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await list_publisher_pages(uuid4(), db=FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_get_returns_existing_page(self):
        db = FakeDB(page=self.page)
        result = await get_publisher_page(self.page.id, db)
        self.assertIs(result, self.page)

    async def test_get_unknown_page_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await get_publisher_page(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_update_changes_only_submitted_fields(self):
        db = FakeDB(page=self.page)
        result = await update_publisher_page(
            self.page.id, PublisherPageUpdate(status="paused", priority=4), db
        )
        self.assertIs(result, self.page)
        self.assertEqual(self.page.status, "paused")
        self.assertEqual(self.page.priority, 4)
        self.assertEqual(self.page.url, "https://example.com/news")
        self.assertEqual(db.commits, 1)

    async def test_update_url_recalculates_normalized_url(self):
        db = FakeDB(publisher=self.publisher, page=self.page)
        await update_publisher_page(
            self.page.id, PublisherPageUpdate(url="HTTPS://WWW.Example.com:443/section"), db
        )
        self.assertEqual(self.page.normalized_url, "https://www.example.com/section")

    async def test_update_unknown_page_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await update_publisher_page(uuid4(), PublisherPageUpdate(status="paused"), FakeDB())
        self.assertEqual(error.exception.status_code, 404)

    async def test_delete_page_without_history(self):
        db = FakeDB(page=self.page)
        await delete_publisher_page(self.page.id, db)
        self.assertEqual(db.deleted, [self.page])
        self.assertEqual(db.commits, 1)

    async def test_delete_page_with_history_is_blocked(self):
        db = FakeDB(page=self.page, reference_count=1)
        with self.assertRaises(HTTPException) as error:
            await delete_publisher_page(self.page.id, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(db.deleted, [])
        self.assertEqual(db.commits, 0)

    async def test_delete_unknown_page_returns_404(self):
        with self.assertRaises(HTTPException) as error:
            await delete_publisher_page(uuid4(), FakeDB())
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
