from dataclasses import dataclass
import os
from urllib.parse import urlparse


@dataclass(frozen=True)
class WorkerSettings:
    api_base_url: str
    pipeline_token: str
    worker_name: str
    poll_interval_seconds: float
    heartbeat_interval_seconds: float
    navigation_timeout_ms: int
    browser_ws_endpoint: str | None
    headless: bool

    @classmethod
    def from_env(cls) -> "WorkerSettings":
        api_base_url = os.getenv("NATIVE_HUNTER_API_URL", "").strip().rstrip("/")
        token = os.getenv("CAPTURE_PIPELINE_TOKEN", "").strip()
        if not api_base_url:
            raise ValueError("NATIVE_HUNTER_API_URL is required")
        if not token:
            raise ValueError("CAPTURE_PIPELINE_TOKEN is required")
        parsed = urlparse(api_base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("NATIVE_HUNTER_API_URL must be an http(s) URL")
        # Plain HTTP is permitted only for loopback or the API's Docker Compose
        # service name, where traffic stays on the private Compose network.
        if parsed.scheme == "http" and parsed.hostname not in {
            "localhost", "127.0.0.1", "::1", "api"
        }:
            raise ValueError(
                "NATIVE_HUNTER_API_URL must use HTTPS outside localhost or the internal Docker API service"
            )
        return cls(
            api_base_url=api_base_url,
            pipeline_token=token,
            worker_name=os.getenv("CAPTURE_WORKER_NAME", "browser-worker-01").strip(),
            poll_interval_seconds=max(1.0, float(os.getenv("CAPTURE_POLL_INTERVAL", "10"))),
            heartbeat_interval_seconds=max(5.0, float(os.getenv("CAPTURE_HEARTBEAT_INTERVAL", "20"))),
            navigation_timeout_ms=max(5000, int(os.getenv("CAPTURE_NAVIGATION_TIMEOUT_MS", "60000"))),
            browser_ws_endpoint=os.getenv("BROWSER_WS_ENDPOINT") or None,
            headless=os.getenv("BROWSER_HEADLESS", "true").lower() not in {"0", "false", "no"},
        )
