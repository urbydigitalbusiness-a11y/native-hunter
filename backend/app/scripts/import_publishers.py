"""Import the curated publisher reference list without enabling collection.

Run from backend/:
    python -m app.scripts.import_publishers              # dry run
    python -m app.scripts.import_publishers --apply      # insert missing rows

This command never creates/updates schema, never overwrites existing rows, and
keeps every newly imported publisher paused. Pages are inserted as pending.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "publisher-reference.json"
SCHEMA = "native_hunter"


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
        normalized = url.rstrip("/")
        if normalized in seen_urls:
            raise ValueError(f"Duplicate URL in inventory: {url}")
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
        countries = {item.get("region", "ZZ") for item in items}
        countries.discard("unknown")
        country = next(iter(countries)) if len(countries) == 1 else "ZZ"
        country = country if len(country) == 2 else "ZZ"
        result[domain] = {
            "name": items[0]["name"][:200],
            "country": country,
            "pages": items,
        }
    return result


async def run(apply: bool) -> None:
    rows = load_inventory()
    # Apps, login pages, individual articles and research domains remain in the
    # reference JSON but are deliberately excluded from recurring page queues.
    eligible_rows = [row for row in rows if row.get("category") in {"publisher", "distribution"}]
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
                        (id, name, domain, country, priority, status)
                    VALUES
                        (gen_random_uuid(), :name, :domain, :country, 2, 'paused')
                    ON CONFLICT (domain) DO NOTHING
                    RETURNING id
                """),
                {
                    "name": publisher["name"],
                    "domain": domain,
                    "country": publisher["country"],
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
                            (id, publisher_id, url, category, status)
                        VALUES
                            (gen_random_uuid(), :publisher_id, :url, :category, 'pending')
                        ON CONFLICT (url) DO NOTHING
                        RETURNING id
                    """),
                    {
                        "publisher_id": publisher_id,
                        "url": page["url"],
                        "category": page.get("category"),
                    },
                )
                if result.scalar_one_or_none() is not None:
                    inserted_pages += 1

    print(
        f"Import complete: {inserted_publishers} publishers and "
        f"{inserted_pages} pages inserted. All publishers remain paused."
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
