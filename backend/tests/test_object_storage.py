import unittest
from unittest.mock import patch

from app.services.object_storage import (
    ObjectStorageNotConfigured,
    object_key_for_sha256,
    storage_is_configured,
)


class ObjectStorageTests(unittest.TestCase):
    def test_content_addressed_key(self):
        digest = "a" * 64
        self.assertEqual(object_key_for_sha256(digest), f"assets/aa/{digest}")

    def test_storage_requires_bucket_and_credentials(self):
        fake_settings = type(
            "Settings",
            (),
            {
                "s3_bucket": "bucket",
                "s3_access_key_id": "key",
                "s3_secret_access_key": None,
            },
        )()
        with patch("app.services.object_storage.get_settings", return_value=fake_settings):
            self.assertFalse(storage_is_configured())

    def test_unconfigured_client_fails_closed(self):
        fake_settings = type(
            "Settings",
            (),
            {
                "s3_bucket": None,
                "s3_access_key_id": None,
                "s3_secret_access_key": None,
            },
        )()
        with patch("app.services.object_storage.get_settings", return_value=fake_settings):
            from app.services.object_storage import _client

            _client.cache_clear()
            try:
                with self.assertRaises(ObjectStorageNotConfigured):
                    _client()
            finally:
                _client.cache_clear()


if __name__ == "__main__":
    unittest.main()
