from __future__ import annotations

from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "NativeHunter/1.0 (+https://github.com/urbydigitalbusiness-a11y/native-hunter)"


class RobotsDisallowed(RuntimeError):
    pass


async def assert_robots_allowed(url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
    """Fail closed when robots.txt disallows this capture or cannot be read.

    404/other 4xx (except 401/403) means no robots restrictions. 401/403 and
    5xx/network errors block the capture until an operator reviews the site.
    """
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise RobotsDisallowed("Capture URL is not a public http(s) URL.")
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        async with httpx.AsyncClient(
            timeout=10, follow_redirects=True, trust_env=False, transport=transport,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            response = await client.get(robots_url)
    except httpx.HTTPError as exc:
        raise RobotsDisallowed("Could not read robots.txt; capture blocked.") from exc
    if response.status_code in {401, 403} or response.status_code >= 500:
        raise RobotsDisallowed(f"robots.txt returned HTTP {response.status_code}; capture blocked.")
    if response.status_code >= 400:
        return
    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    if not parser.can_fetch(USER_AGENT, url):
        raise RobotsDisallowed("robots.txt disallows capturing this URL.")
