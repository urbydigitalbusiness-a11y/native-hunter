from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"
    capture_pipeline_token: str | None = None
    capture_country_code: str = "AR"

    s3_endpoint_url: str | None = None
    s3_region: str = "auto"
    s3_bucket: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_public_base_url: str | None = None
    s3_presigned_url_ttl: int = Field(default=900, ge=60, le=604800)
    asset_max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)

    @field_validator("capture_country_code", mode="before")
    @classmethod
    def normalize_capture_country(cls, value):
        value = str(value or "AR").strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise ValueError("capture_country_code must be a two-letter country code")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
