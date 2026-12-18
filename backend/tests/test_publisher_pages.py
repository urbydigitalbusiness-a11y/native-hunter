import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.schemas.publisher_pages import (
    PublisherPageCreate,
    PublisherPageUpdate,
    normalize_page_url,
)
from app.db.session import get_db
from app.main import app


class MissingPageDB:
    async def get(self, model, object_id):
        return None


async def override_get_db():
    yield MissingPageDB()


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


class PublisherPageRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)

    def test_create_under_unknown_publisher_returns_404(self):
        response = self.client.post(
            f"/publishers/{uuid4()}/pages",
            json={"url": "https://example.com/news"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Publisher not found.")

    def test_get_unknown_page_returns_404(self):
        response = self.client.get(f"/publisher-pages/{uuid4()}")
        self.assertEqual(response.status_code, 404)

    def test_patch_unknown_page_returns_404(self):
        response = self.client.patch(f"/publisher-pages/{uuid4()}", json={"status": "paused"})
        self.assertEqual(response.status_code, 404)

    def test_delete_unknown_page_returns_404(self):
        response = self.client.delete(f"/publisher-pages/{uuid4()}")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
