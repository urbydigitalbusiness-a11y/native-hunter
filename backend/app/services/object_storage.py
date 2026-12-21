from __future__ import annotations

from functools import lru_cache
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings


class ObjectStorageNotConfigured(RuntimeError):
    pass


class ObjectStorageError(RuntimeError):
    pass


def storage_is_configured() -> bool:
    settings = get_settings()
    return all((settings.s3_bucket, settings.s3_access_key_id, settings.s3_secret_access_key))


@lru_cache(maxsize=1)
def _client():
    settings = get_settings()
    if not storage_is_configured():
        raise ObjectStorageNotConfigured("S3-compatible object storage is not configured.")
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url or None,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
    )


def object_key_for_sha256(sha256: str) -> str:
    return f"assets/{sha256[:2]}/{sha256}"


def upload_object(*, key: str, content: bytes, content_type: str) -> None:
    settings = get_settings()
    try:
        _client().put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
            Metadata={"managed-by": "native-hunter"},
        )
    except (BotoCoreError, ClientError) as exc:
        raise ObjectStorageError("Could not upload asset to object storage.") from exc


def create_download_url(key: str) -> str:
    settings = get_settings()
    if settings.s3_public_base_url:
        return f"{settings.s3_public_base_url.rstrip('/')}/{quote(key, safe='/')}"
    try:
        return _client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": key},
            ExpiresIn=settings.s3_presigned_url_ttl,
        )
    except (BotoCoreError, ClientError) as exc:
        raise ObjectStorageError("Could not create asset download URL.") from exc
