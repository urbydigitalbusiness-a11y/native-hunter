import unittest

from app.scripts.import_publishers import load_inventory, publisher_groups


class PublisherInventoryTests(unittest.TestCase):
    def test_inventory_is_valid_and_unique(self):
        rows = load_inventory()
        self.assertEqual(len(rows), 47)
        normalized = [row["url"].rstrip("/") for row in rows]
        self.assertEqual(len(normalized), len(set(normalized)))
        self.assertTrue(all(row["monitoring_enabled"] is False for row in rows))

    def test_only_publishers_and_distribution_pages_are_eligible(self):
        rows = load_inventory()
        eligible = [row for row in rows if row["category"] in {"publisher", "distribution"}]
        self.assertEqual(len(eligible), 39)
        self.assertGreater(len(publisher_groups(eligible)), 0)


if __name__ == "__main__":
    unittest.main()
