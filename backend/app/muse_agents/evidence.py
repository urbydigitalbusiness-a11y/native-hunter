"""Local evidence contract. A page screenshot is never inferred from other assets."""
from __future__ import annotations

from uuid import UUID
from typing import Any


def page_evidence(*, screenshot_asset_id: str | None = None,
                  unavailable_reason: str | None = None) -> dict[str, Any]:
    """Return observation fields for a page screenshot already uploaded to storage.

    The caller must only supply an ID for an actual page screenshot, not a
    creative image or HTML. No upload or network access occurs here.
    """
    if screenshot_asset_id is not None:
        if unavailable_reason is not None:
            raise ValueError("screenshot and unavailable reason are mutually exclusive")
        asset_id = str(UUID(screenshot_asset_id))
        return {"evidence_asset_id": asset_id,
                "raw_metadata": {"page_screenshot": {"status": "available"}}}
    if not unavailable_reason or not unavailable_reason.strip():
        raise ValueError("unavailable screenshot requires a reason")
    return {"evidence_asset_id": None,
            "raw_metadata": {"page_screenshot": {
                "status": "unavailable", "reason": unavailable_reason.strip()}}}
