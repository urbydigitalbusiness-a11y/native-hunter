from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import ipaddress

TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "gclid", "fbclid"}


def normalize_domain(value: str) -> str:
    value = value.strip().lower().rstrip(".")
    if "://" in value:
        value = urlparse(value).hostname or ""
    return value.removeprefix("www.")


def domain_allowed(url: str, approved_domains: list[str] | tuple[str, ...]) -> bool:
    host = normalize_domain(urlparse(url).hostname or "")
    if not host:
        return False
    return any(host == d or host.endswith("." + d) for d in map(normalize_domain, approved_domains) if d)


def is_public_http_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost"} or host.endswith((".local", ".internal")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return ip.is_global


def normalize_url(url: str, *, strip_tracking: bool = True) -> str:
    parsed = urlparse(url.strip())
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if not strip_tracking or k not in TRACKING_PARAMS]
    path = parsed.path or "/"
    if path != "/":
        path = path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", urlencode(query), ""))
