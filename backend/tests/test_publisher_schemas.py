import unittest

from pydantic import ValidationError

from app.api.schemas.publishers import PublisherCreate, PublisherUpdate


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

    def test_update_rejects_blank_name(self):
        with self.assertRaises(ValidationError):
            PublisherUpdate(name="   ")


if __name__ == "__main__":
    unittest.main()
