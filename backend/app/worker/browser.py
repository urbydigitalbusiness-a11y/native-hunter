from __future__ import annotations

from datetime import datetime, timezone
import asyncio
import ipaddress
import socket
from typing import Any
from urllib.parse import urljoin, urlsplit

from playwright.async_api import Browser, async_playwright

from app.worker.detector import detect_network_id, normalize_candidate


SELECTORS = {
    "taboola": '[id*="taboola"], [class*="trc_rbox"], [data-tb-region]',
    "outbrain": '[class*="OUTBRAIN"], [id*="outbrain"], [class*="ob-widget"]',
    "mgid": '[class*="mgid"], [id*="mgid"], [class*="mgline"], [class*="mgbox"]',
}


class BrowserCapture:
    def __init__(self, navigation_timeout_ms: int, ws_endpoint: str | None, headless: bool = True) -> None:
        self.navigation_timeout_ms = navigation_timeout_ms
        self.ws_endpoint = ws_endpoint
        self.headless = headless
        self.playwright = None
        self.browser: Browser | None = None

    async def __aenter__(self) -> "BrowserCapture":
        self.playwright = await async_playwright().start()
        if self.ws_endpoint:
            self.browser = await self.playwright.chromium.connect_over_cdp(self.ws_endpoint)
        else:
            self.browser = await self.playwright.chromium.launch(headless=self.headless)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.browser and not self.ws_endpoint:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def capture(self, url: str, networks: list[dict[str, Any]]) -> dict[str, Any]:
        if self.browser is None:
            raise RuntimeError("Browser is not initialized")
        context = await self.browser.new_context(
            viewport={"width": 1440, "height": 1000},
            locale="es-AR",
            timezone_id="America/Argentina/Buenos_Aires",
            ignore_https_errors=False,
        )
        async def public_http_request(route) -> None:
            request_url = route.request.url
            try:
                parsed = urlsplit(request_url)
                if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                    await route.abort()
                    return
                host = parsed.hostname
                try:
                    addresses = [ipaddress.ip_address(host)]
                except ValueError:
                    records = await asyncio.to_thread(
                        socket.getaddrinfo, host, parsed.port or (443 if parsed.scheme == "https" else 80),
                        0, socket.SOCK_STREAM,
                    )
                    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
                if any(
                    address.is_private or address.is_loopback or address.is_link_local
                    or address.is_multicast or address.is_reserved or address.is_unspecified
                    for address in addresses
                ):
                    await route.abort()
                    return
            except Exception:
                await route.abort()
                return
            await route.continue_()

        await context.route("**/*", public_http_request)
        page = await context.new_page()
        page.set_default_navigation_timeout(self.navigation_timeout_ms)
        response = await page.goto(url, wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(1500)
        await page.evaluate("window.scrollTo(0, 0)")

        screenshot = await page.screenshot(full_page=True, type="png", animations="disabled")
        html = await page.content()
        final_url = page.url
        status = response.status if response else None
        viewport = page.viewport_size or {"width": 1440, "height": 1000}

        candidates: list[dict[str, Any]] = []
        for network_name, selector in SELECTORS.items():
            containers = page.locator(selector)
            count = min(await containers.count(), 100)
            for index in range(count):
                container = containers.nth(index)
                anchors = container.locator("a[href]")
                anchor_count = min(await anchors.count(), 30)
                for anchor_index in range(anchor_count):
                    anchor = anchors.nth(anchor_index)
                    try:
                        href = await anchor.get_attribute("href")
                        title = (await anchor.inner_text(timeout=1500)).strip()
                        image = await anchor.locator("img").first.get_attribute("src") if await anchor.locator("img").count() else None
                        markup = await container.evaluate("(el) => el.outerHTML.slice(0, 12000)")
                    except Exception:
                        continue
                    if not href:
                        continue
                    candidate = normalize_candidate({
                        "href": urljoin(final_url, href),
                        "title": title,
                        "description": None,
                        "image_url": urljoin(final_url, image) if image else None,
                        "network_id": detect_network_id(markup + " " + network_name, href, networks),
                        "network_hint": network_name,
                    })
                    if candidate and candidate["network_id"]:
                        candidates.append(candidate)

        unique: dict[tuple[str, str], dict[str, Any]] = {}
        for candidate in candidates:
            unique[(candidate["href"], candidate["title"])] = candidate

        await context.close()
        return {
            "source_url": url,
            "final_url": final_url,
            "http_status": status,
            "viewport": viewport,
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "screenshot": screenshot,
            "html": html.encode("utf-8"),
            "candidates": list(unique.values()),
        }
