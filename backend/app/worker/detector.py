from __future__ import annotations

import hashlib
from typing import Any
from urllib.parse import urlparse


NETWORK_MARKERS = {
    "taboola": ("taboola", "trc_rbox", "tbl-feed"),
    "outbrain": ("outbrain", "ob-widget", "OUTBRAIN"),
    "mgid": ("mgid", "mgline", "mgbox"),
}


def detect_network_id(element_markup: str, href: str, networks: list[dict[str, Any]]) -> str | None:
    haystack = f"{element_markup} {href}".lower()
    detected = next(
        (name for name, markers in NETWORK_MARKERS.items() if any(marker.lower() in haystack for marker in markers)),
        None,
    )
    if detected is None:
        return None
    for network in networks:
        if str(network.get("name", "")).strip().lower() == detected:
            return str(network["id"])
    return None


def stable_key(*parts: str) -> str:
    canonical = "|".join(part.strip() for part in parts)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def normalize_candidate(candidate: dict[str, Any]) -> dict[str, Any] | None:
    href = candidate.get("href")
    title = (candidate.get("title") or "").strip()
    if not href or not title:
        return None
    parsed = urlparse(href)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    candidate["href"] = href
    candidate["title"] = title[:2000]
    candidate["description"] = (candidate.get("description") or "").strip()[:5000] or None
    return candidate
