from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx


MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ("jpg", lambda b: b.startswith(b"\\xff\\xd8\\xff")),
    "image/png": ("png", lambda b: b.startswith(b"\\x89PNG\\r\\n\\x1a\\n")),
    "image/webp": ("webp", lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
    "image/gif": ("gif", lambda b: b.startswith((b"GIF87a", b"GIF89a"))),
    "image/avif": ("avif", lambda b: len(b) >= 12 and b[4:8] == b"ftyp" and b[8:12] in (b"avif", b"avis")),
}


async def validate_public_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return False
        if parsed.username is not None or parsed.password is not None:
            return False
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            addresses = [ipaddress.ip_address(parsed.hostname)]
        except ValueError:
            records = await asyncio.to_thread(
                socket.getaddrinfo, parsed.hostname, port, 0, socket.SOCK_STREAM
            )
            addresses = [ipaddress.ip_address(record[4][0]) for record in records]
        return bool(addresses) and all(address.is_global for address in addresses)
    except (ValueError, OSError):
        return False


def validate_image_payload(content_type: str, content: bytes) -> str:
    media_type = content_type.split(";")[0].strip().lower()
    spec = ALLOWED_IMAGE_TYPES.get(media_type)
    if spec is None:
        raise ValueError("Unsupported image content type")
    extension, validator = spec
    if not content or len(content) > MAX_IMAGE_BYTES or not validator(content):
        raise ValueError("Image bytes do not match the declared content type or size")
    return extension


async def download_public_image(url: str) -> dict | None:
    current = url
    timeout = httpx.Timeout(12.0, connect=5.0, read=8.0)
    async with httpx.AsyncClient(
        follow_redirects=False, timeout=timeout, trust_env=False
    ) as client:
        for redirect_count in range(MAX_REDIRECTS + 1):
            if not await validate_public_url(current):
                raise ValueError("Image URL is not a public HTTP(S) address")
            async with client.stream("GET", current, headers={"Accept": "image/jpeg,image/png,image/webp,image/gif,image/avif"}) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location or redirect_count >= MAX_REDIRECTS:
                        raise ValueError("Image redirect limit exceeded")
                    current = urljoin(current, location)
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if content_type not in ALLOWED_IMAGE_TYPES:
                    raise ValueError("Unsupported image content type")
                length = response.headers.get("content-length")
                if length:
                    try:
                        if int(length) > MAX_IMAGE_BYTES:
                            raise ValueError("Image exceeds the maximum size")
                    except ValueError as exc:
                        if str(exc) == "Image exceeds the maximum size":
                            raise
                        raise ValueError("Invalid image content length") from exc
                chunks = bytearray()
                async for chunk in response.aiter_bytes():
                    chunks.extend(chunk)
                    if len(chunks) > MAX_IMAGE_BYTES:
                        raise ValueError("Image exceeds the maximum size")
                content = bytes(chunks)
                extension = validate_image_payload(content_type, content)
                return {
                    "content": content,
                    "content_type": content_type,
                    "filename": f"creative.{extension}",
                }
    return None
