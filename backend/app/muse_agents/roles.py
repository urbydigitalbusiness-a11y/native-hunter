from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse
import re

from .contracts import AgentTask, Role, stable_idempotency_key
from .safety import domain_allowed, is_public_http_url, normalize_url

NETWORK_MARKERS = {
    "Taboola": ("taboola", "trc_rbox", "tbl-feed", "data-tb-region"),
    "Outbrain": ("outbrain", "ob-widget"),
    "MGID": ("mgid", "mgline", "mgbox"),
}


class _PageParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.stack: list[dict[str, Any]] = []
        self.links: list[dict[str, Any]] = []
        self.metadata: dict[str, str] = {}
        self._title = False
        self._anchor: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k.lower(): (v or "") for k, v in attrs}
        marker_text = " ".join(attr.get(k, "") for k in ("id", "class", "data-testid", "data-tb-region")).lower()
        network = next((name for name, markers in NETWORK_MARKERS.items() if any(m in marker_text for m in markers)), None)
        self.stack.append({"tag": tag, "network": network})
        if tag == "title":
            self._title = True
        if tag == "meta":
            key = attr.get("property") or attr.get("name")
            if key and attr.get("content"):
                self.metadata[key.lower()] = attr["content"].strip()
        if tag == "link" and attr.get("rel") == "canonical" and attr.get("href"):
            self.metadata["canonical"] = urljoin(self.base_url, attr["href"])
        if tag == "a" and attr.get("href"):
            inherited = next((x["network"] for x in reversed(self.stack) if x["network"]), None)
            self._anchor = {
                "href": urljoin(self.base_url, attr["href"]),
                "network": inherited,
                "text": [],
                "image_url": None,
                "description": attr.get("aria-label") or None,
            }
        if tag == "img" and self._anchor is not None and not self._anchor["image_url"]:
            src = attr.get("src") or attr.get("data-src") or attr.get("data-lazy-src")
            if src:
                self._anchor["image_url"] = urljoin(self.base_url, src)

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if self._title and text:
            self.metadata["title"] = (self.metadata.get("title", "") + " " + text).strip()
        if self._anchor is not None and text:
            self._anchor["text"].append(text)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._title = False
        if tag == "a" and self._anchor is not None:
            self._anchor["title"] = " ".join(self._anchor.pop("text")).strip()
            self.links.append(self._anchor)
            self._anchor = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                break


def scout_discover(html: str, base_url: str, approved_domains: list[str], *, limit: int = 50) -> list[dict[str, Any]]:
    if not domain_allowed(base_url, approved_domains):
        raise ValueError("publisher domain is not approved")
    parser = _PageParser(base_url)
    parser.feed(html)
    seen: set[str] = set()
    pages = []
    for link in parser.links:
        url = normalize_url(link["href"])
        if url in seen or not is_public_http_url(url) or not domain_allowed(url, approved_domains):
            continue
        path = urlparse(url).path.lower()
        if re.search(r"\.(jpg|jpeg|png|gif|webp|svg|css|js|pdf|zip)$", path):
            continue
        seen.add(url)
        page_type = "article" if len([p for p in path.split("/") if p]) >= 2 else "section"
        pages.append({"url": url, "page_type": page_type, "evidence": "same-domain anchor", "confidence": 0.8})
        if len(pages) >= limit:
            break
    return pages


def hunter_detect(html: str, source_url: str) -> list[dict[str, Any]]:
    parser = _PageParser(source_url)
    parser.feed(html)
    candidates, seen = [], set()
    for link in parser.links:
        if not link.get("network") or not link.get("title") or not is_public_http_url(link["href"]):
            continue
        key = (link["network"], normalize_url(link["href"]), link["title"].lower())
        if key in seen:
            continue
        seen.add(key)
        candidates.append({
            "network": link["network"],
            "title": link["title"][:2000],
            "description": link.get("description"),
            "destination_url": link["href"],
            "image_url": link.get("image_url"),
            "source_url": source_url,
            "signals": [f"DOM marker: {link['network']}"],
            "confidence": 0.65,
        })
    return candidates


def landing_metadata(html: str, final_url: str) -> dict[str, Any]:
    parser = _PageParser(final_url)
    parser.feed(html)
    meta = parser.metadata
    return {
        "final_url": final_url,
        "domain": urlparse(final_url).hostname,
        "title": meta.get("title"),
        "description": meta.get("description"),
        "og_title": meta.get("og:title"),
        "og_description": meta.get("og:description"),
        "canonical_url": meta.get("canonical"),
    }


def quality_control(candidate: dict[str, Any], existing_keys: set[str] | None = None) -> dict[str, Any]:
    checks, missing = {}, []
    for field in ("network", "title", "destination_url", "source_url"):
        checks[field] = bool(candidate.get(field))
        if not checks[field]:
            missing.append(field)
    checks["destination_public"] = is_public_http_url(str(candidate.get("destination_url") or ""))
    checks["confidence"] = 0 <= float(candidate.get("confidence") or 0) <= 1
    key = stable_idempotency_key(candidate.get("network"), normalize_url(str(candidate.get("destination_url") or "")), str(candidate.get("title") or "").lower())
    duplicate = key in (existing_keys or set())
    decision = "approve" if all(checks.values()) and not duplicate else "reject" if duplicate else "recapture"
    return {"decision": decision, "checks": checks, "missing_evidence": missing,
            "duplicates": [key] if duplicate else [], "candidate_key": key}


def analyst_summarize(items: list[dict[str, Any]]) -> dict[str, Any]:
    def count(field: str) -> dict[str, int]:
        return dict(Counter(str(item.get(field) or "unknown") for item in items).most_common())
    titles = Counter(str(item.get("title") or "").strip().lower() for item in items if item.get("title"))
    return {
        "observations": len(items),
        "by_network": count("network_name"),
        "by_publisher": count("publisher_domain"),
        "by_device": count("device_type"),
        "recurring_titles": [{"title": t, "count": c} for t, c in titles.most_common() if c > 1],
        "uncertainties": ["Spend, conversions, CPA, revenue and profitability are not observed and are not inferred."],
    }


def orchestrator_plan(publishers: list[dict[str, Any]], pages_by_publisher: dict[str, list[dict[str, Any]]]) -> list[AgentTask]:
    tasks: list[AgentTask] = []
    for publisher in publishers:
        if str(publisher.get("country_code", "AR")).upper() != "AR":
            continue
        if publisher.get("monitoring_status", "active") != "active":
            continue
        domain = str(publisher["domain"])
        tasks.append(AgentTask(
            role=Role.SCOUT, task_type="discover_publisher_pages",
            payload={"publisher": publisher, "approved_domains": [domain], "locale": "es-AR"},
            idempotency_key=stable_idempotency_key("scout", publisher.get("id"), domain),
            priority=int(publisher.get("priority") or 2),
        ))
        for page in pages_by_publisher.get(str(publisher.get("id")), []):
            if page.get("status") != "active":
                continue
            tasks.append(AgentTask(
                role=Role.CAPTURE, task_type="capture_publisher_page",
                payload={"publisher": publisher, "page": page, "devices": ["desktop", "mobile"], "locale": "es-AR"},
                idempotency_key=stable_idempotency_key("capture", page.get("id"), page.get("next_visit_at")),
                priority=int(page.get("priority") or publisher.get("priority") or 2),
            ))
    return tasks
