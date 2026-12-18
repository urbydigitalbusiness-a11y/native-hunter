import unittest
from unittest.mock import AsyncMock, patch

from app.worker.browser import BrowserCapture


class FakeResponse:
    status = 200
    headers = {"content-type": "text/html; charset=utf-8"}


class FakePage:
    def __init__(self, final_url, metadata):
        self.url = final_url
        self.metadata = metadata
        self.closed = False

    def set_default_navigation_timeout(self, timeout):
        self.timeout = timeout

    async def goto(self, url, wait_until):
        self.requested_url = url
        return FakeResponse()

    async def evaluate(self, script):
        return self.metadata

    async def close(self):
        self.closed = True


class FakeContext:
    def __init__(self, page):
        self.page = page

    async def new_page(self):
        return self.page


class DestinationInspectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_inspects_final_url_and_same_host_canonical(self):
        page = FakePage(
            "https://offer.example/final",
            {
                "title": "Offer title",
                "description": "Offer description",
                "og_title": "Social title",
                "og_description": "Social description",
                "canonical_url": "https://offer.example/canonical",
            },
        )
        capture = BrowserCapture(30000, None)
        with patch("app.worker.browser._is_public_http_url", new=AsyncMock(return_value=True)):
            result = await capture.inspect_destination(FakeContext(page), "https://track.example/click")
        self.assertEqual(result["inspection_status"], "inspected")
        self.assertEqual(result["final_url"], "https://offer.example/final")
        self.assertEqual(result["normalized_final_url"], "https://offer.example/canonical")
        self.assertEqual(result["domain"], "offer.example")
        self.assertEqual(result["metadata"]["title"], "Offer title")
        self.assertTrue(page.closed)

    async def test_rejects_cross_host_canonical(self):
        page = FakePage(
            "https://offer.example/final",
            {
                "title": "Offer",
                "description": None,
                "og_title": None,
                "og_description": None,
                "canonical_url": "https://unrelated.example/canonical",
            },
        )
        capture = BrowserCapture(30000, None)
        with patch("app.worker.browser._is_public_http_url", new=AsyncMock(return_value=True)):
            result = await capture.inspect_destination(FakeContext(page), "https://track.example/click")
        self.assertEqual(result["normalized_final_url"], "https://offer.example/final")
        self.assertIsNone(result["metadata"]["canonical_url"])

    async def test_blocks_unsafe_initial_destination(self):
        capture = BrowserCapture(30000, None)
        with patch("app.worker.browser._is_public_http_url", new=AsyncMock(return_value=False)):
            result = await capture.inspect_destination(FakeContext(None), "http://127.0.0.1/admin")
        self.assertEqual(result["inspection_status"], "blocked_unsafe_url")
