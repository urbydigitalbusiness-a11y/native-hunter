import unittest

from app.scripts.import_publishers import (
    load_inventory,
    normalize_url,
    publisher_groups,
)


class PublisherInventoryTests(unittest.TestCase):
    def test_inventory_is_valid_and_unique(self):
        rows = load_inventory()
        self.assertEqual(len(rows), 47)
        normalized = [normalize_url(row["url"]) for row in rows]
        self.assertEqual(len(normalized), len(set(normalized)))
        self.assertTrue(all(row["monitoring_enabled"] is False for row in rows))

    def test_only_publishers_and_distribution_pages_are_eligible(self):
        rows = load_inventory()
        eligible = [
            row for row in rows
            if row["category"] in {"publisher", "distribution"}
        ]
        self.assertEqual(len(eligible), 39)
        self.assertEqual(len(publisher_groups(eligible)), 31)

    def test_url_normalization_removes_tracking_and_fragment(self):
        self.assertEqual(
            normalize_url("https://EXAMPLE.com/news/?utm_source=x&ref=home#top"),
            "https://example.com/news?ref=home",
        )

    def test_url_normalization_preserves_functional_query(self):
        self.assertEqual(
            normalize_url("https://example.com/path?id=42"),
            "https://example.com/path?id=42",
        )


if __name__ == "__main__":
    unittest.main()
