import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.api.capture_pipeline import require_pipeline_token


class PipelineTokenTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_server_token_disables_pipeline(self):
        with patch("app.api.capture_pipeline.get_settings", return_value=SimpleNamespace(capture_pipeline_token=None)):
            with self.assertRaises(HTTPException) as error:
                await require_pipeline_token("provided")
        self.assertEqual(error.exception.status_code, 503)

    async def test_rejects_missing_or_invalid_token(self):
        with patch("app.api.capture_pipeline.get_settings", return_value=SimpleNamespace(capture_pipeline_token="secret")):
            for supplied in (None, "wrong"):
                with self.subTest(supplied=supplied):
                    with self.assertRaises(HTTPException) as error:
                        await require_pipeline_token(supplied)
                    self.assertEqual(error.exception.status_code, 401)

    async def test_accepts_matching_token(self):
        with patch("app.api.capture_pipeline.get_settings", return_value=SimpleNamespace(capture_pipeline_token="secret")):
            self.assertIsNone(await require_pipeline_token("secret"))


if __name__ == "__main__":
    unittest.main()
