"""Crawler — open the browser, visit pages, and follow same-site links."""

from __future__ import annotations

from urllib.parse import urljoin, urldefrag, urlparse

from playwright.sync_api import sync_playwright

from .config import Config
from .inspector import run_inventory, summarize_inventory, capture_screenshot
from .models import PageResult


def normalize_url(url: str) -> str:
    url, _ = urldefrag(url)          # remove "#fragment"
    url = url.rstrip("/")            # remove trailing "/"
    return url or "/"


def same_site(a: str, b: str) -> bool:
    host_a = urlparse(a).netloc.lower().removeprefix("www.")
    host_b = urlparse(b).netloc.lower().removeprefix("www.")
    return host_a == host_b


def discover_links(inventory: dict, current_url: str, cfg: Config) -> list[str]:
    found: list[str] = []
    for link in inventory.get("links", []):
        href = (link.get("href") or "").strip()
        if not href or href == "#":
            continue
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        absolute = normalize_url(urljoin(current_url, href))
        scheme = urlparse(absolute).scheme
        if scheme not in ("http", "https"):
            continue
        if cfg.same_domain_only and not same_site(absolute, current_url):
            continue
        found.append(absolute)

    seen, unique = set(), []
    for u in found:
        if u not in seen:
            seen.add(u)
            unique.append(u)
    return unique


class BrowserSession:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def __enter__(self) -> "BrowserSession":
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=self.cfg.headless)
        self.context = self.browser.new_context(
            viewport={"width": 1366, "height": 768},
            user_agent=(
                "Mozilla/5.0 (compatible; AI-QA-Agent/1.0; "
                "+https://github.com/your/qa-agent)"
            ),
            ignore_https_errors=True,
        )
        return self

    def __exit__(self, *exc) -> None:
        for closer in (self.context.close, self.browser.close, self._pw.stop):
            try:
                closer()
            except Exception:
                pass

    def new_page(self):
        return self.context.new_page()

    def goto(self, page, url: str) -> str | None:
        try:
            page.goto(url, wait_until="domcontentloaded",
                      timeout=self.cfg.nav_timeout_ms)
        except Exception as e:
            return f"Could not load page: {e}"
        try:
            page.wait_for_load_state("load", timeout=5000)
        except Exception:
            pass
        return None


def crawl_site(cfg: Config, analyze=None) -> list[PageResult]:
    results: list[PageResult] = []
    start = normalize_url(cfg.start_url)
    queue: list[tuple[str, int]] = [(start, 0)]
    seen: set[str] = {start}

    with BrowserSession(cfg) as session:
        while queue and len(results) < cfg.max_pages:
            url, depth = queue.pop(0)
            page = session.new_page()
            error = session.goto(page, url)

            result = PageResult(url=url, loaded_ok=(error is None),
                                load_error=error)
            inventory = None

            if error is None:
                inventory = run_inventory(page)
                result.title = inventory.get("title", "")
                result.inventory = summarize_inventory(inventory)
                result.screenshots["desktop"] = capture_screenshot(
                    page, cfg.screenshot_dir, url, "desktop"
                )
                if analyze is not None:
                    analyze(session, page, result, inventory, cfg)

            results.append(result)

            if inventory is not None and depth < cfg.max_depth:
                for next_url in discover_links(inventory, url, cfg):
                    if next_url not in seen:
                        seen.add(next_url)
                        queue.append((next_url, depth + 1))

            page.close()

    return results