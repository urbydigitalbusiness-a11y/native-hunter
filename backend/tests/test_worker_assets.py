import unittest
from unittest.mock import patch

from app.worker.assets import MAX_IMAGE_BYTES, validate_image_payload, validate_public_url


class ImagePayloadTests(unittest.TestCase):
    def test_accepts_valid_png_signature(self):
        payload = b"\\x89PNG\\r\\n\\x1a\\n" + b"data"
        self.assertEqual(validate_image_payload("image/png", payload), "png")

    def test_rejects_svg_and_unknown_mime(self):
        with self.assertRaises(ValueError):
            validate_image_payload("image/svg+xml", b"<svg></svg>")

    def test_rejects_mime_signature_mismatch(self):
        with self.assertRaises(ValueError):
            validate_image_payload("image/jpeg", b"not-a-jpeg")

    def test_rejects_payload_over_limit(self):
        with self.assertRaises(ValueError):
            validate_image_payload("image/png", b"\\x89PNG\\r\\n\\x1a\\n" + b"x" * MAX_IMAGE_BYTES)


class PublicUrlValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_non_http_schemes_and_credentials(self):
        self.assertFalse(await validate_public_url("file:///etc/passwd"))
        self.assertFalse(await validate_public_url("https://user:pass@example.com/image.png"))

    async def test_rejects_private_ip_literal(self):
        self.assertFalse(await validate_public_url("http://127.0.0.1/image.png"))
        self.assertFalse(await validate_public_url("http://169.254.169.254/latest/meta-data"))

    async def test_rejects_hostname_resolving_to_private_ip(self):
        records = [(None, None, None, None, ("10.0.0.5", 443))]
        with patch("app.worker.assets.socket.getaddrinfo", return_value=records):
            self.assertFalse(await validate_public_url("https://images.example/image.png"))

    async def test_accepts_hostname_with_public_resolution(self):
        records = [(None, None, None, None, ("93.184.216.34", 443))]
        with patch("app.worker.assets.socket.getaddrinfo", return_value=records):
            self.assertTrue(await validate_public_url("https://images.example/image.png"))


if __name__ == "__main__":
    unittest.main()
