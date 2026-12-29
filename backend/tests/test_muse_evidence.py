import unittest
from uuid import uuid4

from app.muse_agents.evidence import page_evidence


class PageEvidenceTests(unittest.TestCase):
    def test_unavailable_requires_reason_and_no_asset(self):
        result = page_evidence(unavailable_reason="  Browser export unavailable  ")
        self.assertIsNone(result["evidence_asset_id"])
        self.assertEqual(result["raw_metadata"]["page_screenshot"],
                         {"status": "unavailable", "reason": "Browser export unavailable"})

    def test_missing_or_blank_reason_rejected(self):
        for reason in (None, "", "  "):
            with self.assertRaises(ValueError):
                page_evidence(unavailable_reason=reason)

    def test_uploaded_screenshot_reference(self):
        asset_id = str(uuid4())
        result = page_evidence(screenshot_asset_id=asset_id)
        self.assertEqual(result["evidence_asset_id"], asset_id)
        self.assertEqual(result["raw_metadata"]["page_screenshot"]["status"], "available")

    def test_invalid_or_conflicting_reference(self):
        with self.assertRaises(ValueError):
            page_evidence(screenshot_asset_id="not-a-uuid")
        with self.assertRaises(ValueError):
            page_evidence(screenshot_asset_id=str(uuid4()), unavailable_reason="missing")


if __name__ == "__main__":
    unittest.main()
