from __future__ import annotations

import asyncio
import ipaddress
import socket
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit

from playwright.async_api import Browser, async_playwright

from app.worker.assets import download_public_image
from app.worker.detector import detect_network_id, normalize_candidate


SELECTORS = {
    "taboola": '[id*="taboola"], [class*="trc_rbox"], [data-tb-region]',
    "outbrain": '[class*="OUTBRAIN"], [id*="outbrain"], [class*="ob-widget"]',
    "mgid": '[class*="mgid"], [id*="mgid"], [class*="mgline"], [class*="mgbox"]',
}


async def _is_public_http_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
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
            if not await _is_public_http_url(route.request.url):
                await route.abort()
                return
            await route.continue_()

        try:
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
                            extracted = await anchor.evaluate("""(anchor) => {
                                const firstText = (root, selectors) => {
                                    for (const selector of selectors) {
                                        const node = root.querySelector(selector);
                                        const value = node?.innerText?.trim();
                                        if (value) return value;
                                    }
                                    return '';
                                };
                                const title = firstText(anchor, [
                                    '[class*="title"]', '[class*="headline"]',
                                    '[data-testid*="title"]', 'h1', 'h2', 'h3'
                                ]);
                                const description = firstText(anchor, [
                                    '[class*="description"]', '[class*="desc"]',
                                    '[class*="summary"]', '[data-testid*="description"]',
                                    '[data-testid*="summary"]'
                                ]);
                                const img = anchor.querySelector('img');
                                const source = img && (
                                    img.currentSrc || img.getAttribute('src') ||
                                    img.getAttribute('data-src') ||
                                    img.getAttribute('data-lazy-src') ||
                                    img.getAttribute('data-original') ||
                                    (img.getAttribute('srcset') || '').split(',')[0].trim().split(/\\s+/)[0]
                                );
                                return {
                                    title: title || anchor.innerText?.trim() || '',
                                    description,
                                    image: source || null
                                };
                            }""")
                            markup = await container.evaluate("(el) => el.outerHTML.slice(0, 12000)")
                        except Exception:
                            continue
                        if not href:
                            continue
                        candidate = normalize_candidate({
                            "href": urljoin(final_url, href),
                            "title": extracted.get("title"),
                            "description": extracted.get("description"),
                            "image_url": urljoin(final_url, extracted["image"]) if extracted.get("image") else None,
                            "network_id": detect_network_id(markup + " " + network_name, href, networks),
                            "network_hint": network_name,
                        })
                        if candidate and candidate["network_id"]:
                            candidates.append(candidate)

            unique: dict[tuple[str, str], dict[str, Any]] = {}
            for candidate in candidates:
                unique[(candidate["href"], candidate["title"])] = candidate

            for candidate in unique.values():
                image_url = candidate.get("image_url")
                if not image_url:
                    continue
                try:
                    downloaded = await download_public_image(image_url)
                    if downloaded:
                        candidate["image_content"] = downloaded["content"]
                        candidate["image_content_type"] = downloaded["content_type"]
                        candidate["image_filename"] = downloaded["filename"]
                except Exception:
                    # A creative image is optional evidence; do not fail the page capture.
                    candidate["image_download_error"] = "image_download_failed"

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
        finally:
            await context.close()
