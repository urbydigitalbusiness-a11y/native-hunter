import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.schemas.publishers import PublisherCreate, PublisherUpdate
from app.api.capture_pipeline import require_pipeline_token
from app.db.session import get_db
from app.main import app


class MissingPublisherDB:
    async def get(self, model, publisher_id):
        return None


async def override_get_db():
    yield MissingPublisherDB()


class PublisherSchemaTests(unittest.TestCase):
    def test_create_normalizes_domain_and_country(self):
        publisher = PublisherCreate(
            name="  Example News  ",
            domain="HTTPS://WWW.EXAMPLE.COM/news",
            country_code=" ar ",
        )
        self.assertEqual(publisher.name, "Example News")
        self.assertEqual(publisher.domain, "www.example.com")
        self.assertEqual(publisher.country_code, "AR")

    def test_create_rejects_invalid_domain(self):
        with self.assertRaises(ValidationError):
            PublisherCreate(name="Example", domain="not a domain")

    def test_create_rejects_priority_out_of_range(self):
        with self.assertRaises(ValidationError):
            PublisherCreate(name="Example", domain="example.com", priority=9)

    def test_update_allows_partial_payload(self):
        update = PublisherUpdate(monitoring_status="paused")
        self.assertEqual(update.model_dump(exclude_unset=True), {"monitoring_status": "paused"})

    def test_update_normalizes_country_code_before_length_validation(self):
        update = PublisherUpdate(country_code=" ar ")
        self.assertEqual(update.country_code, "AR")

    def test_update_rejects_null_for_non_nullable_fields(self):
        for field in ("name", "domain", "country_code", "monitoring_status", "priority"):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    PublisherUpdate(**{field: None})

    def test_update_rejects_blank_name(self):
        with self.assertRaises(ValidationError):
            PublisherUpdate(name="   ")


class PublisherRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[require_pipeline_token] = lambda: None
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_pipeline_token, None)

    def test_create_rejects_invalid_payload_with_http_422(self):
        response = self.client.post(
            "/publishers",
            json={"name": "Example", "domain": "example.com", "priority": None},
        )
        self.assertEqual(response.status_code, 422)

    def test_get_unknown_publisher_returns_http_404(self):
        response = self.client.get(f"/publishers/{uuid4()}")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Publisher not found.")

    def test_patch_unknown_publisher_returns_http_404(self):
        response = self.client.patch(f"/publishers/{uuid4()}", json={"name": "Updated"})
        self.assertEqual(response.status_code, 404)

    def test_delete_unknown_publisher_returns_http_404(self):
        response = self.client.delete(f"/publishers/{uuid4()}")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
