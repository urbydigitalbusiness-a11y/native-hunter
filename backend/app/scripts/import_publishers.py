"""Import the curated publisher inventory using the deployed production schema.

Run from backend/:
    python -m app.scripts.import_publishers              # dry run
    python -m app.scripts.import_publishers --apply      # insert missing rows

The importer is additive only. It never changes schema or existing records, and
all imported publishers stay paused; pages remain pending and unscheduled.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "publisher-reference.json"
SCHEMA = "native_hunter"
TRACKING_KEYS = {"gclid", "fbclid", "msclkid", "guccounter"}
TRACKING_PREFIXES = ("utm_",)


def normalize_url(url: str) -> str:
    """Canonicalize host/path and discard fragments and known tracking params."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError(f"URL has no hostname: {url!r}")
    port = parsed.port
    netloc = host if port in (None, 443) else f"{host}:{port}"
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/":
        path = path.rstrip("/")
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in TRACKING_KEYS
        and not key.lower().startswith(TRACKING_PREFIXES)
    ]
    return urlunsplit(("https", netloc, path, urlencode(query, doseq=True), ""))


def load_inventory() -> list[dict]:
    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    rows = payload.get("sources")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Inventory must contain a non-empty 'sources' array")

    seen_urls: set[str] = set()
    for row in rows:
        url = row.get("url", "")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError(f"Only valid HTTPS URLs are allowed: {url!r}")
        normalized = normalize_url(url)
        if normalized in seen_urls:
            raise ValueError(f"Duplicate normalized URL in inventory: {url}")
        seen_urls.add(normalized)
        if row.get("monitoring_enabled") is not False:
            raise ValueError(f"New references must remain inactive: {url}")
    return rows


def publisher_groups(rows: list[dict]) -> dict[str, dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[urlsplit(row["url"]).hostname.lower()].append(row)

    result = {}
    for domain, items in groups.items():
        countries = {str(item.get("region", "ZZ")).upper() for item in items}
        countries.discard("UNKNOWN")
        country_code = next(iter(countries)) if len(countries) == 1 else "ZZ"
        if len(country_code) != 2 or not country_code.isalpha():
            country_code = "ZZ"
        result[domain] = {
            "name": items[0]["name"][:200],
            "country_code": country_code,
            "pages": items,
        }
    return result


async def run(apply: bool) -> None:
    rows = load_inventory()
    eligible_rows = [
        row for row in rows
        if row.get("category") in {"publisher", "distribution"}
    ]
    groups = publisher_groups(eligible_rows)
    print(
        f"Inventory valid: {len(rows)} references; {len(eligible_rows)} recurring "
        f"pages across {len(groups)} domains. Mode: {'APPLY' if apply else 'DRY RUN'}."
    )
    if not apply:
        print("No database connection or writes performed. Use --apply to insert.")
        return

    from sqlalchemy import text
    from app.db.session import engine

    inserted_publishers = 0
    inserted_pages = 0
    async with engine.begin() as connection:
        for domain, publisher in groups.items():
            result = await connection.execute(
                text(f"""
                    INSERT INTO {SCHEMA}.publishers
                        (id, name, domain, country_code, category,
                         monitoring_status, priority, metadata)
                    VALUES
                        (gen_random_uuid(), :name, :domain, :country_code,
                         'publisher', 'paused', 2, CAST(:metadata AS jsonb))
                    ON CONFLICT (domain) DO NOTHING
                    RETURNING id
                """),
                {
                    "name": publisher["name"],
                    "domain": domain,
                    "country_code": publisher["country_code"],
                    "metadata": json.dumps({
                        "import_source": "publisher-reference.json",
                        "monitoring_enabled": False,
                        "reference_regions": sorted({
                            str(page.get("region", "unknown"))
                            for page in publisher["pages"]
                        }),
                    }),
                },
            )
            publisher_id = result.scalar_one_or_none()
            if publisher_id is not None:
                inserted_publishers += 1
            else:
                publisher_id = (
                    await connection.execute(
                        text(f"SELECT id FROM {SCHEMA}.publishers WHERE domain = :domain"),
                        {"domain": domain},
                    )
                ).scalar_one()

            for page in publisher["pages"]:
                result = await connection.execute(
                    text(f"""
                        INSERT INTO {SCHEMA}.publisher_pages
                            (id, publisher_id, url, normalized_url, page_type,
                             category, status, priority, crawl_frequency_minutes)
                        VALUES
                            (gen_random_uuid(), :publisher_id, :url, :normalized_url,
                             :page_type, :category, 'pending', 2, 1440)
                        ON CONFLICT (normalized_url) DO NOTHING
                        RETURNING id
                    """),
                    {
                        "publisher_id": publisher_id,
                        "url": page["url"],
                        "normalized_url": normalize_url(page["url"]),
                        "page_type": page["category"],
                        "category": page["category"],
                    },
                )
                if result.scalar_one_or_none() is not None:
                    inserted_pages += 1

    print(
        f"Import complete: {inserted_publishers} publishers and "
        f"{inserted_pages} pages inserted. Publishers remain paused; "
        "pages remain pending and have no next_visit_at scheduled."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Insert missing publishers/pages. Without this flag, only validate.",
    )
    args = parser.parse_args()
    asyncio.run(run(args.apply))


if __name__ == "__main__":
    main()
