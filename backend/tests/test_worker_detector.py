import unittest

from app.worker.detector import detect_network_id, normalize_candidate, stable_key


class WorkerDetectorTests(unittest.TestCase):
    def test_detects_taboola_network_from_container_markup(self):
        networks = [{"id": "network-taboola", "name": "Taboola"}]
        self.assertEqual(
            detect_network_id('<div class="trc_rbox">', "https://example.com/story", networks),
            "network-taboola",
        )

    def test_detects_outbrain_network(self):
        networks = [{"id": "network-outbrain", "name": "Outbrain"}]
        self.assertEqual(
            detect_network_id('<div class="OUTBRAIN">', "https://example.com/story", networks),
            "network-outbrain",
        )

    def test_unknown_network_is_not_assigned(self):
        self.assertIsNone(detect_network_id("<div class='ad'>", "https://example.com", []))

    def test_candidate_requires_absolute_http_url_and_title(self):
        self.assertIsNone(normalize_candidate({"href": "/relative", "title": "Ad"}))
        self.assertIsNone(normalize_candidate({"href": "https://example.com"}))
        candidate = normalize_candidate({"href": "https://example.com/ad", "title": "  Example ad  "})
        self.assertEqual(candidate["title"], "Example ad")

    def test_candidate_preserves_separate_description(self):
        candidate = normalize_candidate({
            "href": "https://example.com/ad",
            "title": "  Headline  ",
            "description": "  Supporting copy  ",
        })
        self.assertEqual(candidate["title"], "Headline")
        self.assertEqual(candidate["description"], "Supporting copy")

    def test_candidate_normalizes_missing_description(self):
        candidate = normalize_candidate({
            "href": "https://example.com/ad",
            "title": "Headline",
            "description": " ",
        })
        self.assertIsNone(candidate["description"])

    def test_stable_key_is_repeatable(self):
        self.assertEqual(stable_key("run-1", "ad-1"), stable_key("run-1", "ad-1"))
        self.assertNotEqual(stable_key("run-1", "ad-1"), stable_key("run-2", "ad-1"))


if __name__ == "__main__":
    unittest.main()
