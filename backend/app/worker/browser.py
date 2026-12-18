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


def device_context_options(device_type: str) -> dict[str, Any]:
    if device_type == "mobile":
        return {
            "viewport": {"width": 390, "height": 844},
            "device_scale_factor": 3,
            "is_mobile": True,
            "has_touch": True,
            "user_agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
                "Mobile/15E148 Safari/604.1"
            ),
        }
    if device_type == "desktop":
        return {
            "viewport": {"width": 1440, "height": 1000},
            "device_scale_factor": 1,
            "is_mobile": False,
            "has_touch": False,
        }
    raise ValueError(f"Unsupported capture device type: {device_type}")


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

    async def inspect_destination(self, context, url: str) -> dict[str, Any]:
        """Inspect an ad destination without interacting with page controls or submitting forms."""
        result: dict[str, Any] = {"original_url": url, "inspection_status": "unavailable"}
        if not await _is_public_http_url(url):
            result["inspection_status"] = "blocked_unsafe_url"
            return result
        page = await context.new_page()
        try:
            page.set_default_navigation_timeout(min(self.navigation_timeout_ms, 15000))
            response = await page.goto(url, wait_until="domcontentloaded")
            final_url = page.url
            if not await _is_public_http_url(final_url):
                result["inspection_status"] = "blocked_unsafe_redirect"
                return result
            metadata = await page.evaluate("""() => {
                const meta = (selector) => document.querySelector(selector)?.content?.trim() || null;
                return {
                    title: document.title?.trim() || null,
                    description: meta('meta[name="description"]'),
                    og_title: meta('meta[property="og:title"]'),
                    og_description: meta('meta[property="og:description"]'),
                    canonical_url: document.querySelector('link[rel~="canonical"]')?.href || null
                };
            }""")
            final_host = urlsplit(final_url).hostname
            canonical_url = metadata.get("canonical_url")
            if canonical_url:
                canonical_parts = urlsplit(canonical_url)
                if (
                    canonical_parts.scheme not in {"http", "https"}
                    or canonical_parts.hostname != final_host
                    or not await _is_public_http_url(canonical_url)
                ):
                    canonical_url = None
            result.update({
                "final_url": final_url,
                "normalized_final_url": canonical_url or final_url.split("#", 1)[0],
                "domain": final_host,
                "http_status": response.status if response else None,
                "content_type": response.headers.get("content-type", "").split(";")[0] if response else None,
                "inspection_status": "inspected",
                "metadata": {
                    "title": metadata.get("title"),
                    "description": metadata.get("description"),
                    "og_title": metadata.get("og_title"),
                    "og_description": metadata.get("og_description"),
                    "canonical_url": canonical_url,
                },
            })
            return result
        except Exception as exc:
            result["inspection_status"] = "inspection_failed"
            result["error_type"] = type(exc).__name__
            return result
        finally:
            await page.close()

    async def capture(
        self, url: str, networks: list[dict[str, Any]], device_type: str = "desktop"
    ) -> dict[str, Any]:
        if self.browser is None:
            raise RuntimeError("Browser is not initialized")
        context = await self.browser.new_context(
            **device_context_options(device_type),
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

            for index, candidate in enumerate(unique.values()):
                if index < 20:
                    candidate["destination"] = await self.inspect_destination(context, candidate["href"])
                else:
                    candidate["destination"] = {
                        "original_url": candidate["href"],
                        "inspection_status": "skipped_limit",
                    }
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
                "device_type": device_type,
                "viewport": viewport,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "screenshot": screenshot,
                "html": html.encode("utf-8"),
                "candidates": list(unique.values()),
            }
        finally:
            await context.close()
