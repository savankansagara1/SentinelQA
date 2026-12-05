"""Inspector — gather raw facts about one page that is already loaded."""

from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Page

from .js_snippets import INVENTORY_JS


def run_inventory(page: Page) -> dict:
    """Run the inventory JavaScript inside the page and return the raw dict."""
    return page.evaluate(INVENTORY_JS)


def summarize_inventory(inv: dict) -> dict:
    """Turn the big inventory into simple counts for the report header."""
    return {
        "links": len(inv.get("links", [])),
        "buttons": len(inv.get("buttons", [])),
        "forms": len(inv.get("forms", [])),
        "images": len(inv.get("images", [])),
        "headings": len(inv.get("headings", [])),
    }


def safe_filename(text: str) -> str:
    """Turn a URL into something safe to use as a file name."""
    text = re.sub(r"^https?://", "", text)       # drop http:// or https://
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text)   # replace anything unsafe
    return text.strip("_")[:80] or "page"        # cap length; never empty


def capture_screenshot(page: Page, out_dir: str, url: str, viewport: str) -> str:
    """Save a full-page screenshot and return its file path."""
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    name = f"{safe_filename(url)}__{viewport}.png"
    path = str(Path(out_dir) / name)
    page.screenshot(path=path, full_page=True)
    return path